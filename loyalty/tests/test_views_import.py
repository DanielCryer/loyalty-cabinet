"""Тесты страницы импорта покупок из CSV."""

from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from loyalty.models import Purchase

from .base import LoyaltyTestCase


class PurchaseImportViewTests(LoyaltyTestCase):
    def upload(self, content):
        return SimpleUploadedFile(
            "purchases.csv",
            content.encode("utf-8-sig"),
            content_type="text/csv",
        )

    def _message_text(self, response):
        return " ".join(str(message) for message in get_messages(response.wsgi_request))

    def test_manager_uploads_csv_and_sees_result(self):
        self.client.force_login(self.manager)
        content = (
            "receipt_number,card_number,amount,purchased_at,comment\n"
            f"VIEW-CSV-1,{self.profile.card_number},800,2026-12-01T10:00:00,Импорт\n"
        )

        response = self.client.post(
            reverse("loyalty:manage_purchase_import"),
            {"file": self.upload(content)},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Purchase.objects.filter(receipt_number="VIEW-CSV-1").count(), 1)
        self.assertIn("Импортировано покупок: 1.", self._message_text(response))
        self.assertEqual(response.context["result"]["errors"], [])

    def test_missing_columns_are_reported_without_creating_purchases(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse("loyalty:manage_purchase_import"),
            {"file": self.upload("card_number,amount\nLP-001,100\n")},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Purchase.objects.exists())
        self.assertIn("receipt_number", self._message_text(response))

    def test_participant_cannot_open_import_page(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:manage_purchase_import"))

        self.assertEqual(response.status_code, 403)
