"""Тесты формы ввода покупки и проверки номера чека."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from loyalty.forms import PurchaseForm
from loyalty.models import Purchase, StoreSettings

from .base import LoyaltyTestCase


class PurchaseFormTests(LoyaltyTestCase):
    def data(self, **overrides):
        data = {
            "participant": self.profile.pk,
            "receipt_number": "FORM-001",
            "purchased_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
            "amount": "1000.00",
            "comment": "Чек через форму",
        }
        data.update(overrides)
        return data

    def set_balance(self, points):
        self.profile.points_balance = points
        self.profile.save(update_fields=["points_balance", "updated_at"])

    def test_valid_form_creates_purchase(self):
        form = PurchaseForm(data=self.data())

        self.assertTrue(form.is_valid(), form.errors)
        purchase = form.save()

        self.assertEqual(purchase.receipt_number, "FORM-001")
        self.assertEqual(purchase.amount, Decimal("1000.00"))
        self.assertEqual(purchase.participant, self.profile)

    def test_receipt_duplicate_is_case_insensitive(self):
        Purchase.objects.create(
            participant=self.profile,
            receipt_number="FORM-001",
            amount=Decimal("100.00"),
            purchased_at=timezone.now() - timedelta(days=1),
            created_by=self.manager,
        )
        form = PurchaseForm(data=self.data(receipt_number=" form-001 "))

        self.assertFalse(form.is_valid())
        self.assertIn("receipt_number", form.errors)

    def test_editing_same_purchase_keeps_its_receipt(self):
        purchase = Purchase.objects.create(
            participant=self.profile,
            receipt_number="FORM-001",
            amount=Decimal("100.00"),
            purchased_at=timezone.now() - timedelta(days=1),
            created_by=self.manager,
        )
        form = PurchaseForm(data=self.data(amount="2500.00"), instance=purchase)

        self.assertTrue(form.is_valid(), form.errors)
        form.save()

        purchase.refresh_from_db()
        self.assertEqual(purchase.amount, Decimal("2500.00"))

    def test_zero_amount_is_rejected(self):
        form = PurchaseForm(data=self.data(amount="0"))

        self.assertFalse(form.is_valid())
        self.assertIn("amount", form.errors)

    def test_points_spent_within_limit_is_saved(self):
        self.set_balance(500)

        form = PurchaseForm(data=self.data(points_spent="200"))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().points_spent, 200)

    def test_points_spent_above_balance_is_rejected(self):
        self.set_balance(100)

        form = PurchaseForm(data=self.data(points_spent="150"))

        self.assertFalse(form.is_valid())
        self.assertIn("points_spent", form.errors)
        self.assertIn("100", form.errors["points_spent"][0])

    def test_points_spent_above_percent_limit_is_rejected(self):
        self.set_balance(1000)

        form = PurchaseForm(data=self.data(points_spent="501"))

        self.assertFalse(form.is_valid())
        self.assertIn("points_spent", form.errors)
        self.assertIn("500", form.errors["points_spent"][0])

    def test_percent_limit_is_taken_from_store_settings(self):
        self.set_balance(1000)
        StoreSettings.objects.filter(pk=1).update(max_spend_percent=20)

        form = PurchaseForm(data=self.data(points_spent="201"))

        self.assertFalse(form.is_valid())
        self.assertIn("points_spent", form.errors)
        self.assertIn("200", form.errors["points_spent"][0])
        self.assertTrue(PurchaseForm(data=self.data(points_spent="200")).is_valid())
