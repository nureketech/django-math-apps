"""Құпиясөз тексерушілері (Django-ның қазақша аудармасы толық емес, сондықтан өз мәтініміз)."""

from django.core.exceptions import ValidationError


class MinimumLengthValidator:
    def __init__(self, min_length=8):
        self.min_length = min_length

    def validate(self, password, user=None):
        if len(password) < self.min_length:
            raise ValidationError(
                f"Құпиясөз кемінде {self.min_length} таңбадан тұруы керек.",
                code="password_too_short",
            )

    def get_help_text(self):
        return f"Кемінде {self.min_length} таңба."


class NumericPasswordValidator:
    def validate(self, password, user=None):
        if password.isdigit():
            raise ValidationError(
                "Құпиясөз тек цифрдан тұрмауы керек: әріп те қосыңыз.",
                code="password_entirely_numeric",
            )

    def get_help_text(self):
        return "Тек цифрдан тұрмасын."
