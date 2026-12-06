"""Тесты сценариев заявки и уведомлений личного кабинета."""

from django.contrib.messages import get_messages
from django.urls import reverse

from loyalty.models import Notification, RedemptionRequest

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
