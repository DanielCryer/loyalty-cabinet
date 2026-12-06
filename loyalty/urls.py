"""Маршруты приложения."""

from django.urls import path

from .views import auth, cabinet, management, public

app_name = "loyalty"

urlpatterns = [
    # Публичная часть.
    path("", public.home, name="home"),
    path("about/", public.about, name="about"),
    path("how-it-works/", public.how_it_works, name="how_it_works"),
    path("levels/", public.levels, name="levels"),
    path("rewards/", public.rewards, name="rewards"),
    path("promotions/", public.promotions, name="promotions"),
    path("news/", public.news_list, name="news_list"),
    path("news/<slug:slug>/", public.news_detail, name="news_detail"),
    path("faq/", public.faq, name="faq"),
    path("contacts/", public.contacts, name="contacts"),
    path("feedback/", public.feedback, name="feedback"),
    path("privacy/", public.privacy, name="privacy"),
    path("help/", public.help_page, name="help"),
    # Аутентификация.
    path("login/", auth.login_view, name="login"),
    path("register/", auth.register, name="register"),
    path("logout/", auth.logout_view, name="logout"),
    path("after-login/", auth.after_login, name="after_login"),
    # Личный кабинет.
    path("cabinet/", cabinet.dashboard, name="cabinet_dashboard"),
    path("cabinet/history/", cabinet.history, name="cabinet_history"),
    path("cabinet/rewards/", cabinet.rewards, name="cabinet_rewards"),
    path(
        "cabinet/rewards/<int:pk>/request/",
        cabinet.request_reward,
        name="cabinet_request_reward",
    ),
    path("cabinet/requests/", cabinet.requests_list, name="cabinet_requests"),
    path("cabinet/profile/", cabinet.profile_view, name="cabinet_profile"),
    path("cabinet/notifications/", cabinet.notifications, name="cabinet_notifications"),
    path(
        "cabinet/notifications/read/",
        cabinet.mark_notifications_read,
        name="cabinet_notifications_read",
    ),
    path("cabinet/support/", cabinet.support, name="cabinet_support"),
    path("cabinet/export/points/", cabinet.export_points, name="cabinet_export_points"),
    path(
        "cabinet/export/certificate/",
        cabinet.export_certificate,
        name="cabinet_export_certificate",
    ),
    # Панель управления.
    path("manage/", management.dashboard, name="manage_dashboard"),
    path("manage/participants/", management.participants, name="manage_participants"),
    path(
        "manage/participants/<int:pk>/",
        management.participant_detail,
        name="manage_participant",
    ),
    path("manage/purchases/", management.purchases, name="manage_purchases"),
    path("manage/purchases/new/", management.purchase_create, name="manage_purchase_create"),
    path(
        "manage/purchases/<int:pk>/cancel/",
        management.purchase_cancel,
        name="manage_purchase_cancel",
    ),
    path("manage/purchases/import/", management.purchase_import, name="manage_purchase_import"),
    path("manage/rewards/", management.rewards_manage, name="manage_rewards"),
    path("manage/rewards/new/", management.reward_form, name="manage_reward_create"),
    path("manage/rewards/<int:pk>/edit/", management.reward_form, name="manage_reward_edit"),
    path("manage/requests/", management.requests_manage, name="manage_requests"),
    path("manage/requests/bulk/", management.requests_bulk, name="manage_requests_bulk"),
    path(
        "manage/requests/<int:pk>/<str:action>/",
        management.request_action,
        name="manage_request_action",
    ),
    path("manage/content/", management.content, name="manage_content"),
    path("manage/content/news/new/", management.news_form, name="manage_news_create"),
    path("manage/content/news/<int:pk>/edit/", management.news_form, name="manage_news_edit"),
    path("manage/content/faq/new/", management.faq_form, name="manage_faq_create"),
    path("manage/content/faq/<int:pk>/edit/", management.faq_form, name="manage_faq_edit"),
    path(
        "manage/content/promotions/new/",
        management.promotion_form,
        name="manage_promotion_create",
    ),
    path(
        "manage/content/promotions/<int:pk>/edit/",
        management.promotion_form,
        name="manage_promotion_edit",
    ),
    path("manage/feedback/", management.feedback_list, name="manage_feedback"),
    path("manage/feedback/<int:pk>/", management.feedback_detail, name="manage_feedback_detail"),
    path("manage/reports/", management.reports, name="manage_reports"),
    path("manage/export/purchases/", management.export_purchases, name="manage_export_purchases"),
    path("manage/export/requests/", management.export_requests, name="manage_export_requests"),
    path("manage/export/summary/", management.export_summary, name="manage_export_summary"),
    path("manage/settings/", management.settings_view, name="manage_settings"),
    path("manage/settings/levels/new/", management.level_form, name="manage_level_create"),
    path("manage/settings/levels/<int:pk>/edit/", management.level_form, name="manage_level_edit"),
    path("manage/audit/", management.audit_log, name="manage_audit"),
    path("manage/notifications/", management.notifications, name="manage_notifications"),
]
