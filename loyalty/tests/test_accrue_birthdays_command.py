"""Тесты консольной команды accrue_birthdays: бонус ко дню рождения."""

from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from loyalty.models import PointTransaction

from .base import LoyaltyTestCase


class AccrueBirthdaysCommandTests(LoyaltyTestCase):
    def test_dry_run_and_repeated_accrual_are_idempotent(self):
        today = timezone.localdate()
        self.profile.birth_date = today.replace(year=1990)
        self.profile.save(update_fields=["birth_date", "updated_at"])

        output = StringIO()
        call_command("accrue_birthdays", dry_run=True, stdout=output)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 0)
        self.assertFalse(self.profile.transactions.exists())
        self.assertIn("Бонус будет начислен участникам: 1", output.getvalue())

        call_command("accrue_birthdays", stdout=StringIO())

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 500)
        tx = self.profile.transactions.get(type=PointTransaction.Type.BONUS)
        self.assertIn(str(today.year), tx.reason)

        output = StringIO()
        call_command("accrue_birthdays", stdout=output)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 500)
        self.assertEqual(self.profile.transactions.count(), 1)
        self.assertIn("Участников обработано: 0", output.getvalue())
