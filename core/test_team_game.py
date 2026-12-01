"""Телефонмен ойнайтын арқан тартыс: ойын ашу, топқа тең бөлу, жауаптар, айыппұл үзілісі, жеңіс, нәтижелер."""

import json
from datetime import timedelta
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import games, team_game
from .models import Assignment, Attempt
from .test_cards import taxi_card
from .test_games import bank_payload
from .tests import make_teacher


class TugGameTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)  # бекітілмеген: ойынға бекіту керек емес
        bank, _ = games.clean_bank(bank_payload())
        self.card.content = {**self.card.content, "game": bank}
        self.card.save()

    # ------------------------------------------------------------ көмекшілер
    def open_game(self, length="medium"):
        response = self.client.post(
            reverse("card_game_live", args=[self.card.pk]), {"class_label": "8А", "name": ["Алғыр", "Ұшқыр"], "length": length}
        )
        game = Assignment.objects.filter(mode=Assignment.Mode.GAME).latest("created_at")
        self.assertRedirects(response, reverse("game_host", args=[game.pk]))
        return game

    def join(self, game, name):
        student = Client()
        response = student.post(reverse("student_page", args=[game.code]), {"student_name": name})
        self.assertEqual(response.status_code, 302)
        return student

    def state(self, student, game):
        return student.get(reverse("student_game_state", args=[game.code])).json()

    def answer(self, student, game, right=True):
        s = self.state(student, game)
        question = team_game.game_questions(game)[s["question"]["index"]]
        choice = question["correct_index"] if right else (question["correct_index"] + 1) % 3
        return student.post(
            reverse("student_game_answer", args=[game.code]),
            json.dumps({"q": s["question"]["index"], "choice": choice}),
            content_type="application/json",
        )

    def control(self, game, action):
        return self.client.post(reverse("game_control", args=[game.pk]), json.dumps({"action": action}), content_type="application/json")

    def unlock(self):
        Attempt.objects.update(locked_until=None)

    # ------------------------------------------------------------ тесттер
    def test_games_page_offers_phone_mode(self):
        response = self.client.get(reverse("card_games", args=[self.card.pk]))
        self.assertContains(response, reverse("card_game_live", args=[self.card.pk]))
        self.assertContains(response, "Телефонмен ойнау")

    def test_open_game_and_host_page(self):
        game = self.open_game(length="short")
        self.assertEqual(game.game["teams"][0]["name"], "Алғыр")
        self.assertEqual(game.game["win"], team_game.WIN_CHOICES["short"])
        self.assertEqual(len(team_game.game_questions(game)), 18)
        response = self.client.get(reverse("game_host", args=[game.pk]))
        self.assertContains(response, game.code)
        self.assertContains(response, 'x-data="gameHost"')
        self.assertContains(response, "<svg")  # QR
        self.assertRedirects(self.client.get(reverse("assignment_detail", args=[game.pk])), reverse("game_host", args=[game.pk]))
        # сұрақтар ойын ашылған сәттегідей сақталады: карточканы өзгерту ойынды бұзбайды
        self.card.content = {**self.card.content, "game": None}
        self.card.save()
        game.refresh_from_db()
        self.assertEqual(len(team_game.game_questions(game)), 18)

    def test_players_are_split_evenly_and_see_no_answers(self):
        game = self.open_game()
        students = [self.join(game, name) for name in ("Айбек", "Дана", "Ерлан", "Мадина", "Нұр")]
        self.assertEqual(list(Attempt.objects.order_by("created_at").values_list("team", flat=True)), [0, 1, 0, 1, 0])
        page = students[1].get(reverse("student_page", args=[game.code]))
        self.assertContains(page, 'x-data="gamePlayer"')
        s = self.state(students[1], game)
        self.assertEqual((s["state"], s["team"], s["question"]), ("lobby", 1, None))
        self.assertEqual(self.client.get(reverse("game_host_state", args=[game.pk])).json()["teams"][0]["count"], 3)
        early = students[0].post(reverse("student_game_answer", args=[game.code]), json.dumps({"q": 0, "choice": 0}), content_type="application/json")
        self.assertEqual(early.status_code, 409)
        self.assertIn("басталған жоқ", early.json()["error"])

        self.control(game, "start")
        s = self.state(students[0], game)
        self.assertEqual(s["state"], "question")
        self.assertEqual(s["number"], 1)
        self.assertEqual(len(s["question"]["options"]), 3)
        self.assertNotIn("correct_index", json.dumps(s))
        # әр оқушыға сұрақтардың реті әртүрлі
        orders = {tuple(team_game.order_for(a, 18)) for a in Attempt.objects.all()}
        self.assertGreater(len(orders), 1)

    def test_answers_pull_the_rope_and_wrong_answers_wait(self):
        game = self.open_game()
        a, b = self.join(game, "Айбек"), self.join(game, "Дана")
        self.control(game, "start")
        right = self.answer(a, game).json()
        self.assertTrue(right["result"]["correct"])
        self.assertEqual(right["state"]["correct"], 1)
        self.assertEqual(right["state"]["pos"], -1)  # 1-топ жағына
        self.assertEqual(right["state"]["number"], 2)

        wrong = self.answer(b, game, right=False).json()
        self.assertFalse(wrong["result"]["correct"])
        self.assertEqual(wrong["result"]["cooldown"], team_game.COOLDOWN)
        self.assertGreater(wrong["state"]["locked"], 0)
        again = self.answer(b, game)
        self.assertEqual(again.status_code, 409)
        self.assertIn("күте тұр", again.json()["error"])
        self.unlock()
        self.assertEqual(self.answer(b, game).status_code, 200)
        self.assertEqual(self.state(a, game)["pos"], 0)  # 1:1

        # басқа сұрақтың нөмірімен жауап қабылданбайды
        s = self.state(a, game)
        other = (s["question"]["index"] + 1) % 18
        bad = a.post(reverse("student_game_answer", args=[game.code]), json.dumps({"q": other, "choice": 0}), content_type="application/json")
        self.assertEqual(bad.status_code, 409)

    def test_bigger_team_does_not_win_just_by_size(self):
        game = self.open_game()
        big = [self.join(game, n) for n in ("А1", "Б1", "А2", "Б2", "А3")]  # 1-топ: А1, А2, А3; 2-топ: Б1, Б2
        self.control(game, "start")
        self.answer(big[0], game)  # 1-топ: 1 дұрыс / 3 оқушы
        self.answer(big[1], game)  # 2-топ: 1 дұрыс / 2 оқушы
        host = self.client.get(reverse("game_host_state", args=[game.pk])).json()
        self.assertEqual([t["avg"] for t in host["teams"]], [0.33, 0.5])
        self.assertGreater(host["pos"], 0)  # арқан 2-топ жағында

    def test_team_reaching_the_line_wins(self):
        game = self.open_game(length="short")  # 1,5 айырма
        a, b = self.join(game, "Айбек"), self.join(game, "Дана")
        self.control(game, "start")
        self.answer(a, game)
        last = self.answer(a, game).json()
        self.assertEqual(last["state"]["state"], "finished")
        self.assertEqual(last["state"]["winner"], 0)
        game.refresh_from_db()
        self.assertEqual(game.game["winner"], 0)
        self.assertFalse(Attempt.objects.filter(finished_at__isnull=True).exists())
        self.assertEqual(self.state(b, game)["winner"], 0)
        late = Client().get(reverse("student_page", args=[game.code]))
        self.assertContains(late, "Ойын аяқталды")
        after = b.post(reverse("student_game_answer", args=[game.code]), json.dumps({"q": 0, "choice": 0}), content_type="application/json")
        self.assertEqual(after.status_code, 409)
        self.assertIn("аяқталды", after.json()["error"])
        # нәтижелер беті мен CSV ойын сұрақтарымен жұмыс істейді
        results = self.client.get(reverse("assignment_results_json", args=[game.pk])).json()
        self.assertEqual(results["summary"]["joined"], 2)
        aibek = next(st for st in results["students"] if st["name"] == "Айбек")
        self.assertEqual((aibek["score"], aibek["answered"], aibek["max"]), (2, 2, 18))
        self.assertEqual(self.client.get(reverse("assignment_results", args=[game.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("assignment_results_csv", args=[game.pk])).status_code, 200)

    def test_teacher_finishes_game(self):
        game = self.open_game()
        a, _b = self.join(game, "Айбек"), self.join(game, "Дана")
        self.control(game, "start")
        self.answer(a, game)
        state = self.control(game, "finish").json()
        self.assertEqual((state["state"], state["winner"]), ("finished", 0))

        draw = self.open_game()
        self.join(draw, "Әсел")
        self.control(draw, "start")
        self.assertIsNone(self.control(draw, "finish").json()["winner"])

    def test_others_cannot_control_the_game(self):
        game = self.open_game()
        other = make_teacher(email="other@mail.kz")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("game_host", args=[game.pk])).status_code, 404)
        self.assertEqual(self.control(game, "start").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("game_host_state", args=[game.pk])).status_code, 302)

    def test_regular_test_endpoints_refuse_game(self):
        game = self.open_game()
        student = self.join(game, "Айбек")
        self.control(game, "start")
        response = student.post(reverse("student_answer", args=[game.code]), json.dumps({"q": 0, "choice": 0}), content_type="application/json")
        self.assertEqual(response.status_code, 400)
        student.post(reverse("student_finish", args=[game.code]))
        self.assertIsNone(Attempt.objects.get().finished_at)

    def test_closed_game_refuses_answers(self):
        game = self.open_game()
        student = self.join(game, "Айбек")
        self.control(game, "start")
        Assignment.objects.filter(pk=game.pk).update(is_open=False)
        self.assertEqual(self.answer(student, game).status_code, 403)

    def test_cooldown_expires(self):
        game = self.open_game()
        student = self.join(game, "Айбек")
        self.control(game, "start")
        self.answer(student, game, right=False)
        Attempt.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.state(student, game)["locked"], 0)
        self.assertEqual(self.answer(student, game).status_code, 200)


class PhoneRaceAndSpinnerTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)
        bank, _ = games.clean_bank(bank_payload())
        self.card.content = {**self.card.content, "game": bank}
        self.card.save()

    # ------------------------------------------------------------ көмекшілер
    def open_game(self, kind, teams):
        response = self.client.post(reverse("card_game_live", args=[self.card.pk]), {"kind": kind, "teams": teams, "name": ["А", "Б", "В", "Г"]})
        game = Assignment.objects.filter(mode=Assignment.Mode.GAME).latest("created_at")
        self.assertRedirects(response, reverse("game_host", args=[game.pk]))
        return game

    def join(self, game, name):
        student = Client()
        student.post(reverse("student_page", args=[game.code]), {"student_name": name})
        return student

    def state(self, student, game):
        return student.get(reverse("student_game_state", args=[game.code])).json()

    def answer_raw(self, student, game, index, choice):
        return student.post(reverse("student_game_answer", args=[game.code]), json.dumps({"q": index, "choice": choice}), content_type="application/json")

    def answer(self, student, game, right=True):
        s = self.state(student, game)
        question = team_game.game_questions(game)[s["question"]["index"]]
        choice = question["correct_index"] if right else (question["correct_index"] + 1) % 3
        return self.answer_raw(student, game, s["question"]["index"], choice)

    def control(self, game, action):
        return self.client.post(reverse("game_control", args=[game.pk]), json.dumps({"action": action}), content_type="application/json").json()

    def shift_current(self, game, **moments):
        """Спиннердегі сұрақтың уақытын жылжыту: opens / deadline өтіп кеткендей."""
        game.refresh_from_db()
        past = (timezone.now() - timedelta(seconds=1)).isoformat()
        current = {**game.game["current"], **{k: past for k in moments}}
        game.game = {**game.game, "current": current}
        game.save()
        return current

    def spin_to(self, game, sector):
        with mock.patch("core.team_game.random.choice", return_value=sector):
            return self.control(game, "spin")

    # ------------------------------------------------------------ тесттер
    def test_picker_offers_phone_mode_for_every_game(self):
        response = self.client.get(reverse("card_games", args=[self.card.pk]))
        for kind in ("tug", "race", "spinner"):
            self.assertContains(response, f'name="kind" value="{kind}"')

    def test_race_rounds_score_by_share_of_correct_answers(self):
        game = self.open_game("race", 3)
        self.assertEqual([t["name"] for t in game.game["teams"]], ["А", "Б", "В"])
        players = [self.join(game, n) for n in ("Айбек", "Дана", "Ерлан", "Мадина", "Нұр", "Әсел")]
        self.assertEqual(list(Attempt.objects.order_by("created_at").values_list("team", flat=True)), [0, 1, 2, 0, 1, 2])
        self.assertContains(self.client.get(reverse("game_host", args=[game.pk])), 'x-data="gameHostRace"')

        self.control(game, "start")
        s0, s1 = self.state(players[0], game), self.state(players[1], game)
        self.assertEqual((s0["state"], s0["round"], s0["number"]), ("question", 0, 1))
        self.assertNotEqual(s0["question"]["index"], s1["question"]["index"])  # әр топқа өз параллель сұрағы
        self.assertNotIn("correct_index", json.dumps(s0))

        self.assertEqual(self.answer(players[0], game).json()["result"], {"recorded": True})  # А: 1/2 дұрыс
        self.answer(players[3], game, right=False)
        self.answer(players[1], game)  # Б: 2/2 дұрыс
        self.answer(players[4], game)
        self.assertEqual(self.answer(players[1], game).status_code, 409)  # раундта бір жауап
        host = self.client.get(reverse("game_host_state", args=[game.pk])).json()
        self.assertEqual([c["answered"] for c in host["columns"]], [2, 2, 0])
        self.assertNotIn("correct_index", host["columns"][0])  # жабылғанша жауап көрсетілмейді

        state = self.control(game, "reveal")
        self.assertEqual(state["scores"], [50, 100, 0])
        self.assertEqual(state["columns"][1]["points"], 100)
        r = self.state(players[3], game)
        self.assertFalse(r["result"]["correct"])
        self.assertEqual(r["team_result"]["points"], 50)
        self.assertEqual(self.answer(players[2], game).status_code, 409)  # раунд жабық

        for _ in range(5):
            state = self.control(game, "next")
            if state["state"] == "question":
                state = self.control(game, "reveal")
        state = self.control(game, "next")
        self.assertEqual((state["state"], state["winner"]), ("finished", 1))
        self.assertFalse(Attempt.objects.filter(finished_at__isnull=True).exists())

    def test_spinner_question_goes_to_the_team_on_turn(self):
        game = self.open_game("spinner", 2)
        a1, b1, a2 = self.join(game, "Айбек"), self.join(game, "Дана"), self.join(game, "Ерлан")
        self.assertContains(self.client.get(reverse("game_host", args=[game.pk])), 'x-data="gameHostSpinner"')
        self.control(game, "start")
        self.assertEqual(self.state(a1, game)["phase"], "wait")
        sectors = game.game["sectors"]
        target = next(i for i, s in enumerate(sectors) if s["category"] == 2)
        state = self.spin_to(game, target)
        self.assertEqual((state["state"], state["spin"]["sector"]), ("question", target))
        self.assertEqual(self.state(a1, game)["phase"], "spinning")  # дөңгелек тоқтағанша сұрақ жоқ
        self.assertEqual(self.answer_raw(a1, game, state["current"]["question"]["index"], 0).status_code, 409)

        self.shift_current(game, opens=True)
        s = self.state(a1, game)
        self.assertEqual(s["phase"], "answer")
        self.assertNotIn("correct_index", json.dumps(s))
        self.assertEqual(self.state(b1, game)["phase"], "watch")  # басқа топ күтеді
        self.assertEqual(self.answer_raw(b1, game, s["question"]["index"], 0).status_code, 409)
        self.answer(a1, game)
        self.answer(a2, game, right=False)  # топтың бәрі жауап берді → сұрақ өзі жабылады
        host = self.client.get(reverse("game_host_state", args=[game.pk])).json()
        self.assertEqual(host["state"], "reveal")
        self.assertEqual(host["scores"], [round(sectors[target]["points"] / 2), 0])
        self.assertEqual((host["last"]["correct"], host["turn"]), (1, 1))  # кезек келесі топқа
        mine = self.state(a2, game)
        self.assertEqual(mine["phase"], "result")
        self.assertFalse(mine["last"]["mine"]["correct"])
        self.assertNotIn("mine", self.state(b1, game)["last"])

    def test_spinner_bonus_timeout_and_finish(self):
        game = self.open_game("spinner", 2)
        a, b = self.join(game, "Айбек"), self.join(game, "Дана")
        self.control(game, "start")
        bonus = next(i for i, s in enumerate(game.game["sectors"]) if s["bonus"])
        state = self.spin_to(game, bonus)
        self.assertEqual((state["state"], state["scores"], state["turn"]), ("reveal", [team_game.BONUS_POINTS, 0], 1))
        self.assertEqual(self.state(b, game)["phase"], "spinning")  # бонус дөңгелек тоқтағанда көрінеді

        target = next(i for i, s in enumerate(game.game["sectors"]) if s["category"] == 0)
        self.spin_to(game, target)
        current = self.shift_current(game, opens=True, deadline=True)
        host = self.client.get(reverse("game_host_state", args=[game.pk])).json()  # уақыт бітті → өзі жабылды
        self.assertEqual((host["state"], host["last"]["points"]), ("reveal", 0))
        self.assertEqual(self.answer_raw(b, game, current["index"], 0).status_code, 409)

        state = self.control(game, "finish")
        self.assertEqual((state["state"], state["winner"]), ("finished", 0))
        self.assertEqual(self.state(a, game)["winner"], 0)

    def test_spinner_ends_when_questions_run_out(self):
        game = self.open_game("spinner", 1)
        self.assertEqual(game.game["teams"][0]["name"], "А")
        student = self.join(game, "Айбек")
        self.control(game, "start")
        game.refresh_from_db()
        game.game = {**game.game, "used": [3, 3, 3, 3, 3, 2]}  # бір ғана сұрақ қалды
        game.save()
        last = next(i for i, s in enumerate(game.game["sectors"]) if s["category"] == 5)
        self.spin_to(game, last)
        self.shift_current(game, opens=True)
        self.answer(student, game)
        host = self.client.get(reverse("game_host_state", args=[game.pk])).json()
        self.assertEqual((host["state"], host["winner"]), ("finished", 0))
