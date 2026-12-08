"""Тесты сценариев заявки и уведомлений личного кабинета."""

from django.contrib.messages import get_messages
from django.urls import reverse

from loyalty.models import Feedback, Notification, RedemptionRequest

from .base import LoyaltyTestCase


class CabinetRequestTests(LoyaltyTestCase):
    def test_participant_creates_request_and_gets_notification(self):
        self.profile.points_balance = 1000
        self.profile.save(update_fields=["points_balance", "updated_at"])
        self.client.force_login(self.participant)

        response = self.client.post(
            reverse("loyalty:cabinet_request_reward", kwargs={"pk": self.reward.pk}),
            {"comment": "Хочу сертификат"},
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:cabinet_rewards"))
        request_obj = self.profile.requests.get()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.NEW)
        self.assertEqual(request_obj.comment, "Хочу сертификат")
        self.assertTrue(self.participant.notifications.filter(title="Заявка создана").exists())

    def test_insufficient_points_shows_error_and_creates_nothing(self):
        self.profile.points_balance = 50
        self.profile.save(update_fields=["points_balance", "updated_at"])
        self.client.force_login(self.participant)

        response = self.client.post(
            reverse("loyalty:cabinet_request_reward", kwargs={"pk": self.reward.pk}),
            {"comment": "На попробовать"},
            follow=True,
        )

        self.assertFalse(self.profile.requests.exists())
        self.assertIn(
            "Недостаточно баллов",
            " ".join(str(m) for m in get_messages(response.wsgi_request)),
        )

    def test_mark_notifications_read_updates_all_unread(self):
        Notification.objects.create(
            user=self.participant,
            title="Первое",
            message="Текст 1",
        )
        Notification.objects.create(
            user=self.participant,
            title="Второе",
            message="Текст 2",
            is_read=True,
        )
        self.client.force_login(self.participant)

        response = self.client.post(reverse("loyalty:cabinet_notifications_read"), follow=True)

        self.assertRedirects(response, reverse("loyalty:cabinet_notifications"))
        self.assertEqual(self.participant.notifications.filter(is_read=False).count(), 0)


class CabinetSupportTests(LoyaltyTestCase):
    def make_appeal(self, topic="Мой вопрос", user=None, **kwargs):
        data = {
            "name": "Даниил",
            "email": "d@example.com",
            "topic": topic,
            "message": "Текст обращения",
            "user": user,
        }
        data.update(kwargs)
        return Feedback.objects.create(**data)

    def post_support(self):
        return self.client.post(
            reverse("loyalty:cabinet_support"),
            {
                "name": "Даниил",
                "email": "d@example.com",
                "phone": "",
                "topic": "Новый вопрос",
                "message": "Текст",
            },
        )

    def post_response(self, appeal, status, response):
        self.client.force_login(self.manager)
        return self.client.post(
            reverse("loyalty:manage_feedback_detail", kwargs={"pk": appeal.pk}),
            {"status": status, "response": response},
        )

    def test_support_creates_appeal_linked_to_user(self):
        self.client.force_login(self.participant)

        response = self.post_support()

        self.assertEqual(response.status_code, 302)
        appeal = Feedback.objects.get(topic="Новый вопрос")
        self.assertEqual(appeal.user, self.participant)
        self.assertEqual(list(self.participant.appeals.all()), [appeal])

    def test_support_page_shows_empty_state_without_appeals(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_support"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Обращений пока нет")

    def test_support_page_shows_own_status_and_response_and_hides_others(self):
        own = self.make_appeal(
            topic="Мой вопрос",
            user=self.participant,
            status=Feedback.Status.IN_PROGRESS,
            response="Работаем над этим",
        )
        self.make_appeal(topic="Чужой вопрос", user=self.manager)
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_support"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Мой вопрос")
        self.assertContains(response, "В работе")
        self.assertContains(response, "Работаем над этим")
        self.assertNotContains(response, "Чужой вопрос")
        self.assertEqual(list(response.context["appeals"]), [own])

    def test_manager_response_creates_notification(self):
        appeal = self.make_appeal(user=self.participant)

        response = self.post_response(
            appeal, Feedback.Status.IN_PROGRESS, "Принято в работу"
        )

        self.assertEqual(response.status_code, 302)
        notification = self.participant.notifications.get()
        self.assertEqual(notification.title, "Ответ на обращение")
        self.assertIn("Мой вопрос", notification.message)
        self.assertIn("Принято в работу", notification.message)
        self.assertEqual(notification.link, "/cabinet/support/")

    def test_manager_response_status_only_notifies_with_status(self):
        appeal = self.make_appeal(user=self.participant)

        response = self.post_response(appeal, Feedback.Status.CLOSED, "")

        self.assertEqual(response.status_code, 302)
        notification = self.participant.notifications.get()
        self.assertEqual(notification.title, "Статус обращения")
        self.assertIn("Новый статус: Закрыто", notification.message)

    def test_manager_response_without_changes_creates_no_notification(self):
        appeal = self.make_appeal(
            user=self.participant,
            status=Feedback.Status.IN_PROGRESS,
            response="Уже ответили",
        )

        self.post_response(appeal, Feedback.Status.IN_PROGRESS, "Уже ответили")

        self.assertFalse(self.participant.notifications.exists())

    def test_manager_response_without_user_creates_no_notification(self):
        appeal = self.make_appeal(user=None)

        self.post_response(appeal, Feedback.Status.CLOSED, "Готово")

        self.assertFalse(Notification.objects.exists())


class PublicRewardOrderTests(LoyaltyTestCase):
    def set_balance(self, points):
        self.profile.points_balance = points
        self.profile.save(update_fields=["points_balance", "updated_at"])

    def confirm_url(self):
        return reverse("loyalty:cabinet_request_reward", kwargs={"pk": self.reward.pk})

    def test_participant_orders_from_public_catalog_and_sees_requests(self):
        self.set_balance(1000)
        self.client.force_login(self.participant)
        requests_url = reverse("loyalty:cabinet_requests")

        catalog = self.client.get(reverse("loyalty:rewards"))

        self.assertContains(catalog, f'value="{requests_url}"')

        response = self.client.post(
            self.confirm_url(), {"comment": "Из каталога", "next": requests_url}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], requests_url)
        self.assertIn(
            "Заявка на",
            " ".join(str(message) for message in get_messages(response.wsgi_request)),
        )
        self.assertEqual(self.profile.requests.count(), 1)

    def test_anonymous_reaches_confirmation_via_login(self):
        self.set_balance(1000)
        url = self.confirm_url()

        first = self.client.get(url)

        self.assertEqual(first.status_code, 302)
        login_url = first["Location"]
        self.assertIn(reverse("loyalty:login"), login_url)

        logged_in = self.client.post(
            login_url, {"username": "participant", "password": "Participant12345"}
        )

        self.assertEqual(logged_in.status_code, 302)
        self.assertEqual(logged_in["Location"], url)

        confirmation = self.client.get(url)

        self.assertEqual(confirmation.status_code, 200)
        self.assertContains(confirmation, self.reward.name)

        created = self.client.post(url, {"comment": "После входа"})

        self.assertEqual(created.status_code, 302)
        self.assertEqual(self.profile.requests.count(), 1)

    def test_insufficient_points_renders_confirmation_with_error(self):
        self.set_balance(50)
        self.client.force_login(self.participant)

        response = self.client.post(self.confirm_url(), {"comment": "Не хватит"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Недостаточно баллов")
        self.assertFalse(self.profile.requests.exists())

    def test_zero_stock_disables_form_and_confirmation_shows_error(self):
        self.reward.stock = 0
        self.reward.save(update_fields=["stock"])
        self.set_balance(1000)
        self.client.force_login(self.participant)
        url = self.confirm_url()

        catalog = self.client.get(reverse("loyalty:rewards"))

        self.assertEqual(catalog.status_code, 200)
        self.assertContains(catalog, "Закончилась")
        self.assertNotContains(catalog, f'action="{url}"')

        confirmation = self.client.get(url)

        self.assertEqual(confirmation.status_code, 200)
        self.assertContains(confirmation, "Награда закончилась")

        response = self.client.post(url, {"comment": ""})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Награда закончилась")
        self.assertFalse(self.profile.requests.exists())

    def test_unsafe_next_is_ignored(self):
        self.set_balance(1000)
        self.client.force_login(self.participant)

        response = self.client.post(
            self.confirm_url(),
            {"comment": "", "next": "https://example.org/phishing"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("loyalty:cabinet_rewards"))

    def test_public_catalog_shows_form_for_participant_and_login_for_anonymous(self):
        self.set_balance(1000)
        url = self.confirm_url()
        self.client.force_login(self.participant)

        participant_page = self.client.get(reverse("loyalty:rewards"))

        self.assertEqual(participant_page.status_code, 200)
        self.assertContains(participant_page, f'action="{url}"')
        self.assertContains(participant_page, 'name="next"')

        self.client.logout()

        anonymous_page = self.client.get(reverse("loyalty:rewards"))

        self.assertEqual(anonymous_page.status_code, 200)
        self.assertContains(anonymous_page, f"{reverse('loyalty:login')}?next=")
        self.assertContains(anonymous_page, url)
        self.assertContains(anonymous_page, "Войти и получить")
        self.assertNotContains(anonymous_page, f'action="{url}"')
