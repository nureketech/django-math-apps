"""Формалар. Django-ның қазақша аудармасы толық емес, сондықтан қате мәтіндері осында жазылған."""

import hmac

from django import forms
from django.conf import settings
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import get_user_model, password_validation

from . import images

User = get_user_model()

REQUIRED = {"required": "Бұл өрісті толтырыңыз."}
EMAIL_ERRORS = {**REQUIRED, "invalid": "Email дұрыс емес. Мысалы: aigerim@mail.kz"}


def text_input(placeholder="", **attrs):
    return forms.TextInput(attrs={"class": "input", "placeholder": placeholder, **attrs})


def normalize_invite_code(code):
    """«mektep 97» → «MEKTEP97»: бас/кіші әріп пен бос орын ескерілмейді."""
    return "".join(str(code).split()).upper()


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Шақыру коды .env-те REGISTRATION_CODE берілсе ғана сұралады
        if settings.REGISTRATION_CODES:
            self.fields["invite_code"] = forms.CharField(
                label="Шақыру коды",
                max_length=64,
                error_messages=REQUIRED,
                help_text="Кодты ТүсінМат әкімшісінен немесе мектеп әкімшілігінен сұраңыз.",
                widget=text_input("Мысалы: MEKTEP97", autocomplete="off", autocapitalize="characters", spellcheck="false"),
            )

    def clean_invite_code(self):
        code = normalize_invite_code(self.cleaned_data["invite_code"])
        # compare_digest — уақыт бойынша кодты табу мүмкін болмауы үшін
        if not any(hmac.compare_digest(code, normalize_invite_code(valid)) for valid in settings.REGISTRATION_CODES):
            raise forms.ValidationError("Шақыру коды қате. Кодты әкімшіден қайта сұраңыз.")
        return code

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


IMAGE_ERRORS = {
    "invalid_image": "Файл сурет емес немесе бүлінген. Басқа сурет таңдаңыз.",
    "invalid": "Файл жүктелмеді. Қайта таңдаңыз.",
    "empty": "Файл бос. Басқа сурет таңдаңыз.",
}


def image_input():
    return forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp,image/gif,image/bmp,image/*"})


def clean_image_field(uploaded):
    """Суретті тексеріп, кішірейтілген JPEG-ке айналдырады (ContentFile) немесе None."""
    if not uploaded:
        return None
    try:
        return images.prepare(uploaded)
    except images.ImageError as exc:
        raise forms.ValidationError(str(exc)) from exc


class CardCreateForm(forms.Form):
    """F2: есеп мәтіні немесе тақырып және/немесе есептің суреті; сынып, тіл, тест саны, күрделілік, дереккөз."""

    source_text = forms.CharField(
        label="Есеп немесе тақырып",
        max_length=2000,
        required=False,
        help_text="Суретін жүктесеңіз, мәтін міндетті емес: қай есепті шешу керегін ғана жазсаңыз жеткілікті.",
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
    image = forms.ImageField(
        label="Есептің суреті (міндетті емес)",
        required=False,
        error_messages=IMAGE_ERRORS,
        widget=image_input(),
    )

    def clean_source_text(self):
        return self.cleaned_data["source_text"].strip()

    def clean_image(self):
        return clean_image_field(self.cleaned_data.get("image"))

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("source_text") and not cleaned.get("image") and "image" not in self.errors:
            self.add_error("source_text", "Есепті жазыңыз немесе суретін жүктеңіз.")
        return cleaned


class CardImageForm(forms.Form):
    """Карточканың суретін қосу немесе ауыстыру."""

    image = forms.ImageField(label="Есептің суреті", error_messages={**REQUIRED, **IMAGE_ERRORS}, widget=image_input())

    def clean_image(self):
        return clean_image_field(self.cleaned_data.get("image"))


class AssignmentForm(forms.Form):
    """F6: сыныпқа беру — сынып атауы, режим, сауалнама."""

    class_label = forms.CharField(
        label="Сынып атауы",
        max_length=50,
        error_messages=REQUIRED,
        widget=text_input("Мысалы: 8 «А»", autofocus=True),
    )
    mode = forms.ChoiceField(
        label="Режим",
        initial="practice",
        choices=[
            ("practice", "Жаттығу"),
            ("pre", "Алдын ала тест"),
            ("post", "Кейінгі тест"),
            ("live", "Тірі викторина"),
        ],
        error_messages=REQUIRED,
        widget=forms.RadioSelect,
    )
    survey_enabled = forms.BooleanField(
        label="Тесттен кейін қысқа сауалнама (1–5 баға)",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "size-5 rounded accent-indigo-600"}),
    )


class StudentNameForm(forms.Form):
    student_name = forms.CharField(
        label="Атыңыз немесе лақап атыңыз",
        max_length=60,
        error_messages={**REQUIRED, "max_length": "Ат тым ұзын (ең көбі 60 таңба)."},
        widget=forms.TextInput(
            attrs={
                "class": "input text-lg",
                "placeholder": "Мысалы: Айбек",
                "autocomplete": "off",
                "autofocus": True,
                "enterkeyhint": "go",
            }
        ),
    )

    def clean_student_name(self):
        name = " ".join(self.cleaned_data["student_name"].split())
        if not name:
            raise forms.ValidationError("Атыңызды жазыңыз.")
        return name


LIKERT_CHOICES = [(i, str(i)) for i in range(1, 6)]


class SurveyForm(forms.Form):
    q1 = forms.TypedChoiceField(choices=LIKERT_CHOICES, coerce=int, widget=forms.RadioSelect)
    q2 = forms.TypedChoiceField(choices=LIKERT_CHOICES, coerce=int, widget=forms.RadioSelect)
    q3 = forms.TypedChoiceField(choices=LIKERT_CHOICES, coerce=int, widget=forms.RadioSelect)
    q4 = forms.TypedChoiceField(choices=LIKERT_CHOICES, coerce=int, widget=forms.RadioSelect)
    comment = forms.CharField(max_length=500, required=False)


# ---------------------------------------------------------------- Блокты түзету (мұғалім)


def _to_float(value):
    text = str(value).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    return float(text)


def _text(value):
    return str(value or "").strip()


def _clean_check(raw, label, errors):
    raw = raw if isinstance(raw, dict) else {}
    expression = _text(raw.get("expression"))
    if not expression:
        return None
    try:
        expected = _to_float(raw.get("expected"))
    except (TypeError, ValueError):
        errors.append(f"{label}: күтілетін мән сан болуы керек.")
        return None
    return {"expression": expression[:300], "expected": expected}


def clean_understand(data):
    errors = []
    steps = []
    for i, step in enumerate(data.get("steps") or [], 1):
        if not isinstance(step, dict):
            continue
        text, why = _text(step.get("text")), _text(step.get("why"))
        if not text and not why:
            continue
        if not text:
            errors.append(f"{i}-қадамның мәтіні бос.")
        steps.append({"text": text, "why": why})
    if not steps:
        errors.append("Кемінде бір шешім қадамы керек.")
    if len(steps) > 10:
        errors.append("Қадамдар тым көп (ең көбі 10).")
    final_answer = _text(data.get("final_answer"))
    if not final_answer:
        errors.append("Соңғы жауапты жазыңыз.")
    check = _clean_check(data.get("check"), "Тексеру өрнегі", errors)
    mistakes = [_text(m) for m in data.get("common_mistakes") or [] if _text(m)]
    from .ai import strip_math_delimiters

    theory = data.get("theory") if isinstance(data.get("theory"), dict) else {}
    formulas = []
    for f in theory.get("formulas") or []:
        latex = strip_math_delimiters(f.get("latex")) if isinstance(f, dict) else ""
        if latex:  # мұғалім $...$ жазса да, шаблон формуланы өзі орайды
            formulas.append({"latex": latex[:300], "meaning": _text(f.get("meaning"))[:300]})
    clean = {
        "theory": {"definition": _text(theory.get("definition"))[:1500], "formulas": formulas[:6]},
        "problem": _text(data.get("problem"))[:2000],
        "steps": steps,
        "final_answer": final_answer,
        "check": check,
        "common_mistakes": mistakes[:5],
    }
    return clean, errors


def clean_see(data):
    from pydantic import TypeAdapter
    from pydantic import ValidationError as PydanticValidationError

    from .ai import PICTURES, Visual, solid_problems
    from .scenes import clean_scene

    errors = []
    examples = []
    for example in data.get("life_examples") or []:
        if not isinstance(example, dict):
            continue
        title, text = _text(example.get("title")), _text(example.get("text"))
        if title or text:
            clean = {"title": title, "text": text, "scene": clean_scene(example.get("scene")), "fact": _text(example.get("fact"))[:200]}
            if example.get("picture") in PICTURES:  # ескі карточканың белгішесі (суреті жоқ болса көрсетіледі)
                clean["picture"] = example["picture"]
            examples.append(clean)
    if not examples:
        errors.append("Кемінде бір өмірлік мысал керек.")
    visual = data.get("visual") or {"type": "none", "caption": ""}
    if isinstance(visual, dict) and visual.get("data") == "__invalid__":
        errors.append("Сызба деректері JSON түрінде дұрыс жазылмаған.")
        visual_clean = visual
    else:
        try:
            parsed = TypeAdapter(Visual).validate_python(visual)
            visual_clean = parsed.model_dump()
            if parsed.type == "solid_3d":
                errors += [msg.replace("solid_3d", "3D модель", 1) for msg in solid_problems(parsed.data)]
        except PydanticValidationError as exc:
            first = exc.errors()[0]
            where = " → ".join(str(p) for p in first.get("loc", ()) if not str(p).endswith("Visual"))
            errors.append(f"Визуал деректерінде қате бар{f' ({where})' if where else ''}.")
            visual_clean = visual
    return {"life_examples": examples[:3], "visual": visual_clean}, errors


def clean_test(data):
    errors = []
    questions = []
    for i, q in enumerate(data if isinstance(data, list) else [], 1):
        if not isinstance(q, dict):
            continue
        question = _text(q.get("question"))
        options = [_text(o) for o in (q.get("options") or [])][:4]
        while len(options) < 4:
            options.append("")
        level = q.get("level") if q.get("level") in ("A", "B", "C") else "A"
        try:
            correct = int(q.get("correct_index"))
        except (TypeError, ValueError):
            correct = -1
        if not question:
            errors.append(f"{i}-сұрақтың мәтіні бос.")
        if any(not o for o in options):
            errors.append(f"{i}-сұрақта 4 нұсқаның бәрін толтырыңыз.")
        elif len(set(options)) != 4:
            errors.append(f"{i}-сұрақтың нұсқалары қайталанбауы керек.")
        if not 0 <= correct <= 3:
            errors.append(f"{i}-сұрақтың дұрыс жауабын белгілеңіз.")
        check = _clean_check(q.get("check"), f"{i}-сұрақтың тексеру өрнегі", errors)
        questions.append(
            {
                "level": level,
                "question": question,
                "options": options,
                "correct_index": correct,
                "explanation": _text(q.get("explanation")),
                "check": check,
            }
        )
    if not questions:
        errors.append("Кемінде бір сұрақ керек.")
    if len(questions) > 15:
        errors.append("Сұрақтар тым көп (ең көбі 15).")
    return questions, errors


BLOCK_CLEANERS = {"understand": clean_understand, "see": clean_see, "test": clean_test}


def clean_block(block, data):
    """Мұғалім түзеткен блокты тексереді. Қайтарады: (таза деректер, қазақша қателер тізімі)."""
    if block == "test":
        return clean_test(data)
    if not isinstance(data, dict):
        return data, ["Деректер дұрыс емес."]
    return BLOCK_CLEANERS[block](data)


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
