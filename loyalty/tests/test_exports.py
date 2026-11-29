"""Тесты выгрузок XLSX и DOCX."""

from io import BytesIO
from zipfile import is_zipfile

from django.urls import reverse
from openpyxl import load_workbook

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
        body = b"".join(response.streaming_content)
        self.assertGreater(len(body), 1000)
        self.assertTrue(is_zipfile(BytesIO(body)))
        workbook = load_workbook(BytesIO(body), read_only=True)
        self.assertEqual(workbook.active["A1"].value, "Дата")
        workbook.close()
        response.close()

    def test_docx_certificate_has_correct_type_and_body(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_export_certificate"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        body = b"".join(response.streaming_content)
        self.assertGreater(len(body), 1000)
        self.assertTrue(is_zipfile(BytesIO(body)))
        response.close()
