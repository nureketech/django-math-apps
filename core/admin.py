"""Django admin: мұғалімдер, карточкалар, нәтижелер, кітапхана модерациясы."""

from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Assignment, Attempt, Card, GenerationLog, Report, Study, SurveyResponse, TeacherProfile

User = get_user_model()


class TeacherProfileInline(admin.StackedInline):
    model = TeacherProfile
    can_delete = False


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [TeacherProfileInline]
    list_display = ("email", "teacher_full_name", "teacher_school", "is_staff", "date_joined")
    search_fields = ("email", "username", "profile__full_name", "profile__school", "profile__city")

    @admin.display(description="аты-жөні")
    def teacher_full_name(self, obj):
        return getattr(getattr(obj, "profile", None), "full_name", "")

    @admin.display(description="мектебі")
    def teacher_school(self, obj):
        return getattr(getattr(obj, "profile", None), "school", "")


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "school", "city", "user")
    search_fields = ("full_name", "school", "city", "user__email")
    list_filter = ("city",)


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "author",
        "grade",
        "section",
        "language",
        "status",
        "is_public",
        "answer_check",
        "copies_count",
        "updated_at",
    )
    list_filter = ("status", "is_public", "answer_check", "grade", "section", "language")
    search_fields = ("title", "topic", "source_text", "author__email", "author__profile__full_name")
    raw_id_fields = ("author", "copied_from")
    readonly_fields = ("created_at", "updated_at", "copies_count")
    actions = ["unpublish"]

    @admin.action(description="Кітапханадан алып тастау")
    def unpublish(self, request, queryset):
        count = queryset.update(is_public=False)
        self.message_user(request, f"{count} карточка кітапханадан алынды.", messages.SUCCESS)


class AttemptInline(admin.TabularInline):
    model = Attempt
    extra = 0
    fields = ("student_name", "score", "max_score", "duration_sec", "finished_at")
    readonly_fields = fields
    can_delete = False


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("code", "class_label", "card", "teacher", "mode", "is_open", "created_at")
    list_filter = ("mode", "is_open")
    search_fields = ("code", "class_label", "card__title", "teacher__email")
    raw_id_fields = ("card", "teacher", "study")
    inlines = [AttemptInline]


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("student_name", "assignment", "score", "max_score", "duration_sec", "created_at", "finished_at")
    list_filter = ("assignment__mode",)
    search_fields = ("student_name", "assignment__code")
    raw_id_fields = ("assignment",)


@admin.register(Study)
class StudyAdmin(admin.ModelAdmin):
    list_display = ("title", "teacher", "card", "created_at")
    search_fields = ("title", "teacher__email", "card__title")
    raw_id_fields = ("teacher", "card")


@admin.register(SurveyResponse)
class SurveyResponseAdmin(admin.ModelAdmin):
    list_display = ("student_name", "assignment", "q1", "q2", "q3", "q4", "created_at")
    search_fields = ("student_name", "assignment__code", "comment")
    raw_id_fields = ("assignment",)


@admin.register(GenerationLog)
class GenerationLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "teacher", "kind", "model", "tokens_in", "tokens_out", "duration_ms", "ok")
    list_filter = ("ok", "kind", "model")
    search_fields = ("teacher__email", "error")
    raw_id_fields = ("teacher", "card")
    date_hierarchy = "created_at"


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("card", "reporter", "resolved", "created_at")
    list_filter = ("resolved",)
    search_fields = ("card__title", "reason", "reporter__email")
    raw_id_fields = ("card", "reporter")
    actions = ["mark_resolved", "unpublish_cards"]

    @admin.action(description="Қаралды деп белгілеу")
    def mark_resolved(self, request, queryset):
        queryset.update(resolved=True)

    @admin.action(description="Карточкаларды кітапханадан алып тастау")
    def unpublish_cards(self, request, queryset):
        Card.objects.filter(reports__in=queryset).update(is_public=False)
        queryset.update(resolved=True)
        self.message_user(request, "Карточкалар кітапханадан алынды.", messages.SUCCESS)
