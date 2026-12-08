"""Тесты бизнес-логики: баллы, уровни, заявки и CSV-импорт."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone

from loyalty.models import PointTransaction, Purchase, RedemptionRequest, StoreSettings
from loyalty.services import (
    accrue_for_purchase,
    approve_redemption,
    cancel_redemption,
    create_redemption,
    import_purchases_csv,
    issue_redemption,
    reject_redemption,
    reverse_purchase,
)

from .base import LoyaltyTestCase


class PurchaseServiceTests(LoyaltyTestCase):
    def make_purchase(self, amount="1000.00", receipt="R-001", days_ago=1):
        return Purchase.objects.create(
            participant=self.profile,
            receipt_number=receipt,
            amount=Decimal(amount),
            purchased_at=timezone.now() - timedelta(days=days_ago),
            created_by=self.manager,
        )

    def test_accrual_for_purchase_updates_balance_and_transaction(self):
        purchase = self.make_purchase()

        points = accrue_for_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 30)
        self.assertEqual(purchase.points_accrued, 30)
        self.assertEqual(purchase.status, Purchase.Status.CONFIRMED)
        self.assertEqual(self.profile.points_balance, 30)
        self.assertEqual(self.profile.total_spent, Decimal("1000.00"))
        tx = self.profile.transactions.get()
        self.assertEqual(tx.type, PointTransaction.Type.ACCRUAL)
        self.assertEqual(tx.points, 30)
        self.assertEqual(tx.balance_after, 30)
        self.assertEqual(tx.purchase, purchase)

    def test_reverse_purchase_restores_balance_and_totals(self):
        purchase = self.make_purchase()
        accrue_for_purchase(purchase, self.manager)

        points = reverse_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 30)
        self.assertEqual(purchase.status, Purchase.Status.CANCELLED)
        self.assertEqual(self.profile.points_balance, 0)
        self.assertEqual(self.profile.total_spent, Decimal("0.00"))
        tx = self.profile.transactions.get(type=PointTransaction.Type.REVERSAL)
        self.assertEqual(tx.points, -30)
        self.assertEqual(tx.balance_after, 0)

    def test_purchase_cannot_be_cancelled_twice(self):
        purchase = self.make_purchase()
        accrue_for_purchase(purchase, self.manager)
        reverse_purchase(purchase, self.manager)
        self.profile.refresh_from_db()
        balance = self.profile.points_balance
        reversals = self.profile.transactions.filter(
            type=PointTransaction.Type.REVERSAL
        ).count()

        with self.assertRaisesMessage(ValidationError, "Покупка уже отменена"):
            reverse_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, balance)
        self.assertEqual(
            self.profile.transactions.filter(type=PointTransaction.Type.REVERSAL).count(),
            reversals,
        )

    def test_reverse_purchase_allows_negative_balance(self):
        purchase = self.make_purchase()
        accrue_for_purchase(purchase, self.manager)
        self.reward.cost_points = 20
        self.reward.save(update_fields=["cost_points"])
        request_obj = create_redemption(self.profile, self.reward)
        approve_redemption(request_obj, self.manager)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 10)

        points = reverse_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 30)
        self.assertEqual(purchase.status, Purchase.Status.CANCELLED)
        self.assertEqual(self.profile.points_balance, -20)
        self.assertEqual(self.profile.total_spent, Decimal("0.00"))
        tx = self.profile.transactions.get(type=PointTransaction.Type.REVERSAL)
        self.assertEqual(tx.points, -30)
        self.assertEqual(tx.balance_after, -20)
        notification = self.participant.notifications.get(title="Покупка отменена")
        self.assertIn("минус", notification.message)
        self.assertIn("-20", notification.message)

    def test_reverse_purchase_returns_spent_points_and_reverses_accrual(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-007")
        purchase.points_spent = 200
        purchase.save(update_fields=["points_spent"])
        self.assertEqual(accrue_for_purchase(purchase, self.manager), 24)

        points = reverse_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 24)
        self.assertEqual(purchase.status, Purchase.Status.CANCELLED)
        self.assertEqual(self.profile.points_balance, 500)
        self.assertEqual(self.profile.total_spent, Decimal("0.00"))
        reversals = self.profile.transactions.filter(
            purchase=purchase, type=PointTransaction.Type.REVERSAL
        )
        self.assertEqual(reversals.count(), 2)
        returned = reversals.get(points=200)
        self.assertEqual(returned.reason, f"Возврат баллов по чеку {purchase.receipt_number}")
        storno = reversals.get(points=-24)
        self.assertEqual(
            storno.reason, f"Сторно начисления по чеку {purchase.receipt_number}"
        )

    def test_level_is_recalculated_after_accrual_and_reversal(self):
        purchase = self.make_purchase(amount="6000.00")

        accrue_for_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.total_spent, Decimal("6000.00"))
        self.assertEqual(self.profile.level, self.silver)

        reverse_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.total_spent, Decimal("0.00"))
        self.assertEqual(self.profile.level, self.bronze)

    def test_purchase_cannot_be_accrued_twice(self):
        purchase = self.make_purchase()
        accrue_for_purchase(purchase, self.manager)

        with self.assertRaisesMessage(ValidationError, "уже начислены"):
            accrue_for_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 30)
        self.assertEqual(self.profile.transactions.count(), 1)

    def test_points_spent_creates_spending_and_accrues_on_net(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-001")
        purchase.points_spent = 200
        purchase.save(update_fields=["points_spent"])

        points = accrue_for_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 24)
        self.assertEqual(purchase.points_accrued, 24)
        self.assertEqual(self.profile.points_balance, 324)
        self.assertEqual(self.profile.total_spent, Decimal("1000.00"))
        spending = self.profile.transactions.get(type=PointTransaction.Type.SPENDING)
        self.assertEqual(spending.points, -200)
        self.assertEqual(spending.purchase, purchase)
        accrual = self.profile.transactions.get(type=PointTransaction.Type.ACCRUAL)
        self.assertEqual(accrual.points, 24)
        self.assertEqual(accrual.purchase, purchase)

    def test_repeated_processing_does_not_spend_twice(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-002")
        purchase.points_spent = 200
        purchase.save(update_fields=["points_spent"])
        accrue_for_purchase(purchase, self.manager)

        with self.assertRaisesMessage(ValidationError, "уже начислены"):
            accrue_for_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 324)
        self.assertEqual(
            self.profile.transactions.filter(type=PointTransaction.Type.SPENDING).count(),
            1,
        )

    def test_zero_spent_repeat_does_not_spend_twice(self):
        purchase = self.make_purchase(receipt="SPEND-003")
        accrue_for_purchase(purchase, self.manager)

        with self.assertRaisesMessage(ValidationError, "уже начислены"):
            accrue_for_purchase(purchase, self.manager)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 30)
        self.assertFalse(
            self.profile.transactions.filter(type=PointTransaction.Type.SPENDING).exists()
        )

    def test_locked_percent_limit_rejects_excess(self):
        StoreSettings.objects.filter(pk=1).update(max_spend_percent=10)
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-004")
        purchase.points_spent = 101
        purchase.save(update_fields=["points_spent"])

        with self.assertRaisesMessage(ValidationError, "доступно не более 100"):
            accrue_for_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(purchase.points_accrued, 0)
        self.assertEqual(self.profile.points_balance, 500)
        self.assertFalse(self.profile.transactions.exists())

    def test_spending_above_balance_but_within_percent_is_rejected(self):
        """Списание сверх баланса отклоняют, даже если оно меньше процентного лимита."""
        self.profile.points_balance = 100
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-005")
        purchase.points_spent = 200
        purchase.save(update_fields=["points_spent"])

        with self.assertRaisesMessage(ValidationError, "доступно не более 100"):
            accrue_for_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(purchase.points_accrued, 0)
        self.assertEqual(self.profile.points_balance, 100)
        self.assertFalse(
            self.profile.transactions.filter(
                purchase=purchase,
                type=PointTransaction.Type.SPENDING,
            ).exists()
        )

    def test_spending_equal_to_balance_and_percent_limit_is_allowed(self):
        """Границы включительны: списать можно ровно баланс и ровно процент от суммы."""
        StoreSettings.objects.filter(pk=1).update(max_spend_percent=50)
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        purchase = self.make_purchase(receipt="SPEND-006")
        purchase.points_spent = 500
        purchase.save(update_fields=["points_spent"])

        points = accrue_for_purchase(purchase, self.manager)

        purchase.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(points, 15)
        self.assertEqual(purchase.points_accrued, 15)
        self.assertEqual(self.profile.total_spent, Decimal("1000.00"))
        spending = self.profile.transactions.get(
            purchase=purchase, type=PointTransaction.Type.SPENDING
        )
        self.assertEqual(spending.points, -500)
        self.assertEqual(spending.balance_after, 0)
        accrual = self.profile.transactions.get(
            purchase=purchase, type=PointTransaction.Type.ACCRUAL
        )
        self.assertEqual(accrual.points, 15)
        # После начисления на нетто-сумму итоговый баланс уже не нулевой.
        self.assertEqual(self.profile.points_balance, 15)

    def test_duplicate_receipt_is_rejected_by_database(self):
        self.make_purchase(receipt="DUPLICATE")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_purchase(receipt="DUPLICATE")

        self.assertEqual(Purchase.objects.filter(receipt_number="DUPLICATE").count(), 1)


class RedemptionServiceTests(LoyaltyTestCase):
    def set_balance(self, points):
        self.profile.points_balance = points
        self.profile.save(update_fields=["points_balance", "updated_at"])

    def make_request(self, points=1000):
        self.set_balance(points)
        return create_redemption(self.profile, self.reward, "Хочу получить", self.participant)

    def test_create_redemption_does_not_spend_points(self):
        request_obj = self.make_request()

        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.NEW)
        self.assertEqual(request_obj.points_spent, 100)
        self.assertEqual(self.profile.points_balance, 1000)
        self.assertEqual(self.reward.stock, 5)
        self.assertTrue(self.participant.notifications.filter(title="Заявка создана").exists())

    def test_approve_redemption_spends_points_and_reduces_stock(self):
        request_obj = self.make_request()

        approve_redemption(request_obj, self.manager, "Одобрено")

        request_obj.refresh_from_db()
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.APPROVED)
        self.assertEqual(request_obj.processed_by, self.manager)
        self.assertEqual(self.profile.points_balance, 900)
        self.assertEqual(self.reward.stock, 4)
        tx = self.profile.transactions.get(type=PointTransaction.Type.SPENDING)
        self.assertEqual(tx.points, -100)
        self.assertEqual(tx.redemption, request_obj)
        self.assertTrue(self.participant.notifications.filter(title="Заявка одобрена").exists())

    def test_reject_redemption_keeps_points_and_stock(self):
        request_obj = self.make_request()

        reject_redemption(request_obj, self.manager, "Недоступно")

        request_obj.refresh_from_db()
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.REJECTED)
        self.assertEqual(request_obj.manager_comment, "Недоступно")
        self.assertEqual(self.profile.points_balance, 1000)
        self.assertEqual(self.reward.stock, 5)
        self.assertFalse(self.profile.transactions.exists())
        self.assertTrue(self.participant.notifications.filter(title="Заявка отклонена").exists())

    def test_issue_redemption_changes_only_status(self):
        request_obj = self.make_request()
        approve_redemption(request_obj, self.manager)

        issue_redemption(request_obj, self.manager)

        request_obj.refresh_from_db()
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.ISSUED)
        self.assertEqual(self.profile.points_balance, 900)
        self.assertEqual(self.reward.stock, 4)
        self.assertTrue(self.participant.notifications.filter(title="Награда выдана").exists())

    def test_cancel_approved_redemption_returns_points_and_stock(self):
        request_obj = self.make_request()
        approve_redemption(request_obj, self.manager)

        cancel_redemption(request_obj, self.manager)

        request_obj.refresh_from_db()
        self.profile.refresh_from_db()
        self.reward.refresh_from_db()
        self.assertEqual(request_obj.status, RedemptionRequest.Status.CANCELLED)
        self.assertEqual(self.profile.points_balance, 1000)
        self.assertEqual(self.reward.stock, 5)
        tx = self.profile.transactions.get(type=PointTransaction.Type.ADJUSTMENT)
        self.assertEqual(tx.points, 100)
        self.assertTrue(self.participant.notifications.filter(title="Заявка отменена").exists())

    def test_create_redemption_rejects_insufficient_points(self):
        with self.assertRaisesMessage(ValidationError, "Недостаточно баллов"):
            self.make_request(points=50)

        self.assertFalse(RedemptionRequest.objects.exists())

    def test_create_redemption_rejects_empty_stock(self):
        self.reward.stock = 0
        self.reward.save(update_fields=["stock"])

        with self.assertRaisesMessage(ValidationError, "закончилась"):
            self.make_request(points=1000)

        self.assertFalse(RedemptionRequest.objects.exists())

    def test_create_redemption_rejects_inactive_reward(self):
        self.reward.is_active = False
        self.reward.save(update_fields=["is_active"])

        with self.assertRaisesMessage(ValidationError, "недоступна"):
            self.make_request(points=1000)

        self.assertFalse(RedemptionRequest.objects.exists())

    def test_approval_uses_price_fixed_when_request_was_created(self):
        request_obj = self.make_request(points=1000)
        self.reward.cost_points = 150
        self.reward.save(update_fields=["cost_points"])

        approve_redemption(request_obj, self.manager)

        self.profile.refresh_from_db()
        request_obj.refresh_from_db()
        self.assertEqual(request_obj.points_spent, 100)
        self.assertEqual(self.profile.points_balance, 900)


class CSVImportTests(LoyaltyTestCase):
    def upload(self, content):
        return SimpleUploadedFile(
            "purchases.csv",
            content.encode("utf-8-sig"),
            content_type="text/csv",
        )

    def test_import_creates_purchases_and_accrues_points(self):
        content = (
            "receipt_number,card_number,amount,purchased_at,comment\n"
            f"CSV-001,{self.profile.card_number},1000,2026-12-01T12:00:00,Импорт\n"
            f"CSV-002,{self.profile.card_number},500.50,,Второй чек\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 2)
        self.assertEqual(errors, [])
        self.assertEqual(Purchase.objects.filter(receipt_number__startswith="CSV-").count(), 2)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 45)
        self.assertEqual(self.profile.total_spent, Decimal("1500.50"))

    def test_import_with_points_spent_spends_and_accrues_on_net(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        content = (
            "receipt_number,card_number,amount,points_spent\n"
            f"CSV-SPENT,{self.profile.card_number},1000,200\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 1)
        self.assertEqual(errors, [])
        purchase = Purchase.objects.get(receipt_number="CSV-SPENT")
        self.assertEqual(purchase.points_spent, 200)
        self.assertEqual(purchase.points_accrued, 24)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 324)
        self.assertEqual(self.profile.total_spent, Decimal("1000.00"))
        spending = self.profile.transactions.get(type=PointTransaction.Type.SPENDING)
        self.assertEqual(spending.points, -200)
        self.assertEqual(spending.purchase, purchase)
        accrual = self.profile.transactions.get(type=PointTransaction.Type.ACCRUAL)
        self.assertEqual(accrual.points, 24)

    def test_import_without_points_spent_column_keeps_zero_spend(self):
        content = (
            "receipt_number,card_number,amount\n"
            f"CSV-PLAIN,{self.profile.card_number},1000\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 1)
        self.assertEqual(errors, [])
        purchase = Purchase.objects.get(receipt_number="CSV-PLAIN")
        self.assertEqual(purchase.points_spent, 0)
        self.assertEqual(purchase.points_accrued, 30)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 30)
        self.assertEqual(self.profile.total_spent, Decimal("1000.00"))
        self.assertFalse(
            self.profile.transactions.filter(type=PointTransaction.Type.SPENDING).exists()
        )

    def test_import_rejects_invalid_points_spent_and_continues(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        content = (
            "receipt_number,card_number,amount,points_spent\n"
            f"BAD-TEXT,{self.profile.card_number},100,abc\n"
            f"BAD-NEG,{self.profile.card_number},100,-5\n"
            f"OK-EMPTY,{self.profile.card_number},100,\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 1)
        self.assertEqual([line for line, _ in errors], [2, 3])
        for _, message in errors:
            self.assertIn("points_spent должен быть целым неотрицательным", message)
        self.assertFalse(Purchase.objects.filter(receipt_number="BAD-TEXT").exists())
        self.assertFalse(Purchase.objects.filter(receipt_number="BAD-NEG").exists())
        ok = Purchase.objects.get(receipt_number="OK-EMPTY")
        self.assertEqual(ok.points_spent, 0)

    def test_import_reports_limit_error_and_rolls_back_row(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        content = (
            "receipt_number,card_number,amount,points_spent\n"
            f"CSV-OVER,{self.profile.card_number},1000,600\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 0)
        self.assertEqual(len(errors), 1)
        self.assertIn("доступно не более", errors[0][1])
        self.assertFalse(Purchase.objects.filter(receipt_number="CSV-OVER").exists())
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 500)
        self.assertFalse(self.profile.transactions.exists())

    def test_import_reports_row_errors_and_continues(self):
        Purchase.objects.create(
            participant=self.profile,
            receipt_number="DUP",
            amount=Decimal("100.00"),
        )
        content = (
            "receipt_number,card_number,amount\n"
            f"OK-001,{self.profile.card_number},100\n"
            "DUP," + self.profile.card_number + ",200\n"
            "UNKNOWN,LP-UNKNOWN,300\n"
            "BAD-AMOUNT," + self.profile.card_number + ",not-a-number\n"
            "," + self.profile.card_number + ",100\n"
        )

        created, errors = import_purchases_csv(self.upload(content), self.manager)

        self.assertEqual(created, 1)
        self.assertEqual([line for line, _ in errors], [3, 4, 5, 6])
        self.assertTrue(any("не найдена" in message for _, message in errors))
        self.assertIn("чек DUP уже существует", [message for _, message in errors])
        self.assertEqual(Purchase.objects.filter(receipt_number="OK-001").count(), 1)
        self.assertEqual(Purchase.objects.filter(receipt_number="DUP").count(), 1)
        self.assertFalse(Purchase.objects.filter(receipt_number="UNKNOWN").exists())

    def test_import_rejects_missing_required_columns(self):
        with self.assertRaisesMessage(ValidationError, "receipt_number, card_number, amount"):
            import_purchases_csv(self.upload("card_number,amount\nLP-001,100\n"), self.manager)

        self.assertFalse(Purchase.objects.exists())
