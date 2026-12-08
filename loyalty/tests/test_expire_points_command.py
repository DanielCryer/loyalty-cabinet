"""Тесты консольной команды expire_points: сгорание баллов."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from loyalty.models import PointTransaction

from .base import LoyaltyTestCase


class ExpirePointsCommandTests(LoyaltyTestCase):
    def test_dry_run_and_repeated_expiry_are_idempotent(self):
        old_tx = PointTransaction.objects.create(
            participant=self.profile,
            type=PointTransaction.Type.BONUS,
            points=60,
            balance_after=100,
            reason="Старый бонус",
        )
        PointTransaction.objects.filter(pk=old_tx.pk).update(
            created_at=timezone.now() - timedelta(days=400)
        )
        PointTransaction.objects.create(
            participant=self.profile,
            type=PointTransaction.Type.ACCRUAL,
            points=40,
            balance_after=100,
            reason="Свежее начисление",
        )
        self.profile.points_balance = 100
        self.profile.save(update_fields=["points_balance", "updated_at"])

        output = StringIO()
        call_command("expire_points", dry_run=True, stdout=output)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 100)
        self.assertFalse(
            self.profile.transactions.filter(type=PointTransaction.Type.EXPIRY).exists()
        )
        self.assertIn("Будет обработано профилей: 1", output.getvalue())

        call_command("expire_points", stdout=StringIO())

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 40)
        expiry = self.profile.transactions.get(type=PointTransaction.Type.EXPIRY)
        self.assertEqual(expiry.points, -60)

        output = StringIO()
        call_command("expire_points", stdout=output)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 40)
        self.assertEqual(
            self.profile.transactions.filter(type=PointTransaction.Type.EXPIRY).count(),
            1,
        )
        self.assertIn("Обработано профилей: 0", output.getvalue())
