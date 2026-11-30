from django.contrib.auth import views as auth_views
from django.urls import path

from . import forms, views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("help/", views.help_page, name="help"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("contact/", views.contact, name="contact"),
    path("register/", views.register, name="register"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("cards/new/", views.card_new, name="card_new"),
    path("cards/<int:pk>/", views.card_detail, name="card_detail"),
    path("cards/<int:pk>/approve/", views.card_approve, name="card_approve"),
    path("cards/<int:pk>/delete/", views.card_delete, name="card_delete"),
    path("cards/<int:pk>/image/", views.card_image, name="card_image"),
    path("cards/<int:pk>/print/", views.card_print, name="card_print"),
    path("cards/<int:pk>/block/<str:block>/", views.card_block, name="card_block"),
    path("cards/<int:pk>/block/<str:block>/edit/", views.card_block_edit, name="card_block_edit"),
    path("cards/<int:pk>/block/<str:block>/regenerate/", views.card_block_regenerate, name="card_block_regenerate"),
    path("cards/scene-preview/", views.scene_preview, name="scene_preview"),
    path("cards/<int:pk>/share/", views.card_share, name="card_share"),
    path("cards/<int:pk>/publish/", views.card_publish, name="card_publish"),
    path("cards/<int:pk>/unpublish/", views.card_unpublish, name="card_unpublish"),
    # Ортақ кітапхана
    path("library/", views.library, name="library"),
    path("library/<int:pk>/", views.library_detail, name="library_detail"),
    path("library/<int:pk>/copy/", views.library_copy, name="library_copy"),
    path("library/<int:pk>/report/", views.library_report, name="library_report"),
    # Тапсырмалар және нәтижелер (мұғалім)
    path("assignments/<int:pk>/", views.assignment_detail, name="assignment_detail"),
    path("assignments/<int:pk>/toggle/", views.assignment_toggle, name="assignment_toggle"),
    path("assignments/<int:pk>/live/", views.live_host, name="live_host"),
    path("assignments/<int:pk>/live/state.json", views.live_host_state, name="live_host_state"),
    path("assignments/<int:pk>/live/control/", views.live_control, name="live_control"),
    path("assignments/<int:pk>/results/", views.assignment_results, name="assignment_results"),
    path("assignments/<int:pk>/results.json", views.assignment_results_json, name="assignment_results_json"),
    path("assignments/<int:pk>/results.csv", views.assignment_results_csv, name="assignment_results_csv"),
    # Оқушы беті (тіркеусіз)
    path("s/", views.student_enter, name="student_enter"),
    path("s/<str:code>/", views.student_page, name="student_page"),
    path("s/<str:code>/answer/", views.student_answer, name="student_answer"),
    path("s/<str:code>/finish/", views.student_finish, name="student_finish"),
    path("s/<str:code>/live/state.json", views.student_live_state, name="student_live_state"),
    path("s/<str:code>/live/answer/", views.student_live_answer, name="student_live_answer"),
    path("s/<str:code>/restart/", views.student_restart, name="student_restart"),
    path("s/<str:code>/survey/", views.student_survey, name="student_survey"),
    # Мұғалімнің кіруі (Django auth)
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(authentication_form=forms.LoginForm, redirect_authenticated_user=True),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "accounts/password_reset/",
        auth_views.PasswordResetView.as_view(
            form_class=forms.PasswordResetForm,
            email_template_name="registration/password_reset_email.txt",
            subject_template_name="registration/password_reset_subject.txt",
        ),
        name="password_reset",
    ),
    path("accounts/password_reset/done/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        "accounts/reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(form_class=forms.SetPasswordForm),
        name="password_reset_confirm",
    ),
    path("accounts/reset/done/", auth_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
]
