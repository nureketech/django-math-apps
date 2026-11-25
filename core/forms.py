"""Формалар. Django-ның қазақша аудармасы толық емес, сондықтан қате мәтіндері осында жазылған."""

from django import forms
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import get_user_model, password_validation

User = get_user_model()

REQUIRED = {"required": "Бұл өрісті толтырыңыз."}
EMAIL_ERRORS = {**REQUIRED, "invalid": "Email дұрыс емес. Мысалы: aigerim@mail.kz"}


def text_input(placeholder="", **attrs):
    return forms.TextInput(attrs={"class": "input", "placeholder": placeholder, **attrs})


class RegisterForm(forms.Form):
    full_name = forms.CharField(
        label="Аты-жөніңіз",
        max_length=150,
        error_messages=REQUIRED,
        widget=text_input("Айгерім Сәрсенова", autocomplete="name"),
    )
    school = forms.CharField(
        label="Мектебіңіз",
        max_length=200,
        error_messages=REQUIRED,
        widget=text_input("№141 жалпы орта білім беретін мектеп", autocomplete="organization"),
    )
    city = forms.CharField(
        label="Қалаңыз",
        max_length=100,
        error_messages=REQUIRED,
        widget=text_input("Шымкент", autocomplete="address-level2"),
    )
    email = forms.EmailField(
        label="Email",
        error_messages=EMAIL_ERRORS,
        widget=forms.EmailInput(attrs={"class": "input", "placeholder": "aigerim@mail.kz", "autocomplete": "email"}),
    )
    password1 = forms.CharField(
        label="Құпиясөз",
        strip=False,
        error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
        help_text="Кемінде 8 таңба, тек цифрдан тұрмасын.",
    )
    password2 = forms.CharField(
        label="Құпиясөзді қайталаңыз",
        strip=False,
        error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Бұл email-мен мұғалім бұрын тіркелген. «Кіру» бетін қолданыңыз.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Құпиясөздер бірдей емес.")
        if p1:
            try:
                password_validation.validate_password(p1)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return cleaned


class LoginForm(auth_forms.AuthenticationForm):
    """Мұғалім email арқылы кіреді (email = username)."""

    username = forms.CharField(
        label="Email",
        error_messages=REQUIRED,
        widget=forms.EmailInput(attrs={"class": "input", "autofocus": True, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Құпиясөз",
        strip=False,
        error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password"}),
    )
    error_messages = {
        "invalid_login": "Email немесе құпиясөз қате. Қайта тексеріп көріңіз.",
        "inactive": "Бұл аккаунт уақытша бұғатталған.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class PasswordResetForm(auth_forms.PasswordResetForm):
    email = forms.EmailField(
        label="Email",
        max_length=254,
        error_messages=EMAIL_ERRORS,
        widget=forms.EmailInput(attrs={"class": "input", "autocomplete": "email"}),
    )


class CardCreateForm(forms.Form):
    """F2: есеп мәтіні немесе тақырып; сынып, тіл, тест саны, күрделілік, дереккөз."""

    source_text = forms.CharField(
        label="Есеп немесе тақырып",
        max_length=2000,
        error_messages={**REQUIRED, "max_length": "Мәтін тым ұзын (ең көбі 2000 таңба)."},
        widget=forms.Textarea(
            attrs={
                "class": "input min-h-36 resize-y",
                "rows": 5,
                "placeholder": "Мысалы: Шымкентте таксиге отыру 400 теңге, әр километр 150 теңге. "
                "12 км жол қанша тұрады?\n\nНемесе тек тақырып: «Сызықтық функция»",
            }
        ),
    )
    grade = forms.TypedChoiceField(
        label="Сынып",
        coerce=int,
        initial=8,
        choices=[(g, f"{g}-сынып") for g in range(5, 12)],
        error_messages=REQUIRED,
        widget=forms.Select(attrs={"class": "input"}),
    )
    language = forms.ChoiceField(
        label="Карточка тілі",
        initial="kk",
        choices=[("kk", "Қазақ тілі"), ("ru", "Орыс тілі")],
        error_messages=REQUIRED,
        widget=forms.Select(attrs={"class": "input"}),
    )
    n_questions = forms.TypedChoiceField(
        label="Тест сұрақтарының саны",
        coerce=int,
        initial=6,
        choices=[(n, str(n)) for n in range(5, 11)],
        error_messages=REQUIRED,
        widget=forms.Select(attrs={"class": "input"}),
    )
    difficulty = forms.ChoiceField(
        label="Күрделілігі",
        initial="medium",
        choices=[("basic", "Базалық"), ("medium", "Орта"), ("advanced", "Жоғары")],
        error_messages=REQUIRED,
        widget=forms.Select(attrs={"class": "input"}),
    )
    source_ref = forms.CharField(
        label="Дереккөз (міндетті емес)",
        max_length=300,
        required=False,
        help_text="Есепті оқулықтан алсаңыз, атауы мен бетін жазыңыз.",
        widget=text_input("Мысалы: Алгебра 8, Әбілқасымова А., 2024, 56-бет"),
    )


class SetPasswordForm(auth_forms.SetPasswordForm):
    error_messages = {"password_mismatch": "Құпиясөздер бірдей емес."}
    new_password1 = forms.CharField(
        label="Жаңа құпиясөз",
        strip=False,
        error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
        help_text="Кемінде 8 таңба, тек цифрдан тұрмасын.",
    )
    new_password2 = forms.CharField(
        label="Жаңа құпиясөзді қайталаңыз",
        strip=False,
        error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
    )
