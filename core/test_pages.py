"""Жаңа дизайн: логотип, мәзір, футер, ақпараттық беттер."""

from django.test import TestCase, override_settings
from django.urls import reverse

from .tests import make_teacher

PAGES = {
    "about": "Математиканы түсінікті ететін платформа",
    "help": "ТүсінМат-ты қалай қолдану керек",
    "privacy": "Құпиялылық саясаты",
    "terms": "Пайдалану шарттары",
    "contact": "Байланыс",
}


class PagesTests(TestCase):
    def test_info_pages_are_public(self):
        for name, title in PAGES.items():
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, title)

    def test_new_logo_and_footer_on_every_page(self):
        for url in (reverse("home"), reverse("about"), reverse("login"), reverse("register")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'fill="#34d399"')  # «Үш қадам» белгісі (жасыл баған)
                for name in ("about", "help", "privacy", "terms", "contact", "student_enter"):
                    self.assertContains(response, reverse(name))
                self.assertContains(response, "Адасова Камила")

    def test_anonymous_and_teacher_menus(self):
        home = self.client.get(reverse("home"))
        self.assertContains(home, 'id="features"')
        self.assertContains(home, "Мүмкіндіктер")
        self.assertContains(home, "3D фигуралар")
        self.assertContains(home, "Тегін бастау")  # соңғы шақыру тек қонаққа

        self.client.force_login(make_teacher())
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, f'href="{reverse("help")}"')
        self.assertNotContains(self.client.get(reverse("home")), "Тегін бастау")

    def test_help_has_faq(self):
        response = self.client.get(reverse("help"))
        self.assertContains(response, 'id="faq"')
        self.assertContains(response, "Оқушыға тіркелу керек пе?")
        self.assertContains(response, "Тірі викторина")

    @override_settings(CONTACT_EMAIL="info@tusinmat.kz", CONTACT_PHONE="+7 700 000 00 00")
    def test_contacts_come_from_settings(self):
        response = self.client.get(reverse("contact"))
        self.assertContains(response, "mailto:info@tusinmat.kz")
        self.assertContains(response, "tel:+77000000000")
        self.assertNotContains(response, "жақында қосылады")
        self.assertContains(self.client.get(reverse("home")), "mailto:info@tusinmat.kz")  # футерде де

    @override_settings(CONTACT_EMAIL="", CONTACT_PHONE="")
    def test_contact_page_without_contacts(self):
        response = self.client.get(reverse("contact"))
        self.assertContains(response, "жақында қосылады")
        self.assertNotContains(response, "mailto:")

    def test_student_pages_keep_simple_footer_with_privacy(self):
        response = self.client.get(reverse("student_enter"))
        self.assertContains(response, reverse("privacy"))
