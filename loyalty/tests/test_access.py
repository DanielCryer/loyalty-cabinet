"""Тесты аутентификации и разграничения ролей."""

from django.urls import reverse

from loyalty.models import Level

from .base import LoyaltyTestCase


class AccessTests(LoyaltyTestCase):
    def test_anonymous_is_redirected_to_login(self):
        for url_name in (
            "loyalty:cabinet_dashboard",
            "loyalty:manage_dashboard",
            "loyalty:manage_settings",
        ):
            with self.subTest(url_name=url_name):
                path = reverse(url_name)
                response = self.client.get(path)

                self.assertRedirects(
                    response,
                    f"{reverse('loyalty:login')}?next={path}",
                    fetch_redirect_response=False,
                )

    def test_participant_cannot_open_management(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:manage_dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_open_admin_settings(self):
        self.client.force_login(self.manager)
        level = Level.objects.first()

        self.assertEqual(self.client.get(reverse("loyalty:manage_settings")).status_code, 403)
        self.assertEqual(self.client.get(reverse("loyalty:manage_level_create")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("loyalty:manage_level_edit", args=[level.pk])).status_code,
            403,
        )

    def test_admin_can_open_management_and_settings(self):
        self.client.force_login(self.admin)
        level = Level.objects.first()

        self.assertEqual(self.client.get(reverse("loyalty:manage_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("loyalty:manage_settings")).status_code, 200)
        self.assertEqual(self.client.get(reverse("loyalty:manage_level_create")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("loyalty:manage_level_edit", args=[level.pk])).status_code,
            200,
        )


class LoginRedirectTests(LoyaltyTestCase):
    def test_external_next_is_ignored(self):
        response = self.client.post(
            f"{reverse('loyalty:login')}?next=https://example.org/phishing",
            {"username": "participant", "password": "Participant12345"},
        )

        self.assertRedirects(
            response,
            reverse("loyalty:after_login"),
            fetch_redirect_response=False,
        )

    def test_local_next_is_honoured(self):
        target = reverse("loyalty:cabinet_history")
        response = self.client.post(
            f"{reverse('loyalty:login')}?next={target}",
            {"username": "participant", "password": "Participant12345"},
        )

        self.assertRedirects(response, target)
