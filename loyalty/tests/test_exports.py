"""Тесты выгрузок XLSX и DOCX."""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from zipfile import is_zipfile

from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from loyalty.models import Purchase

from .base import LoyaltyTestCase


class ExportTests(LoyaltyTestCase):
    def test_xlsx_statement_has_correct_type_and_body(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_export_points"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        body = response.content
        self.assertGreater(len(body), 1000)
        self.assertTrue(is_zipfile(BytesIO(body)))
        workbook = load_workbook(BytesIO(body), read_only=True)
        self.assertEqual(workbook.active["A1"].value, "Дата")
        workbook.close()

    def test_xlsx_purchases_report_has_points_spent_column(self):
        Purchase.objects.create(
            participant=self.profile,
            receipt_number="XLSX-SPENT",
            amount=Decimal("1000.00"),
            points_spent=200,
            purchased_at=timezone.now() - timedelta(days=1),
            created_by=self.manager,
        )
        self.client.force_login(self.manager)

        response = self.client.get(reverse("loyalty:manage_export_purchases"))

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        rows = list(workbook.active.iter_rows(values_only=True))
        workbook.close()
        self.assertEqual(
            list(rows[0]),
            ["Дата", "Чек", "Участник", "Карта", "Сумма", "Списано", "Баллы", "Статус"],
        )
        self.assertEqual(rows[1][1], "XLSX-SPENT")
        self.assertEqual(rows[1][5], 200)

    def test_docx_certificate_has_correct_type_and_body(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_export_certificate"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        body = response.content
        self.assertGreater(len(body), 1000)
        self.assertTrue(is_zipfile(BytesIO(body)))
