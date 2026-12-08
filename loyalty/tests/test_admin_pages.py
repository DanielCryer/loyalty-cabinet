"""Тесты страниц администратора и массовых действий Django admin."""

from django.urls import reverse

from loyalty.models import AuditLog, FAQ, Feedback, News, Notification, RedemptionRequest, User
from loyalty.services import approve_redemption, create_redemption, reject_redemption

from .base import LoyaltyTestCase


class AdminPageTests(LoyaltyTestCase):
    def test_manager_cannot_open_admin_pages_or_see_their_menu(self):
        self.client.force_login(self.manager)

        for url_name in ("loyalty:manage_audit", "loyalty:manage_notifications"):
            with self.subTest(url_name=url_name):
                self.assertEqual(self.client.get(reverse(url_name)).status_code, 403)

        dashboard = self.client.get(reverse("loyalty:manage_dashboard"))
        self.assertNotContains(dashboard, reverse("loyalty:manage_audit"))
        self.assertNotContains(dashboard, reverse("loyalty:manage_notifications"))

    def test_admin_can_open_admin_pages_and_see_their_menu(self):
        self.client.force_login(self.admin)

        for url_name in ("loyalty:manage_audit", "loyalty:manage_notifications"):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, reverse("loyalty:manage_audit"))
                self.assertContains(response, reverse("loyalty:manage_notifications"))

    def test_admin_pages_show_breadcrumbs_and_content(self):
        self.client.force_login(self.admin)
        AuditLog.objects.create(
            user=self.admin,
            action="Проверочное действие",
            entity="Purchase",
            entity_id="42",
        )

        audit = self.client.get(reverse("loyalty:manage_audit"))
        self.assertContains(audit, "Хлебные крошки")
        self.assertContains(audit, "Проверочное действие")

        mailing = self.client.get(reverse("loyalty:manage_notifications"))
        self.assertContains(mailing, "Хлебные крошки")
        self.assertContains(mailing, 'name="title"')
        self.assertContains(mailing, 'name="audience"')

    def test_rewards_and_content_search_filter_lists(self):
        self.client.force_login(self.manager)
        News.objects.create(title="Уникальная новость", slug="unique-news", body="Текст")

        rewards = self.client.get(reverse("loyalty:manage_rewards"), {"q": "нет-такой-награды"})
        self.assertNotContains(rewards, self.reward.name)

        content = self.client.get(reverse("loyalty:manage_content"), {"q": "Уникальная новость"})
        self.assertContains(content, "Уникальная новость")

        content = self.client.get(reverse("loyalty:manage_content"), {"q": "нет-такого-контента"})
        self.assertNotContains(content, "Уникальная новость")

    def test_manager_creates_news_and_sees_it_in_content(self):
        self.client.force_login(self.manager)
        form_page = self.client.get(reverse("loyalty:manage_news_create"))
        self.assertEqual(form_page.status_code, 200)

        response = self.client.post(
            reverse("loyalty:manage_news_create"),
            {
                "title": "Новость через форму",
                "slug": "news-via-form",
                "excerpt": "Краткое описание",
                "body": "Текст новости через форму.",
                "published_at": "2026-12-08 12:00",
                "is_published": "on",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_content"))
        self.assertContains(response, "Новость через форму")
        news = News.objects.get(slug="news-via-form")
        self.assertEqual(news.author, self.manager)
        content = self.client.get(reverse("loyalty:manage_content"))
        self.assertEqual(content.status_code, 200)
        self.assertContains(content, "Новость через форму")

    def test_manager_creates_faq_and_sees_it_in_content(self):
        self.client.force_login(self.manager)
        form_page = self.client.get(reverse("loyalty:manage_faq_create"))
        self.assertEqual(form_page.status_code, 200)

        response = self.client.post(
            reverse("loyalty:manage_faq_create"),
            {
                "question": "Как получить карту?",
                "answer": "Зарегистрируйтесь на сайте.",
                "order": "1",
                "is_published": "on",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_content"))
        self.assertContains(response, "Как получить карту?")
        faq = FAQ.objects.get(question="Как получить карту?")
        self.assertEqual(faq.answer, "Зарегистрируйтесь на сайте.")
        content = self.client.get(reverse("loyalty:manage_content"))
        self.assertEqual(content.status_code, 200)
        self.assertContains(content, "Как получить карту?")

    def test_audit_search_by_action_entity_and_user(self):
        login = AuditLog.objects.create(
            user=self.admin,
            action="Вход",
            entity="User",
            entity_id=str(self.admin.pk),
        )
        news = AuditLog.objects.create(
            user=self.manager,
            action="Изменение новости",
            entity="News",
            entity_id="1",
        )
        self.client.force_login(self.admin)

        cases = (
            ("Вход", [login]),
            ("News", [news]),
            ("manager", [news]),
            ("Менеджерова", [news]),
        )
        for query, expected in cases:
            with self.subTest(query=query):
                response = self.client.get(reverse("loyalty:manage_audit"), {"q": query})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["page_obj"]), expected)

        response = self.client.get(reverse("loyalty:manage_audit"), {"action": "Вход"})
        self.assertEqual(list(response.context["page_obj"]), [login])

    def test_audit_is_paginated_by_50(self):
        AuditLog.objects.bulk_create(
            [AuditLog(user=self.admin, action="Проверка") for _ in range(51)]
        )
        self.client.force_login(self.admin)

        first_page = self.client.get(reverse("loyalty:manage_audit"))
        self.assertEqual(len(first_page.context["page_obj"]), 50)
        self.assertEqual(first_page.context["page_obj"].paginator.per_page, 50)

        second_page = self.client.get(reverse("loyalty:manage_audit"), {"page": 2})
        self.assertEqual(len(second_page.context["page_obj"]), 1)


class NotificationMailingTests(LoyaltyTestCase):
    def setUp(self):
        self.client.force_login(self.admin)
        self.other_participant = User.objects.create_user(
            username="participant2",
            role=User.Role.PARTICIPANT,
        )
        self.other_manager = User.objects.create_user(
            username="manager2",
            role=User.Role.MANAGER,
        )

    def _mail(self, audience):
        return self.client.post(
            reverse("loyalty:manage_notifications"),
            {
                "title": "Важное объявление",
                "message": "Текст рассылки",
                "audience": audience,
            },
            follow=True,
        )

    def test_mailing_to_participants_only(self):
        response = self._mail("participants")

        self.assertRedirects(response, reverse("loyalty:manage_notifications"))
        self.assertEqual(
            set(Notification.objects.values_list("user_id", flat=True)),
            {self.participant.pk, self.other_participant.pk},
        )
        self.assertContains(response, "Количество получателей: 2.")
        self.assertEqual(
            set(Notification.objects.values_list("title", flat=True)),
            {"Важное объявление"},
        )

    def test_mailing_skips_inactive_users(self):
        inactive = User.objects.create_user(
            username="inactive_participant",
            role=User.Role.PARTICIPANT,
            is_active=False,
        )
        self._mail("participants")

        self.assertFalse(Notification.objects.filter(user=inactive).exists())
        self.assertTrue(Notification.objects.filter(user=self.participant).exists())

    def test_mailing_to_managers_only(self):
        response = self._mail("managers")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(Notification.objects.values_list("user_id", flat=True)),
            {self.manager.pk, self.other_manager.pk},
        )
        self.assertContains(response, "Количество получателей: 2.")

    def test_mailing_to_all_roles(self):
        response = self._mail("all")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(Notification.objects.values_list("user_id", flat=True)),
            {
                self.participant.pk,
                self.other_participant.pk,
                self.manager.pk,
                self.other_manager.pk,
                self.admin.pk,
            },
        )
        self.assertContains(response, "Количество получателей: 5.")

    def test_mailing_requires_all_fields(self):
        response = self.client.post(
            reverse("loyalty:manage_notifications"),
            {"title": " ", "message": "", "audience": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.context["form"].errors),
            {"title", "message", "audience"},
        )
        self.assertFalse(Notification.objects.exists())


class DjangoAdminActionTests(LoyaltyTestCase):
    def setUp(self):
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(self.admin)
        self.profile.points_balance = 1000
        self.profile.save(update_fields=["points_balance", "updated_at"])
        self.new_request = create_redemption(self.profile, self.reward)
        self.approved = create_redemption(self.profile, self.reward)
        approve_redemption(self.approved, self.manager)
        self.rejected = create_redemption(self.profile, self.reward)
        reject_redemption(self.rejected, self.manager, "Нет в наличии")

    def _run_action(self, model_name, action, objects):
        response = self.client.post(
            reverse(f"admin:loyalty_{model_name}_changelist"),
            {
                "action": action,
                "select_across": "0",
                "index": "0",
                "_selected_action": [str(obj.pk) for obj in objects],
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        return response

    def test_approve_selected_skips_requests_with_wrong_status(self):
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        points_before = self.profile.points_balance
        stock_before = self.reward.stock

        response = self._run_action(
            "redemptionrequest",
            "approve_selected",
            [self.new_request, self.approved, self.rejected],
        )

        self.new_request.refresh_from_db()
        self.approved.refresh_from_db()
        self.rejected.refresh_from_db()
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(self.new_request.status, RedemptionRequest.Status.APPROVED)
        self.assertEqual(self.approved.status, RedemptionRequest.Status.APPROVED)
        self.assertEqual(self.rejected.status, RedemptionRequest.Status.REJECTED)
        self.assertEqual(
            self.profile.points_balance,
            points_before - self.new_request.points_spent,
        )
        self.assertEqual(self.reward.stock, stock_before - 1)
        self.assertContains(response, "Одобрено: 1. Пропущено: 2. Ошибок: 0.")

    def test_reject_selected_skips_requests_with_wrong_status(self):
        response = self._run_action(
            "redemptionrequest",
            "reject_selected",
            [self.new_request, self.approved, self.rejected],
        )

        self.new_request.refresh_from_db()
        self.approved.refresh_from_db()
        self.rejected.refresh_from_db()
        self.assertEqual(self.new_request.status, RedemptionRequest.Status.REJECTED)
        self.assertEqual(self.approved.status, RedemptionRequest.Status.APPROVED)
        self.assertEqual(self.rejected.status, RedemptionRequest.Status.REJECTED)
        self.assertContains(response, "Отклонено: 1. Пропущено: 2. Ошибок: 0.")

    def test_issue_selected_skips_requests_with_wrong_status(self):
        response = self._run_action(
            "redemptionrequest",
            "issue_selected",
            [self.approved, self.new_request, self.rejected],
        )

        self.new_request.refresh_from_db()
        self.approved.refresh_from_db()
        self.rejected.refresh_from_db()
        self.assertEqual(self.new_request.status, RedemptionRequest.Status.NEW)
        self.assertEqual(self.approved.status, RedemptionRequest.Status.ISSUED)
        self.assertEqual(self.rejected.status, RedemptionRequest.Status.REJECTED)
        self.assertContains(response, "Выдано: 1. Пропущено: 2. Ошибок: 0.")

    def test_redemption_action_with_only_wrong_statuses_is_safe(self):
        response = self._run_action(
            "redemptionrequest",
            "issue_selected",
            [self.new_request, self.rejected],
        )

        self.new_request.refresh_from_db()
        self.rejected.refresh_from_db()
        self.assertEqual(self.new_request.status, RedemptionRequest.Status.NEW)
        self.assertEqual(self.rejected.status, RedemptionRequest.Status.REJECTED)
        self.assertContains(response, "Выдано: 0. Пропущено: 2. Ошибок: 0.")

    def test_publish_and_unpublish_selected_news(self):
        published = News.objects.create(
            title="Опубликованная новость",
            slug="published-news",
            body="Текст",
            is_published=True,
        )
        draft = News.objects.create(
            title="Черновик",
            slug="draft-news",
            body="Текст",
            is_published=False,
        )

        response = self._run_action("news", "publish_selected", [published, draft])
        published.refresh_from_db()
        draft.refresh_from_db()
        self.assertTrue(published.is_published)
        self.assertTrue(draft.is_published)
        self.assertContains(response, "Опубликовано новостей: 1.")

        response = self._run_action("news", "unpublish_selected", [published, draft])
        published.refresh_from_db()
        draft.refresh_from_db()
        self.assertFalse(published.is_published)
        self.assertFalse(draft.is_published)
        self.assertContains(response, "Снято с публикации новостей: 2.")

    def test_close_selected_feedback(self):
        new = Feedback.objects.create(
            name="Первый",
            email="first@example.com",
            topic="Вопрос",
            message="Текст",
            status=Feedback.Status.NEW,
        )
        in_progress = Feedback.objects.create(
            name="Второй",
            email="second@example.com",
            topic="Вопрос",
            message="Текст",
            status=Feedback.Status.IN_PROGRESS,
        )
        closed = Feedback.objects.create(
            name="Третий",
            email="third@example.com",
            topic="Вопрос",
            message="Текст",
            status=Feedback.Status.CLOSED,
        )

        response = self._run_action("feedback", "close_selected", [new, in_progress, closed])

        new.refresh_from_db()
        in_progress.refresh_from_db()
        closed.refresh_from_db()
        self.assertEqual(new.status, Feedback.Status.CLOSED)
        self.assertEqual(in_progress.status, Feedback.Status.CLOSED)
        self.assertEqual(closed.status, Feedback.Status.CLOSED)
        self.assertEqual(new.processed_by, self.admin)
        self.assertEqual(in_progress.processed_by, self.admin)
        self.assertIsNone(closed.processed_by)
        self.assertContains(response, "Закрыто обращений: 2.")

    def test_close_selected_feedback_notifies_linked_users(self):
        linked = Feedback.objects.create(
            name="Первый",
            email="first@example.com",
            topic="Связанное обращение",
            message="Текст",
            user=self.participant,
            status=Feedback.Status.NEW,
        )
        anonymous = Feedback.objects.create(
            name="Второй",
            email="second@example.com",
            topic="Без пользователя",
            message="Текст",
            status=Feedback.Status.NEW,
        )

        response = self._run_action("feedback", "close_selected", [linked, anonymous])

        linked.refresh_from_db()
        anonymous.refresh_from_db()
        self.assertEqual(linked.status, Feedback.Status.CLOSED)
        self.assertEqual(anonymous.status, Feedback.Status.CLOSED)
        notifications = self.participant.notifications.filter(title="Статус обращения")
        self.assertEqual(notifications.count(), 1)
        self.assertIn("Связанное обращение", notifications.get().message)
        self.assertEqual(notifications.get().link, "/cabinet/support/")
        self.assertContains(response, "Закрыто обращений: 2.")
