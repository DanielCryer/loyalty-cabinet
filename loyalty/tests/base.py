"""Общие фикстуры для тестов приложения."""

from django.test import TestCase

from loyalty.models import Level, ParticipantProfile, Reward, RewardCategory, StoreSettings, User


class LoyaltyTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.bronze = Level.objects.create(
            name="Бронза",
            min_spent=0,
            accrual_percent="3",
            discount_percent="0",
            order=0,
        )
        cls.silver = Level.objects.create(
            name="Серебро",
            min_spent=5000,
            accrual_percent="5",
            discount_percent="3",
            order=1,
        )
        cls.gold = Level.objects.create(
            name="Золото",
            min_spent=20000,
            accrual_percent="7",
            discount_percent="5",
            order=2,
        )
        cls.settings = StoreSettings.objects.create(
            pk=1,
            store_name="Тестовый магазин",
            welcome_bonus=200,
            birthday_bonus=500,
        )
        cls.manager = User.objects.create_user(
            username="manager",
            password="Manager12345",
            role=User.Role.MANAGER,
            first_name="Елена",
            last_name="Менеджерова",
        )
        cls.admin = User.objects.create_user(
            username="admin",
            password="Admin12345",
            role=User.Role.ADMIN,
            first_name="Администратор",
        )
        cls.participant = User.objects.create_user(
            username="participant",
            password="Participant12345",
            role=User.Role.PARTICIPANT,
            first_name="Даниил",
            last_name="Андреенков",
            email="participant@example.com",
        )
        cls.profile = ParticipantProfile.objects.create(
            user=cls.participant,
            level=cls.bronze,
            consent_pd=True,
        )
        cls.reward_category = RewardCategory.objects.create(
            name="Сертификаты",
            slug="certificates",
        )
        cls.reward = Reward.objects.create(
            category=cls.reward_category,
            name="Сертификат 500 ₽",
            description="Тестовая награда",
            cost_points=100,
            stock=5,
        )
