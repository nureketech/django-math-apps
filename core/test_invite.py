"""Тіркелуге шақыру коды (.env: REGISTRATION_CODE)."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import views

User = get_user_model()


class InviteCodeTests(TestCase):
    def setUp(self):
        cache.clear()

    def register(self, **overrides):
        data = {
            "full_name": "Айгерім Сәрсенова",
            "school": "№97 мектеп",
            "city": "Шымкент",
            "email": "aigerim@mail.kz",
            "password1": "Qazaq2026!",
            "password2": "Qazaq2026!",
        }
        data.update(overrides)
        return self.client.post(reverse("register"), data)

    @override_settings(REGISTRATION_CODES=[])
    def test_open_registration_without_code(self):
        self.assertNotContains(self.client.get(reverse("register")), "Шақыру коды")
        self.assertRedirects(self.register(), reverse("dashboard"))
        self.assertTrue(User.objects.filter(email="aigerim@mail.kz").exists())

    @override_settings(REGISTRATION_CODES=["MEKTEP97", "Shymkent-2026"])
    def test_code_is_required_and_checked(self):
        self.assertContains(self.client.get(reverse("register")), "Шақыру коды")

        response = self.register()
        self.assertContains(response, "Бұл өрісті толтырыңыз")
        response = self.register(invite_code="WRONG1")
        self.assertContains(response, "Шақыру коды қате")
        self.assertFalse(User.objects.exists())

        # Бас/кіші әріп пен бос орын ескерілмейді, бірнеше кодтың кез келгені жарайды
        self.assertRedirects(self.register(invite_code=" mektep 97 "), reverse("dashboard"))
        self.client.logout()
        self.assertRedirects(self.register(invite_code="shymkent-2026", email="dana@mail.kz"), reverse("dashboard"))
        self.assertEqual(User.objects.count(), 2)

    @override_settings(REGISTRATION_CODES=["MEKTEP97"])
    def test_too_many_wrong_codes_lock_registration(self):
        for i in range(views.REGISTER_MAX_FAILS):
            self.assertContains(self.register(invite_code=f"GUESS{i}"), "Шақыру коды қате")
        response = self.register(invite_code="MEKTEP97")  # дұрыс код та 15 минут қабылданбайды
        self.assertContains(response, "тым көп рет қате терілді")
        self.assertFalse(User.objects.exists())

        cache.clear()  # 15 минут өтті
        self.assertRedirects(self.register(invite_code="MEKTEP97"), reverse("dashboard"))

    @override_settings(REGISTRATION_CODES=["MEKTEP97"])
    def test_other_field_errors_do_not_count_as_guesses(self):
        for _ in range(views.REGISTER_MAX_FAILS + 2):
            self.register(invite_code="MEKTEP97", password2="Basqa2026!")
        self.assertRedirects(self.register(invite_code="MEKTEP97"), reverse("dashboard"))
