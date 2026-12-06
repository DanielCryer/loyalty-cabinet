"""Проверка демонстрационных данных и повторного запуска seed_demo."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from loyalty.models import RedemptionRequest


class SeedDemoTests(TestCase):
    def test_reset_creates_redemption_statuses_and_is_repeatable(self):
        output = StringIO()
        call_command("seed_demo", reset=True, stdout=output)

        requests = list(RedemptionRequest.objects.select_related("participant__user", "reward"))
        self.assertEqual(len(requests), 7)
        self.assertEqual(
            {request_obj.status for request_obj in requests},
            {
                RedemptionRequest.Status.NEW,
                RedemptionRequest.Status.APPROVED,
                RedemptionRequest.Status.ISSUED,
                RedemptionRequest.Status.REJECTED,
            },
        )
        participant_requests = [
            request_obj
            for request_obj in requests
            if request_obj.participant.user.username == "participant"
        ]
        self.assertGreaterEqual(len(participant_requests), 2)
        self.assertIn(
            RedemptionRequest.Status.NEW,
            {request_obj.status for request_obj in participant_requests},
        )
        request_ids = sorted(request_obj.pk for request_obj in requests)

        call_command("seed_demo", stdout=StringIO())

        self.assertEqual(RedemptionRequest.objects.count(), 7)
        self.assertEqual(
            sorted(RedemptionRequest.objects.values_list("pk", flat=True)),
            request_ids,
        )
