"""Тесты массовых действий менеджера с заявками."""

from django.contrib.messages import get_messages
from django.urls import reverse

from loyalty.models import RedemptionRequest
from loyalty.services import approve_redemption, create_redemption, reject_redemption

from .base import LoyaltyTestCase


class BulkRequestTests(LoyaltyTestCase):
    def setUp(self):
        self.profile.points_balance = 1000
        self.profile.save(update_fields=["points_balance", "updated_at"])
        self.new = create_redemption(self.profile, self.reward)
        self.rejected = create_redemption(self.profile, self.reward)
        reject_redemption(self.rejected, self.manager, "Нет в наличии")
        self.approved = create_redemption(self.profile, self.reward)
        approve_redemption(self.approved, self.manager)
        self.client.force_login(self.manager)

    def _message_text(self, response):
        return " ".join(str(message) for message in get_messages(response.wsgi_request))

    def test_bulk_approve_skips_requests_with_wrong_status(self):
        response = self.client.post(
            reverse("loyalty:manage_requests_bulk"),
            {"action": "approve", "selected": [self.new.pk, self.rejected.pk, self.approved.pk]},
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_requests"))
        self.new.refresh_from_db()
        self.assertEqual(self.new.status, RedemptionRequest.Status.APPROVED)
        self.rejected.refresh_from_db()
        self.assertEqual(self.rejected.status, RedemptionRequest.Status.REJECTED)
        self.approved.refresh_from_db()
        self.assertEqual(self.approved.status, RedemptionRequest.Status.APPROVED)
        self.assertIn("Обработано: 1. Пропущено: 2. Ошибок: 0.", self._message_text(response))

    def test_bulk_issue_works_only_for_approved_requests(self):
        response = self.client.post(
            reverse("loyalty:manage_requests_bulk"),
            {"action": "issue", "selected": [self.new.pk, self.approved.pk]},
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_requests"))
        self.new.refresh_from_db()
        self.approved.refresh_from_db()
        self.assertEqual(self.new.status, RedemptionRequest.Status.NEW)
        self.assertEqual(self.approved.status, RedemptionRequest.Status.ISSUED)
        self.assertIn("Обработано: 1. Пропущено: 1.", self._message_text(response))

    def test_bulk_without_selection_warns(self):
        response = self.client.post(
            reverse("loyalty:manage_requests_bulk"),
            {"action": "approve"},
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_requests"))
        self.assertIn("Выберите хотя бы одну заявку.", self._message_text(response))
