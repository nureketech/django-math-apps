"""2-кезең тесттері: checker.py, ai.py (Claude API mock арқылы), карточка жасау беті."""

import copy
import json
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from . import ai, checker
from .models import Card, GenerationLog
from .tests import make_card, make_teacher


def q(level, question, options, correct, expr, expected):
    return {
        "level": level,
        "question": question,
        "options": options,
        "correct_index": correct,
        "explanation": f"{expr} = {expected:g}",
        "check": {"expression": expr, "expected": expected},
    }


TAXI_CARD = {
    "error": None,
    "title": "Такси тарифі: сызықтық функция",
    "grade": 8,
    "section": "algebra",
    "topic": "Сызықтық функция",
    "understand": {
        "theory": {
            "definition": "Сызықтық функция деп $y = kx + b$ түріндегі функцияны айтады, мұндағы $k$ және $b$ — сандар.",
            "formulas": [{"latex": "y = kx + b", "meaning": "k — бұрыштық коэффициент, b — бос мүше"}],
        },
        "problem": "Таксиге отыру 400 теңге, әр км 150 теңге. 12 км жол қанша тұрады?",
        "steps": [
            {"text": "Тұрақты төлем 400 теңге, әр км 150 теңге.", "why": "Бір рет төленетін бөлікті ажыратамыз."},
            {"text": "$y = 150x + 400$", "why": "x — км саны, y — жалпы баға."},
            {"text": "$y = 150 · 12 + 400 = 2200$", "why": "x орнына 12 қоямыз."},
        ],
        "final_answer": "2200 теңге",
        "check": {"expression": "150*12+400", "expected": 2200},
        "common_mistakes": ["400 теңгені де 12-ге көбейту", "Тұрақты төлемді ұмыту"],
    },
    "see": {
        "life_examples": [
            {
                "title": "Такси",
                "text": "Жол ұзарған сайын баға біркелкі өседі: 12 км жол 2200 ₸ тұрады.",
                "scene": {
                    "backdrop": "street",
                    "items": [
                        {"emoji": "🚕", "label": "Такси", "x": 10, "y": 20, "size": "l"},
                        {"emoji": "🏁", "label": "Үй", "x": 90, "y": 20, "size": "m"},
                    ],
                    "lines": [{"start": 0, "end": 1, "label": "12 км", "style": "arrow"}],
                    "right_angle": -1,
                },
                "fact": "$y = 150x + 400$",
            },
            {
                "title": "Ұялы байланыс",
                "text": "Абоненттік төлем + әр минут үшін төлем.",
                "scene": {
                    "backdrop": "paper",
                    "items": [{"emoji": "📱", "label": "Тариф", "x": 50, "y": 50, "size": "l"}],
                    "lines": [],
                    "right_angle": -1,
                },
                "fact": "",
            },
        ],
        "visual": {
            "type": "function_graph",
            "caption": "Жол ұзындығына байланысты такси бағасы",
            "data": {
                "functions": ["150*x+400"],
                "x_range": [0, 20],
                "y_range": [0, 3500],
                "points": [{"x": 12, "y": 2200, "label": "12 км → 2200 ₸"}],
                "x_label": "км",
                "y_label": "₸",
            },
        },
    },
    "test": [
        q("A", "5 км жол қанша тұрады?", ["1150 ₸", "750 ₸", "1550 ₸", "2000 ₸"], 0, "150*5+400", 1150),
        q("A", "10 км жол қанша тұрады?", ["1500 ₸", "1900 ₸", "4000 ₸", "1400 ₸"], 1, "150*10+400", 1900),
        q("B", "8 км жол қанша тұрады?", ["1200 ₸", "3200 ₸", "1600 ₸", "1700 ₸"], 2, "150*8+400", 1600),
        q("B", "20 км жол қанша тұрады?", ["3000 ₸", "3800 ₸", "8000 ₸", "3400 ₸"], 3, "150*20+400", 3400),
        q("C", "Неше км жүрсе, 2800 ₸ болады?", ["16 км", "18 км", "14 км", "20 км"], 0, "(2800-400)/150", 16),
        q("C", "Неше км жүрсе, 1300 ₸ болады?", ["8 км", "9 км", "6 км", "7 км"], 2, "(1300-400)/150", 6),
    ],
}


def fake_response(payload, stop_reason="end_turn", model="claude-sonnet-5-5"):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return SimpleNamespace(
        stop_reason=stop_reason,
        model=model,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=1200, output_tokens=2500),
    )


class FakeClient:
    """client.beta.messages.create(...) шақыруларын жазып алып, дайын жауаптарды қайтарады."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


# ---------------------------------------------------------------- checker.py


class CheckerTests(TestCase):
    def test_taxi_card_is_ok(self):
        result = checker.check_card(TAXI_CARD)
        self.assertEqual(result["overall"], checker.OK)
        self.assertEqual(result["answer"]["status"], checker.OK)
        self.assertEqual([r["status"] for r in result["questions"]], [checker.OK] * 6)

    def test_wrong_final_answer_is_mismatch(self):
        card = copy.deepcopy(TAXI_CARD)
        card["understand"]["final_answer"] = "2600 теңге"
        result = checker.check_card(card)
        self.assertEqual(result["overall"], checker.MISMATCH)
        self.assertEqual(result["answer"]["status"], checker.MISMATCH)

    def test_wrong_expected_value_is_mismatch(self):
        card = copy.deepcopy(TAXI_CARD)
        card["understand"]["check"]["expected"] = 2600
        self.assertEqual(checker.check_card(card)["overall"], checker.MISMATCH)

    def test_wrong_correct_option_is_mismatch(self):
        card = copy.deepcopy(TAXI_CARD)
        card["test"][0]["correct_index"] = 1  # 750 ₸ — қате нұсқа
        result = checker.check_card(card)
        self.assertEqual(result["overall"], checker.MISMATCH)
        self.assertEqual(result["questions"][0]["status"], checker.MISMATCH)

    def test_two_correct_options_is_mismatch(self):
        card = copy.deepcopy(TAXI_CARD)
        card["test"][0]["options"][3] = "1150 теңге"
        self.assertEqual(checker.check_card(card)["questions"][0]["status"], checker.MISMATCH)

    def test_no_check_means_manual(self):
        card = copy.deepcopy(TAXI_CARD)
        card["understand"]["check"] = None
        self.assertEqual(checker.check_card(card)["overall"], checker.MANUAL)

    def test_number_formats(self):
        self.assertEqual(checker.extract_number("2 200 ₸"), 2200)
        self.assertEqual(checker.extract_number("2,5 кг"), 2.5)
        self.assertEqual(checker.extract_number("$x = \\frac{3}{4}$"), 0.75)
        self.assertEqual(checker.extract_number("−3"), -3)
        self.assertTrue(checker.numbers_match(checker.evaluate("sqrt(20)"), 4.47))
        self.assertFalse(checker.numbers_match(2201, 2200))

    def test_answer_with_several_values(self):
        # 31-карточкадағы жағдай: тексеру өрнегі AC-ға жазылған, ал соңғы мән — ∠C = 90°
        card = copy.deepcopy(TAXI_CARD)
        card["understand"]["final_answer"] = "$AC = 5\\sqrt{3}$ см, $BC = 5$ см, $\\angle B = 60^\\circ$, $\\angle C = 90^\\circ$"
        card["understand"]["check"] = {"expression": "5*sqrt(3)", "expected": 8.660254037844386}
        self.assertEqual(checker.check_card(card)["answer"]["status"], checker.OK)
        self.assertEqual(
            checker.extract_numbers("AC = 5√3 см, BC = 5 см және ∠B = 60°"), [5 * 3 ** 0.5, 5.0, 60.0]
        )
        self.assertEqual(checker.extract_numbers("Апофема: 5 см, көлемі: 48 см³"), [5.0, 48.0])
        self.assertEqual(checker.extract_numbers("x = 3 немесе x = -3"), [3.0, -3.0])
        self.assertEqual(checker.extract_numbers("2,5 кг"), [2.5])  # ондық үтір бөлгіш емес

        # Ешбір мән сәйкес келмесе — бәрібір «сәйкес емес», хабарламада барлық сан көрсетіледі
        card["understand"]["final_answer"] = "$AC = 6$ см, $BC = 5$ см, $\\angle C = 90^\\circ$"
        answer = checker.check_card(card)["answer"]
        self.assertEqual(answer["status"], checker.MISMATCH)
        self.assertIn("6, 5, 90", answer["message"])

    def test_evaluate_is_safe(self):
        self.assertEqual(checker.evaluate("150·12+400"), 2200)
        self.assertEqual(checker.evaluate("sqrt(5^2-3^2)"), 4)
        self.assertIsNone(checker.evaluate("__import__('os').system('dir')"))
        self.assertIsNone(checker.evaluate("open('x')"))
        self.assertIsNone(checker.evaluate("9**9**9**9"))
        self.assertIsNone(checker.evaluate("x+1"))


# ---------------------------------------------------------------- ai.py


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", ANTHROPIC_MODEL="claude-sonnet-5-5", DAILY_GENERATION_LIMIT=30)
class GenerateCardTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()

    def generate(self, client, n=6):
        with mock.patch.object(ai, "_client", return_value=client):
            return ai.generate_card(
                teacher=self.teacher,
                source_text="Таксиге отыру 400 теңге, әр км 150 теңге. 12 км қанша тұрады?",
                grade=8,
                language="kk",
                n_questions=n,
                difficulty="medium",
            )

    def test_valid_response(self):
        client = FakeClient(fake_response(TAXI_CARD))
        card, log = self.generate(client)
        self.assertEqual(card.understand.final_answer, "2200 теңге")
        self.assertEqual(len(card.test), 6)
        self.assertEqual(len(client.calls), 1)

        call = client.calls[0]
        self.assertEqual(call["model"], "claude-sonnet-5-5")
        self.assertEqual(call["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(call["fallbacks"], "default")
        self.assertIn(ai.FALLBACK_BETA, call["betas"])
        self.assertIn("қазақ тілі", call["system"])
        self.assertIn("Сынып: 8", call["system"])
        self.assertIn("6 сұрақ", call["system"])

        log.refresh_from_db()
        self.assertTrue(log.ok)
        self.assertEqual((log.tokens_in, log.tokens_out), (1200, 2500))
        self.assertEqual(GenerationLog.objects.count(), 1)

    def test_invalid_json_is_retried_once_with_error_description(self):
        broken = copy.deepcopy(TAXI_CARD)
        broken["test"] = broken["test"][:4]  # 6 емес, 4 сұрақ
        client = FakeClient(fake_response(broken), fake_response(TAXI_CARD))
        card, log = self.generate(client)
        self.assertEqual(len(card.test), 6)
        self.assertEqual(len(client.calls), 2)
        retry_messages = client.calls[1]["messages"]
        self.assertEqual([m["role"] for m in retry_messages], ["user", "assistant", "user"])
        self.assertIn("6 сұрақ", retry_messages[2]["content"])
        # Бір генерация — журналда бір жол, токендер қосылады
        self.assertEqual(GenerationLog.objects.count(), 1)
        log.refresh_from_db()
        self.assertEqual(log.tokens_out, 5000)

    def test_twice_invalid_gives_friendly_error(self):
        client = FakeClient(fake_response("{not json"), fake_response({"title": "x"}))
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(client)
        self.assertIn("талапқа сай болмады", ctx.exception.user_message)
        log = GenerationLog.objects.get()
        self.assertFalse(log.ok)
        self.assertTrue(log.error)

    def test_model_error_field_for_non_math_request(self):
        payload = {
            "error": "Сұраныс математикаға қатысты емес.",
            "title": "",
            "grade": 8,
            "section": "algebra",
            "topic": "",
            "understand": None,
            "see": None,
            "test": None,
        }
        client = FakeClient(fake_response(payload))
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(client)
        self.assertIn("математикаға қатысты емес", ctx.exception.user_message)
        self.assertEqual(len(client.calls), 1)

    def test_refusal_and_api_errors_are_friendly(self):
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(FakeClient(fake_response(TAXI_CARD, stop_reason="refusal")))
        self.assertIn("бас тартты", ctx.exception.user_message)

        import anthropic
        import httpx2

        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(FakeClient(anthropic.APITimeoutError(request=request)))
        self.assertIn("уақытында жауап бермеді", ctx.exception.user_message)

    @override_settings(ANTHROPIC_API_KEY="")
    def test_missing_key(self):
        with self.assertRaises(ai.GenerationError) as ctx:
            ai.generate_card(
                teacher=self.teacher, source_text="x", grade=8, language="kk", n_questions=6, difficulty="medium"
            )
        self.assertIn("ANTHROPIC_API_KEY", ctx.exception.user_message)

    @override_settings(DAILY_GENERATION_LIMIT=2)
    def test_daily_limit(self):
        for _ in range(2):
            GenerationLog.objects.create(teacher=self.teacher, model="m", ok=True)
        client = FakeClient(fake_response(TAXI_CARD))
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(client)
        self.assertIn("шегі", ctx.exception.user_message)
        self.assertEqual(client.calls, [])

    def test_regenerate_block_and_parallel_test(self):
        card = make_card(self.teacher, content=ai.card_content(ai.CardOut.model_validate(TAXI_CARD)))
        new_test = copy.deepcopy(TAXI_CARD["test"])
        new_test[0]["question"] = "7 км жол қанша тұрады?"
        client = FakeClient(fake_response({"test": new_test}), fake_response({"test": new_test}))
        with mock.patch.object(ai, "_client", return_value=client):
            block = ai.regenerate_block(teacher=self.teacher, card=card, block="test", instruction="Жеңілірек")
            parallel = ai.generate_parallel_test(teacher=self.teacher, card=card)
        self.assertEqual(block[0]["question"], "7 км жол қанша тұрады?")
        self.assertEqual([x["level"] for x in parallel], ["A", "A", "B", "B", "C", "C"])
        self.assertIn("Жеңілірек", client.calls[0]["messages"][0]["content"])
        self.assertEqual(
            list(GenerationLog.objects.values_list("kind", flat=True).order_by("id")),
            [GenerationLog.Kind.BLOCK, GenerationLog.Kind.PARALLEL],
        )


# ---------------------------------------------------------------- ChatGPT (OpenAI) провайдері


def openai_response(payload, finish_reason="stop", refusal=None, model="gpt-5-mini"):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return SimpleNamespace(
        model=model,
        choices=[SimpleNamespace(finish_reason=finish_reason, message=SimpleNamespace(content=text, refusal=refusal))],
        usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=2000),
    )


class FakeOpenAIClient:
    """client.chat.completions.create(...) шақыруларын жазып алып, дайын жауаптарды қайтарады."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@override_settings(AI_PROVIDER="openai", OPENAI_API_KEY="test-openai-key", OPENAI_MODEL="gpt-5-mini", ANTHROPIC_API_KEY="")
class OpenAIProviderTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()

    def generate(self, client):
        with mock.patch.object(ai, "_client", return_value=client):
            return ai.generate_card(
                teacher=self.teacher, source_text="Такси есебі", grade=8, language="kk", n_questions=6, difficulty="medium"
            )

    def test_valid_response_uses_strict_json_schema(self):
        client = FakeOpenAIClient(openai_response(TAXI_CARD))
        card, log = self.generate(client)
        self.assertEqual(card.understand.final_answer, "2200 теңге")
        call = client.calls[0]
        self.assertEqual(call["model"], "gpt-5-mini")
        self.assertEqual(call["messages"][0]["role"], "system")
        self.assertIn("Сынып: 8", call["messages"][0]["content"])
        self.assertEqual(call["messages"][1]["role"], "user")
        fmt = call["response_format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertTrue(fmt["json_schema"]["strict"])
        schema_text = json.dumps(fmt["json_schema"]["schema"])
        self.assertNotIn('"const"', schema_text)
        self.assertNotIn('"minItems"', schema_text)
        self.assertEqual(call["reasoning_effort"], "low")
        log.refresh_from_db()
        self.assertTrue(log.ok)
        self.assertEqual((log.model, log.tokens_in, log.tokens_out), ("gpt-5-mini", 1000, 2000))

    @override_settings(OPENAI_MODEL="gpt-4.1")
    def test_non_reasoning_model_gets_no_reasoning_effort(self):
        client = FakeOpenAIClient(openai_response(TAXI_CARD, model="gpt-4.1"))
        self.generate(client)
        self.assertNotIn("reasoning_effort", client.calls[0])

    def test_invalid_then_valid_is_retried(self):
        client = FakeOpenAIClient(openai_response("{bad"), openai_response(TAXI_CARD))
        card, log = self.generate(client)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual([m["role"] for m in client.calls[1]["messages"]], ["system", "user", "assistant", "user"])
        log.refresh_from_db()
        self.assertEqual(log.tokens_out, 4000)

    def test_refusal_and_length(self):
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(FakeOpenAIClient(openai_response("", refusal="I can't help with that")))
        self.assertIn("бас тартты", ctx.exception.user_message)
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(FakeOpenAIClient(openai_response("{", finish_reason="length"), openai_response("{", finish_reason="length")))
        self.assertIn("талапқа сай болмады", ctx.exception.user_message)

    def test_quota_error_is_friendly(self):
        import httpx2
        import openai

        request = httpx2.Request("POST", "https://api.openai.com/v1/chat/completions")
        response = httpx2.Response(429, request=request)
        error = openai.RateLimitError(
            "You exceeded your current quota", response=response, body={"error": {"code": "insufficient_quota"}}
        )
        with self.assertRaises(ai.GenerationError) as ctx:
            self.generate(FakeOpenAIClient(error))
        self.assertIn("балансы таусылған", ctx.exception.user_message)

    @override_settings(OPENAI_API_KEY="")
    def test_missing_openai_key(self):
        with self.assertRaises(ai.GenerationError) as ctx:
            ai.generate_card(teacher=self.teacher, source_text="x", grade=8, language="kk", n_questions=6, difficulty="medium")
        self.assertIn("OPENAI_API_KEY", ctx.exception.user_message)

    @override_settings(AI_PROVIDER="gemini")
    def test_unknown_provider(self):
        with self.assertRaises(ai.GenerationError) as ctx:
            ai.generate_card(teacher=self.teacher, source_text="x", grade=8, language="kk", n_questions=6, difficulty="medium")
        self.assertIn("AI_PROVIDER", ctx.exception.user_message)


# ---------------------------------------------------------------- Беттер


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key")
class CardPagesTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)

    def post_new(self, client, **overrides):
        data = {
            "source_text": "Шымкентте таксиге отыру 400 теңге, әр километр 150 теңге. 12 км жол қанша тұрады?",
            "grade": 8,
            "language": "kk",
            "n_questions": 6,
            "difficulty": "medium",
            "source_ref": "",
        }
        data.update(overrides)
        with mock.patch.object(ai, "_client", return_value=client):
            return self.client.post(reverse("card_new"), data, follow=True)

    def test_taxi_card_generated_and_checked(self):
        response = self.post_new(FakeClient(fake_response(TAXI_CARD)))
        card = Card.objects.get()
        self.assertRedirects(response, reverse("card_detail", args=[card.pk]))
        self.assertEqual(card.author, self.teacher)
        self.assertEqual(card.status, Card.Status.DRAFT)
        self.assertEqual(card.answer_check, Card.AnswerCheck.OK)
        self.assertEqual(card.content["understand"]["final_answer"], "2200 теңге")
        self.assertEqual(card.generation_logs.count(), 1)
        self.assertContains(response, "2200 теңге")
        self.assertContains(response, "тексерілді")
        self.assertContains(response, "мұғалім әлі бекітпеді")

    def test_wrong_answer_twice_shows_mismatch(self):
        wrong = copy.deepcopy(TAXI_CARD)
        wrong["understand"]["final_answer"] = "2600 теңге"
        client = FakeClient(fake_response(wrong), fake_response(wrong))
        response = self.post_new(client)
        # Бірінші рет ЖИ-ге түзетуге қайта жіберіледі, екінші рет те қате болса — ескертумен сақталады
        self.assertEqual(len(client.calls), 2)
        self.assertIn("Түсін:", client.calls[1]["messages"][2]["content"])
        self.assertEqual(Card.objects.get().answer_check, Card.AnswerCheck.MISMATCH)
        self.assertContains(response, "сәйкес емес")

    def test_numeric_mismatch_is_fixed_on_retry(self):
        duplicate = copy.deepcopy(TAXI_CARD)
        duplicate["test"][2]["options"] = ["400 + 150*8 = 1600 ₸", "1600 ₸", "1200 ₸", "550 ₸"]
        duplicate["test"][2]["correct_index"] = 1
        client = FakeClient(fake_response(duplicate), fake_response(TAXI_CARD))
        self.post_new(client)
        self.assertEqual(len(client.calls), 2)
        self.assertIn("3-сұрақ", client.calls[1]["messages"][2]["content"])
        self.assertEqual(Card.objects.get().answer_check, Card.AnswerCheck.OK)

    def test_generation_error_keeps_form_and_shows_message(self):
        response = self.post_new(FakeClient(fake_response("{bad"), fake_response("{bad")))
        self.assertEqual(Card.objects.count(), 0)
        self.assertContains(response, "талапқа сай болмады")
        self.assertContains(response, "Шымкентте таксиге отыру")

    def test_form_validation(self):
        response = self.post_new(FakeClient(), source_text="", n_questions=12)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Есепті жазыңыз немесе суретін жүктеңіз")
        self.assertEqual(Card.objects.count(), 0)

    def test_other_teacher_card_is_404(self):
        other = make_teacher("other@mail.kz", "Басқа мұғалім")
        card = make_card(other)
        self.assertEqual(self.client.get(reverse("card_detail", args=[card.pk])).status_code, 404)

    def test_new_card_page_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("card_new")).status_code, 302)

    def test_recheck_cards_command_updates_only_the_check(self):
        from io import StringIO

        from django.core.management import call_command

        content = copy.deepcopy(TAXI_CARD)
        content["checks"] = {"overall": "mismatch", "answer": {"status": "mismatch", "message": "ескі"}, "questions": []}
        card = make_card(self.teacher, content=content, answer_check=Card.AnswerCheck.MISMATCH, status=Card.Status.APPROVED)
        updated_at = card.updated_at

        out = StringIO()
        call_command("recheck_cards", "--dry-run", stdout=out)
        self.assertIn("mismatch → ok", out.getvalue())
        card.refresh_from_db()
        self.assertEqual(card.answer_check, Card.AnswerCheck.MISMATCH)  # --dry-run ештеңе сақтамайды

        call_command("recheck_cards", stdout=StringIO())
        card.refresh_from_db()
        self.assertEqual(card.answer_check, Card.AnswerCheck.OK)
        self.assertEqual(card.content["checks"]["answer"]["status"], "ok")
        self.assertEqual((card.status, card.updated_at), (Card.Status.APPROVED, updated_at))

    def test_api_key_never_in_html(self):
        card = make_card(self.teacher, content=TAXI_CARD)
        for url in (reverse("card_new"), reverse("card_detail", args=[card.pk]), reverse("dashboard")):
            self.assertNotContains(self.client.get(url), "test-key")
