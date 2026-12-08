"""Тесты HTML-представлений и пользовательских сценариев."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from loyalty.models import (
    Feedback,
    News,
    ParticipantProfile,
    PointTransaction,
    Purchase,
    RedemptionRequest,
    StoreSettings,
    User,
)
from loyalty.services import (
    accrue_for_purchase,
    add_bonus,
    approve_redemption,
    create_redemption,
)

from .base import LoyaltyTestCase


def create_spent_purchase(profile, manager, receipt):
    profile.points_balance = 500
    profile.save(update_fields=["points_balance", "updated_at"])
    purchase = Purchase.objects.create(
        participant=profile,
        receipt_number=receipt,
        amount=Decimal("1000.00"),
        points_spent=200,
        purchased_at=timezone.now() - timedelta(days=1),
        created_by=manager,
    )
    accrue_for_purchase(purchase, manager)
    return purchase


class PublicViewTests(LoyaltyTestCase):
    def test_public_pages_return_nonempty_pages(self):
        news = News.objects.create(
            title="Новость программы",
            slug="test-news",
            excerpt="Краткое описание",
            body="Полный текст новости.",
            is_published=True,
        )
        url_names = [
            "loyalty:home",
            "loyalty:about",
            "loyalty:how_it_works",
            "loyalty:levels",
            "loyalty:rewards",
            "loyalty:news_list",
            "loyalty:faq",
            "loyalty:contacts",
            "loyalty:feedback",
            "loyalty:privacy",
            "loyalty:help",
            "loyalty:login",
            "loyalty:register",
        ]
        for url_name in url_names:
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertGreater(len(response.content), 1000)
                self.assertContains(response, "Андреенков Даниил Борисович")

        response = self.client.get(news.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, news.title)

    def test_missing_page_renders_404(self):
        response = self.client.get("/missing-page/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Андреенков Даниил Борисович", status_code=404)

    def post_feedback(self):
        return self.client.post(
            reverse("loyalty:feedback"),
            {
                "name": "Даниил",
                "email": "d@example.com",
                "phone": "",
                "topic": "Вопрос с сайта",
                "message": "Текст",
            },
        )

    def test_public_feedback_under_login_is_linked_to_user(self):
        self.client.force_login(self.participant)

        response = self.post_feedback()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Feedback.objects.get(topic="Вопрос с сайта").user, self.participant)

    def test_anonymous_public_feedback_has_no_user(self):
        response = self.post_feedback()

        self.assertEqual(response.status_code, 302)
        self.assertIsNone(Feedback.objects.get(topic="Вопрос с сайта").user)


class RegistrationViewTests(LoyaltyTestCase):
    def test_registration_creates_profile_welcome_bonus_and_login(self):
        response = self.client.post(
            reverse("loyalty:register"),
            {
                "username": "new_participant",
                "email": "New@Example.com",
                "first_name": "Новый",
                "last_name": "Участник",
                "phone": "+7 900 000-00-00",
                "password1": "StrongPass!2026",
                "password2": "StrongPass!2026",
                "consent_pd": "on",
            },
        )

        self.assertRedirects(response, reverse("loyalty:cabinet_dashboard"))
        user = User.objects.get(username="new_participant")
        profile = ParticipantProfile.objects.get(user=user)
        self.assertEqual(user.role, User.Role.PARTICIPANT)
        self.assertEqual(user.email, "new@example.com")
        self.assertTrue(profile.card_number.startswith("LP-"))
        self.assertTrue(profile.consent_pd)
        self.assertEqual(profile.level, self.bronze)
        self.assertEqual(profile.points_balance, 200)
        self.assertEqual(
            profile.transactions.get().type,
            PointTransaction.Type.BONUS,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)


class ParticipantViewTests(LoyaltyTestCase):
    def test_cabinet_pages_show_breadcrumbs(self):
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_history"))

        self.assertContains(response, "Хлебные крошки")
        self.assertContains(response, "История баллов")

    def test_participant_sees_dashboard_history_and_rewards(self):
        add_bonus(self.profile, 250, "Тестовое начисление", self.manager)
        self.client.force_login(self.participant)

        dashboard = self.client.get(reverse("loyalty:cabinet_dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "250")
        self.assertContains(dashboard, self.reward.name)

        history = self.client.get(reverse("loyalty:cabinet_history"))
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Тестовое начисление")

        filtered_history = self.client.get(
            reverse("loyalty:cabinet_history"),
            {"type": PointTransaction.Type.BONUS},
        )
        self.assertEqual(filtered_history.status_code, 200)
        self.assertEqual(
            list(filtered_history.context["page_obj"]),
            list(self.profile.transactions.all()),
        )

        rewards = self.client.get(reverse("loyalty:cabinet_rewards"))
        self.assertEqual(rewards.status_code, 200)
        self.assertContains(rewards, self.reward.name)

    def test_history_shows_spending_with_negative_points_and_reason(self):
        create_spent_purchase(self.profile, self.manager, "VIEW-HIST")
        self.client.force_login(self.participant)

        response = self.client.get(reverse("loyalty:cabinet_history"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Оплата баллами по чеку VIEW-HIST")
        self.assertContains(response, "-200")
        self.assertTrue(
            any(
                tx.type == PointTransaction.Type.SPENDING
                for tx in response.context["page_obj"]
            )
        )


class ManagementViewTests(LoyaltyTestCase):
    def test_manager_creates_purchase_and_sees_accrued_points(self):
        self.client.force_login(self.manager)
        purchased_at = timezone.localtime().strftime("%Y-%m-%dT%H:%M")

        response = self.client.post(
            reverse("loyalty:manage_purchase_create"),
            {
                "participant": self.profile.pk,
                "receipt_number": "VIEW-001",
                "purchased_at": purchased_at,
                "amount": "1000.00",
                "comment": "Через форму",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_purchases"))
        purchase = Purchase.objects.get(receipt_number="VIEW-001")
        self.profile.refresh_from_db()
        self.assertEqual(purchase.points_accrued, 30)
        self.assertEqual(self.profile.points_balance, 30)
        self.assertContains(response, "начислено 30 баллов")

    def test_manager_creates_purchase_with_points_spent(self):
        self.profile.points_balance = 500
        self.profile.save(update_fields=["points_balance", "updated_at"])
        self.client.force_login(self.manager)
        purchased_at = timezone.localtime().strftime("%Y-%m-%dT%H:%M")

        response = self.client.post(
            reverse("loyalty:manage_purchase_create"),
            {
                "participant": self.profile.pk,
                "receipt_number": "VIEW-002",
                "purchased_at": purchased_at,
                "amount": "1000.00",
                "points_spent": "200",
                "comment": "Оплата баллами",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_purchases"))
        purchase = Purchase.objects.get(receipt_number="VIEW-002")
        self.profile.refresh_from_db()
        self.assertEqual(purchase.points_spent, 200)
        self.assertEqual(purchase.points_accrued, 24)
        self.assertEqual(self.profile.points_balance, 324)
        self.assertEqual(
            self.profile.transactions.filter(type=PointTransaction.Type.SPENDING).count(),
            1,
        )

    def test_manager_processes_redemption_requests(self):
        self.profile.points_balance = 1000
        self.profile.save(update_fields=["points_balance", "updated_at"])
        approved = create_redemption(self.profile, self.reward)
        rejected = create_redemption(self.profile, self.reward)
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse(
                "loyalty:manage_request_action",
                kwargs={"pk": approved.pk, "action": "approve"},
            ),
            {"comment": "Одобрено"},
        )
        self.assertRedirects(response, reverse("loyalty:manage_requests"))
        approved.refresh_from_db()
        self.assertEqual(approved.status, RedemptionRequest.Status.APPROVED)

        response = self.client.post(
            reverse(
                "loyalty:manage_request_action",
                kwargs={"pk": rejected.pk, "action": "reject"},
            ),
            {"comment": "Отклонено"},
        )
        self.assertRedirects(response, reverse("loyalty:manage_requests"))
        rejected.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(rejected.status, RedemptionRequest.Status.REJECTED)
        self.assertEqual(self.profile.points_balance, 900)

    def test_admin_changes_store_settings(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("loyalty:manage_settings"),
            {
                "store_name": "Новый магазин",
                "slogan": "Новый слоган",
                "primary_color": "#123456",
                "phone": "+7 000 000-00-00",
                "email": "new@example.com",
                "address": "Новый адрес",
                "work_hours": "Круглосуточно",
                "welcome_bonus": 250,
                "birthday_bonus": 300,
                "max_spend_percent": 40,
                "points_ttl_days": 180,
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_settings"))
        settings_obj = StoreSettings.objects.get(pk=1)
        self.assertEqual(settings_obj.store_name, "Новый магазин")
        self.assertEqual(settings_obj.primary_color, "#123456")
        self.assertEqual(settings_obj.welcome_bonus, 250)
        self.assertEqual(settings_obj.max_spend_percent, 40)
        self.assertContains(response, "Новый магазин")
        self.client.logout()
        public_home = self.client.get(reverse("loyalty:home"))
        self.assertContains(public_home, "Новый магазин")
        self.assertContains(public_home, "#123456")

    def test_purchase_create_rolls_back_when_accrual_fails(self):
        self.client.force_login(self.manager)
        purchased_at = timezone.localtime().strftime("%Y-%m-%dT%H:%M")

        with patch(
            "loyalty.views.management.accrue_for_purchase",
            side_effect=ValidationError("Сбой начисления"),
        ):
            response = self.client.post(
                reverse("loyalty:manage_purchase_create"),
                {
                    "participant": self.profile.pk,
                    "receipt_number": "VIEW-ROLLBACK",
                    "purchased_at": purchased_at,
                    "amount": "1000.00",
                    "comment": "Через форму",
                },
            )

        self.assertFalse(Purchase.objects.filter(receipt_number="VIEW-ROLLBACK").exists())
        self.assertContains(response, "Сбой начисления")

    def test_purchase_create_passes_max_spend_percent_to_template(self):
        self.client.force_login(self.manager)
        self.profile.points_balance = 250
        self.profile.save(update_fields=["points_balance", "updated_at"])

        response = self.client.get(reverse("loyalty:manage_purchase_create"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["max_spend_percent"], 50)
        self.assertContains(response, 'data-max-spend-percent="50"')
        self.assertContains(response, 'data-balance="250"')
        self.assertContains(response, "Выставить максимум")

    def test_manager_cancels_purchase_with_negative_balance_gets_warning(self):
        purchase = Purchase.objects.create(
            participant=self.profile,
            receipt_number="VIEW-CANCEL",
            amount=Decimal("1000.00"),
            purchased_at=timezone.now() - timedelta(days=1),
            created_by=self.manager,
        )
        accrue_for_purchase(purchase, self.manager)
        self.reward.cost_points = 20
        self.reward.save(update_fields=["cost_points"])
        request_obj = create_redemption(self.profile, self.reward)
        approve_redemption(request_obj, self.manager)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.points_balance, 10)
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse("loyalty:manage_purchase_cancel", kwargs={"pk": purchase.pk}),
            follow=True,
        )

        self.assertRedirects(response, reverse("loyalty:manage_purchases"))
        self.assertContains(response, "отрицательн")
        self.assertContains(response, "alert-warning")
        self.assertContains(response, "-20")
        purchase.refresh_from_db()
        self.assertEqual(purchase.status, Purchase.Status.CANCELLED)

    def test_manager_sees_points_spent_in_purchases_list(self):
        create_spent_purchase(self.profile, self.manager, "VIEW-SPENT")
        self.client.force_login(self.manager)

        response = self.client.get(reverse("loyalty:manage_purchases"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Списано")
        self.assertContains(response, "VIEW-SPENT")
        self.assertContains(response, '<td class="text-end">200</td>')

    def test_participant_detail_shows_points_spent(self):
        create_spent_purchase(self.profile, self.manager, "VIEW-DETAIL")
        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("loyalty:manage_participant", kwargs={"pk": self.profile.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Списано")
        self.assertContains(response, "VIEW-DETAIL")
        self.assertContains(response, '<td class="text-end">200</td>')

    def test_dashboard_shows_points_spent_in_recent_purchases(self):
        create_spent_purchase(self.profile, self.manager, "VIEW-DASH")
        self.client.force_login(self.manager)

        response = self.client.get(reverse("loyalty:manage_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Списано")
        self.assertContains(response, '<td class="text-end">200</td>')


class PromotionRemovalTests(LoyaltyTestCase):
    def test_promotions_url_returns_404(self):
        response = self.client.get("/promotions/")

        self.assertEqual(response.status_code, 404)

    def test_promotion_url_names_are_not_resolved(self):
        with self.assertRaises(NoReverseMatch):
            reverse("loyalty:promotions")
        with self.assertRaises(NoReverseMatch):
            reverse("loyalty:manage_promotion_create")

    def test_home_menu_has_ten_items_without_promotions(self):
        response = self.client.get(reverse("loyalty:home"))

        self.assertEqual(response.status_code, 200)
        menu = response.context["menu_items"]
        self.assertEqual(len(menu), 10)
        self.assertNotIn("Акции", [label for _, label in menu])
        self.assertNotContains(response, "Акции")
        self.assertNotContains(response, "Все акции")

    def test_content_page_opens_without_promotions(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse("loyalty:manage_content"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Новости")
        self.assertContains(response, "FAQ")
        self.assertNotContains(response, "Акции")
        self.assertNotContains(response, "promotion")
