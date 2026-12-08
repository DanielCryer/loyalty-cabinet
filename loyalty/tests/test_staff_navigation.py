"""Навигация сотрудников после входа: только панель управления."""

from django.urls import reverse

from .base import LoyaltyTestCase


class StaffNavigationTests(LoyaltyTestCase):
    def test_staff_public_pages_redirect_to_management(self):
        paths = ("/", reverse("loyalty:rewards"), reverse("loyalty:cabinet_dashboard"))
        for user in (self.manager, self.admin):
            for path in paths:
                with self.subTest(user=user.username, path=path):
                    self.client.force_login(user)

                    response = self.client.get(path)

                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(response["Location"], reverse("loyalty:manage_dashboard"))

    def test_staff_logout_is_allowed(self):
        for user in (self.manager, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                logout = self.client.get(reverse("loyalty:logout"))

                self.assertEqual(logout.status_code, 302)
                self.assertEqual(logout["Location"], reverse("loyalty:home"))

    def test_admin_area_is_admin_only(self):
        self.client.force_login(self.manager)

        manager_admin = self.client.get("/admin/")

        self.assertEqual(manager_admin.status_code, 302)
        self.assertEqual(manager_admin["Location"], reverse("loyalty:manage_dashboard"))

        self.client.force_login(self.admin)

        admin_admin = self.client.get("/admin/")

        self.assertEqual(admin_admin.status_code, 302)
        self.assertNotEqual(admin_admin["Location"], reverse("loyalty:manage_dashboard"))
        self.assertIn("/admin/", admin_admin["Location"])

    def test_admin_login_ignores_next(self):
        response = self.client.post(
            f"{reverse('loyalty:login')}?next={reverse('loyalty:rewards')}",
            {"username": "admin", "password": "Admin12345"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("loyalty:manage_dashboard"))

    def test_staff_after_login_redirects_to_management(self):
        for user in (self.manager, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.client.get(reverse("loyalty:after_login"))

                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("loyalty:manage_dashboard"))

    def test_manager_login_ignores_next(self):
        response = self.client.post(
            f"{reverse('loyalty:login')}?next={reverse('loyalty:rewards')}",
            {"username": "manager", "password": "Manager12345"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("loyalty:manage_dashboard"))

    def test_participant_login_keeps_next(self):
        target = reverse("loyalty:cabinet_history")

        response = self.client.post(
            f"{reverse('loyalty:login')}?next={target}",
            {"username": "participant", "password": "Participant12345"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], target)

    def test_management_page_has_no_public_menu_links(self):
        links = [
            f'href="{path}"'
            for path in (
                reverse("loyalty:about"),
                reverse("loyalty:news_list"),
                reverse("loyalty:faq"),
            )
        ]
        for user in (self.manager, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.client.get(reverse("loyalty:manage_dashboard"))

                self.assertEqual(response.status_code, 200)
                for link in links:
                    self.assertNotContains(response, link)

    def test_public_menu_is_visible_for_anonymous_and_participant(self):
        links = [
            f'href="{path}"'
            for path in (
                reverse("loyalty:about"),
                reverse("loyalty:news_list"),
                reverse("loyalty:faq"),
            )
        ]

        anonymous = self.client.get(reverse("loyalty:home"))

        self.assertEqual(anonymous.status_code, 200)
        for link in links:
            self.assertContains(anonymous, link)

        self.client.force_login(self.participant)

        participant = self.client.get(reverse("loyalty:home"))

        self.assertEqual(participant.status_code, 200)
        for link in links:
            self.assertContains(participant, link)

    def test_direct_public_page_for_manager_is_not_200(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse("loyalty:about"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("loyalty:manage_dashboard"))
