"""ТүсінМат тесттері: python manage.py test"""

import re

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from . import models
from .models import CODE_ALPHABET, Assignment, Card, TeacherProfile

User = get_user_model()
PASSWORD = "Matematika2026"


def make_teacher(email="aigerim@mail.kz", name="Айгерім Сәрсенова"):
    user = User.objects.create_user(username=email, email=email, password=PASSWORD)
    TeacherProfile.objects.create(user=user, full_name=name, school="№141 мектеп", city="Шымкент")
    return user


def make_card(author, **kwargs):
    defaults = {
        "title": "Такси тарифі: сызықтық функция",
        "grade": 8,
        "section": Card.Section.ALGEBRA,
        "topic": "Сызықтық функция",
        "source_text": "Таксиге отыру 400 теңге, әр км 150 теңге. 12 км қанша тұрады?",
        "content": {},
    }
    defaults.update(kwargs)
    return Card.objects.create(author=author, **defaults)


class RegistrationTests(TestCase):
    def register(self, **overrides):
        data = {
            "full_name": "Айгерім Сәрсенова",
            "school": "№141 мектеп",
            "city": "Шымкент",
            "email": "Aigerim@Mail.kz",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
        data.update(overrides)
        return self.client.post(reverse("register"), data)

    def test_register_creates_teacher_and_logs_in(self):
        response = self.register()
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get()
        self.assertEqual(user.email, "aigerim@mail.kz")
        self.assertEqual(user.username, "aigerim@mail.kz")
        self.assertEqual(user.profile.full_name, "Айгерім Сәрсенова")
        self.assertEqual(user.profile.city, "Шымкент")
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "Айгерім Сәрсенова")

    def test_duplicate_email_rejected(self):
        make_teacher(email="aigerim@mail.kz")
        response = self.register()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "бұрын тіркелген")
        self.assertEqual(User.objects.count(), 1)

    def test_password_mismatch_and_numeric_password(self):
        response = self.register(password2="Basqa2026")
        self.assertContains(response, "Құпиясөздер бірдей емес")
        response = self.register(password1="12345678", password2="12345678")
        self.assertContains(response, "тек цифрдан")
        self.assertEqual(User.objects.count(), 0)

    def test_errors_are_in_kazakh(self):
        response = self.register(email="not-an-email", full_name="")
        self.assertContains(response, "Email дұрыс емес")
        self.assertContains(response, "Бұл өрісті толтырыңыз")
        self.assertNotContains(response, "This field is required")
        self.assertNotContains(response, "Enter a valid email")


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_teacher()

    def test_login_with_email_case_insensitive_then_logout_and_login_again(self):
        response = self.client.post(reverse("login"), {"username": "AIGERIM@mail.kz", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"))

        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("home"))
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")

        response = self.client.post(reverse("login"), {"username": "aigerim@mail.kz", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"))

    def test_wrong_password_shows_kazakh_error(self):
        response = self.client.post(reverse("login"), {"username": "aigerim@mail.kz", "password": "qate-parol"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Email немесе құпиясөз қате")

    def test_password_reset_sends_email_with_link(self):
        response = self.client.post(reverse("password_reset"), {"email": "aigerim@mail.kz"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("құпиясөзді қалпына келтіру", message.subject)
        link = re.search(r"https?://\S+/accounts/reset/\S+/", message.body).group(0)

        # Сілтеме жаңа құпиясөз формасына апарады
        response = self.client.get(link, follow=True)
        self.assertContains(response, "Жаңа құпиясөз")
        form_url = response.redirect_chain[-1][0]
        new_password = "JanaParol2026"
        response = self.client.post(form_url, {"new_password1": new_password, "new_password2": new_password})
        self.assertRedirects(response, reverse("password_reset_complete"))
        self.assertTrue(self.client.login(username="aigerim@mail.kz", password=new_password))


class DashboardTests(TestCase):
    def test_teacher_sees_only_own_cards(self):
        teacher_a = make_teacher("a@mail.kz", "Мұғалім А")
        teacher_b = make_teacher("b@mail.kz", "Мұғалім Б")
        make_card(teacher_a, title="А-ның карточкасы")
        make_card(teacher_b, title="Б-ның карточкасы")

        self.client.force_login(teacher_a)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "А-ның карточкасы")
        self.assertNotContains(response, "Б-ның карточкасы")

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)


class PageTests(TestCase):
    def test_home_page_kazakh_and_no_cdn(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Түсін – Көр – Тексер")
        self.assertContains(response, 'lang="kk"')
        html = response.content.decode()
        # Барлық скрипт пен стиль жергілікті (CDN жоқ)
        for src in re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', html):
            self.assertTrue(src.startswith("/static/"), src)


class ModelTests(TestCase):
    def test_assignment_code_is_six_unambiguous_characters(self):
        teacher = make_teacher()
        card = make_card(teacher)
        codes = {Assignment.objects.create(card=card, teacher=teacher, class_label="8А").code for _ in range(30)}
        self.assertEqual(len(codes), 30)
        for code in codes:
            self.assertEqual(len(code), 6)
            self.assertTrue(set(code) <= set(CODE_ALPHABET))
            self.assertFalse(set(code) & set("0O1IL"))

    def test_all_models_registered_in_admin(self):
        for model in (
            models.TeacherProfile,
            models.Card,
            models.Assignment,
            models.Attempt,
            models.Study,
            models.SurveyResponse,
            models.GenerationLog,
            models.Report,
            User,
        ):
            self.assertIn(model, admin.site._registry, model.__name__)

    def test_admin_pages_open(self):
        admin_user = User.objects.create_superuser("admin@mail.kz", "admin@mail.kz", PASSWORD)
        make_card(make_teacher())
        self.client.force_login(admin_user)
        for name in ("card", "assignment", "attempt", "study", "surveyresponse", "generationlog", "report"):
            response = self.client.get(reverse(f"admin:core_{name}_changelist"))
            self.assertEqual(response.status_code, 200, name)
