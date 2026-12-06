"""Демонстрационные данные для локального запуска и отчёта."""

from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from loyalty.models import (
    FAQ,
    Category,
    Feedback,
    Level,
    News,
    ParticipantProfile,
    PointTransaction,
    Product,
    Promotion,
    Purchase,
    RedemptionRequest,
    Reward,
    RewardCategory,
    StoreSettings,
    User,
)
from loyalty.services import (
    accrue_birthday_bonus,
    accrue_for_purchase,
    approve_redemption,
    create_redemption,
    issue_redemption,
    reject_redemption,
)

PARTICIPANTS = [
    ("participant", "Даниил", "Андреенков", "participant@example.com", "+7 900 100-10-01"),
    ("ivanova", "Мария", "Иванова", "ivanova@example.com", "+7 900 100-10-02"),
    ("petrov", "Алексей", "Петров", "petrov@example.com", "+7 900 100-10-03"),
    ("sidorova", "Анна", "Сидорова", "sidorova@example.com", "+7 900 100-10-04"),
    ("kozlov", "Дмитрий", "Козлов", "kozlov@example.com", "+7 900 100-10-05"),
    ("smirnova", "Екатерина", "Смирнова", "smirnova@example.com", "+7 900 100-10-06"),
    ("volkov", "Никита", "Волков", "volkov@example.com", "+7 900 100-10-07"),
    ("morozova", "Ольга", "Морозова", "morozova@example.com", "+7 900 100-10-08"),
]


class Command(BaseCommand):
    help = "Заполняет базу демонстрационными данными программы лояльности."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Удалить демо-данные перед заполнением.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            self.stdout.write("Удаляем прежние данные…")
            RedemptionRequest.objects.all().delete()
            PointTransaction.objects.all().delete()
            Purchase.objects.all().delete()
            ParticipantProfile.objects.all().delete()
            User.objects.exclude(is_superuser=True).delete()
            Reward.objects.all().delete()
            RewardCategory.objects.all().delete()
            Product.objects.all().delete()
            Category.objects.all().delete()
            News.objects.all().delete()
            FAQ.objects.all().delete()
            Promotion.objects.all().delete()
            Feedback.objects.all().delete()
            Level.objects.all().delete()

        self._settings()
        levels = self._levels()
        categories = self._categories()
        reward_categories = self._reward_categories()
        rewards = self._rewards(reward_categories)
        self._products(categories)
        admin, manager = self._staff()
        participants = self._participants(levels)
        self._purchases(participants)
        accrue_birthday_bonus()
        self._requests(participants, rewards, manager)
        self._content(admin)
        self._feedback()
        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
        self.stdout.write(
            "Учётные записи: admin / Admin12345, manager / Manager12345, "
            "participant / Participant12345"
        )

    def _settings(self):
        settings_obj = StoreSettings.load()
        settings_obj.store_name = "Фирменный магазин"
        settings_obj.slogan = "Покупайте выгоднее — копите баллы"
        settings_obj.primary_color = "#1f4e79"
        settings_obj.phone = "+7 (495) 120-45-67"
        settings_obj.email = "shop@example.com"
        settings_obj.address = "Москва, ул. Примерная, д. 10"
        settings_obj.work_hours = "Пн–Сб, 10:00–20:00"
        settings_obj.welcome_bonus = 200
        settings_obj.birthday_bonus = 500
        settings_obj.max_spend_percent = 50
        settings_obj.points_ttl_days = 365
        settings_obj.save()
        return settings_obj

    def _levels(self):
        data = [
            (
                "Бронза",
                0,
                3,
                0,
                "#b08d57",
                "Базовое начисление баллов и доступ к каталогу наград.",
            ),
            (
                "Серебро",
                5000,
                5,
                3,
                "#8c9aa8",
                "Повышенное начисление и скидка 3% на отдельные категории.",
            ),
            (
                "Золото",
                20000,
                7,
                5,
                "#c9a227",
                "Максимальное начисление, скидка 5% и приоритетный доступ к акциям.",
            ),
        ]
        levels = []
        for order, (name, threshold, percent, discount, color, benefits) in enumerate(data):
            level, _ = Level.objects.update_or_create(
                name=name,
                defaults={
                    "min_spent": Decimal(threshold),
                    "accrual_percent": Decimal(percent),
                    "discount_percent": Decimal(discount),
                    "color": color,
                    "benefits": benefits,
                    "order": order,
                },
            )
            levels.append(level)
        return levels

    def _categories(self):
        names = [
            ("Сувениры", "souvenirs"),
            ("Одежда и аксессуары", "clothes"),
            ("Канцелярия", "stationery"),
            ("Учебная литература", "books"),
            ("Подарочные сертификаты", "gift-cards"),
        ]
        result = []
        for order, (name, slug) in enumerate(names):
            obj, _ = Category.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "order": order},
            )
            result.append(obj)
        return result

    def _reward_categories(self):
        names = [
            ("Сертификаты", "certificates"),
            ("Мерч", "merch"),
            ("Привилегии", "privileges"),
            ("Книги", "books"),
        ]
        result = []
        for order, (name, slug) in enumerate(names):
            obj, _ = RewardCategory.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "order": order},
            )
            result.append(obj)
        return result

    def _rewards(self, categories):
        by_slug = {c.slug: c for c in categories}
        data = [
            (
                "Сертификат 500 ₽",
                "certificates",
                500,
                20,
                "Скидка 500 ₽ на следующую покупку.",
                "Действует 30 дней",
            ),
            (
                "Сертификат 1000 ₽",
                "certificates",
                1000,
                12,
                "Скидка 1000 ₽ на покупку от 3000 ₽.",
                "Действует 30 дней",
            ),
            (
                "Сертификат 2000 ₽",
                "certificates",
                2000,
                6,
                "Скидка 2000 ₽ на покупку от 6000 ₽.",
                "Действует 30 дней",
            ),
            (
                "Фирменная футболка",
                "merch",
                1500,
                15,
                "Хлопковая футболка с логотипом магазина.",
                "Размеры S–XXL",
            ),
            (
                "Керамическая кружка",
                "merch",
                800,
                25,
                "Кружка 350 мл с фирменным принтом.",
                "Самовывоз",
            ),
            (
                "Блокнот и ручка",
                "merch",
                400,
                40,
                "Набор для записей в фирменной упаковке.",
                "Самовывоз",
            ),
            (
                "Бесплатная доставка",
                "privileges",
                300,
                100,
                "Доставка заказа по городу бесплатно.",
                "Один заказ",
            ),
            (
                "Приоритетная примерка",
                "privileges",
                700,
                30,
                "Отдельная примерочная без очереди.",
                "По записи",
            ),
            (
                "Книга из подборки",
                "books",
                1200,
                10,
                "Любая книга из специальной подборки.",
                "Наличие уточняется",
            ),
            (
                "Скидка 10% на заказ",
                "privileges",
                600,
                50,
                "Скидка 10% на одну покупку.",
                "Не суммируется с акциями",
            ),
        ]
        result = []
        for name, cat, cost, stock, description, terms in data:
            obj, _ = Reward.objects.update_or_create(
                name=name,
                defaults={
                    "category": by_slug[cat],
                    "cost_points": cost,
                    "stock": stock,
                    "description": description,
                    "terms": terms,
                    "is_active": True,
                },
            )
            result.append(obj)
        return result

    def _products(self, categories):
        by_slug = {c.slug: c for c in categories}
        data = [
            ("Футболка с логотипом", "TS-001", "clothes", 1900, 30, "Хлопок 100%, размеры S–XXL."),
            ("Худи фирменное", "HD-002", "clothes", 3500, 15, "Плотное худи с вышивкой."),
            ("Кружка керамическая", "MC-003", "souvenirs", 650, 50, "350 мл, белая."),
            ("Блокнот А5", "NB-004", "stationery", 450, 80, "96 листов, твердая обложка."),
            ("Ручка шариковая", "PN-005", "stationery", 120, 200, "Синяя, 0,7 мм."),
            ("Шоппер", "BG-006", "souvenirs", 700, 40, "Тканевый шоппер с принтом."),
            (
                "Учебник по бизнес-информатике",
                "BK-007",
                "books",
                1800,
                25,
                "Учебное издание для вузов.",
            ),
            (
                "Сборник задач по анализу данных",
                "BK-008",
                "books",
                1500,
                20,
                "Практикум с примерами.",
            ),
            (
                "Подарочный сертификат 1000 ₽",
                "GC-009",
                "gift-cards",
                1000,
                100,
                "Электронный сертификат.",
            ),
            (
                "Подарочный сертификат 3000 ₽",
                "GC-010",
                "gift-cards",
                3000,
                50,
                "Электронный сертификат.",
            ),
        ]
        for name, sku, cat, price, stock, description in data:
            Product.objects.update_or_create(
                sku=sku,
                defaults={
                    "name": name,
                    "category": by_slug[cat],
                    "price": Decimal(price),
                    "stock": stock,
                    "description": description,
                    "is_active": True,
                },
            )

    def _staff(self):
        admin, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@example.com",
                "first_name": "Администратор",
                "last_name": "Системы",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        admin.role = User.Role.ADMIN
        admin.is_staff = True
        admin.is_superuser = True
        admin.set_password("Admin12345")
        admin.save()

        manager, _ = User.objects.get_or_create(
            username="manager",
            defaults={
                "email": "manager@example.com",
                "first_name": "Елена",
                "last_name": "Менеджерова",
                "role": User.Role.MANAGER,
                "is_staff": True,
            },
        )
        manager.role = User.Role.MANAGER
        manager.is_staff = True
        manager.set_password("Manager12345")
        manager.save()
        return admin, manager

    def _participants(self, levels):
        bronze = levels[0]
        result = []
        for idx, (username, first, last, email, phone) in enumerate(PARTICIPANTS):
            user, _ = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email,
                    "first_name": first,
                    "last_name": last,
                    "phone": phone,
                    "role": User.Role.PARTICIPANT,
                },
            )
            user.role = User.Role.PARTICIPANT
            user.email = email
            user.first_name = first
            user.last_name = last
            user.phone = phone
            user.set_password("Participant12345")
            user.save()
            profile, _ = ParticipantProfile.objects.get_or_create(
                user=user,
                defaults={"level": bronze, "consent_pd": True},
            )
            profile.level = profile.level or bronze
            profile.consent_pd = True
            if idx == 0:
                profile.birth_date = timezone.localdate().replace(year=1999)
            profile.save()
            result.append(profile)
        return result

    def _purchases(self, participants):
        if Purchase.objects.exists():
            return
        now = timezone.now()
        rows = [
            (0, 4200, 2), (0, 1850, 12), (0, 760, 25), (0, 3100, 40),
            (1, 6400, 3), (1, 2200, 18), (1, 950, 33), (1, 4800, 55),
            (2, 1200, 5), (2, 3400, 21), (2, 5100, 48), (2, 700, 70),
            (3, 25000, 7), (3, 4300, 27), (3, 1900, 60),
            (4, 800, 9), (4, 1500, 30), (4, 2700, 50),
            (5, 5600, 11), (5, 1300, 35), (5, 2100, 65),
            (6, 300, 14), (6, 900, 38),
            (7, 7200, 16), (7, 2600, 44), (7, 1100, 72),
        ]
        for number, (idx, amount, days_ago) in enumerate(rows, start=1001):
            profile = participants[idx]
            purchase = Purchase.objects.create(
                participant=profile,
                receipt_number=f"R-{number}",
                purchased_at=now - timedelta(days=days_ago),
                amount=Decimal(amount),
                comment="Демонстрационная покупка",
                created_by=User.objects.filter(role=User.Role.MANAGER).first(),
            )
            accrue_for_purchase(purchase, User.objects.filter(role=User.Role.MANAGER).first())

    def _requests(self, participants, rewards, manager):
        if RedemptionRequest.objects.exists():
            return
        by_name = {reward.name: reward for reward in rewards}
        cases = [
            (participants[0], by_name["Сертификат 500 ₽"], "new"),
            (participants[0], by_name["Блокнот и ручка"], "issue"),
            (participants[1], by_name["Сертификат 500 ₽"], "approve"),
            (participants[2], by_name["Бесплатная доставка"], "new"),
            (participants[3], by_name["Блокнот и ручка"], "approve"),
            (participants[5], by_name["Бесплатная доставка"], "reject"),
            (participants[7], by_name["Блокнот и ручка"], "approve"),
        ]
        for profile, reward, action in cases:
            profile.refresh_from_db()
            if profile.points_balance < reward.cost_points:
                self.stdout.write(
                    self.style.WARNING(
                        f"Пропущена заявка для {profile.user.username}: "
                        f"баланс {profile.points_balance}, "
                        f"нужно {reward.cost_points}."
                    )
                )
                continue
            request_obj = create_redemption(profile, reward, "Хочу получить награду", manager)
            if action == "approve":
                approve_redemption(request_obj, manager, "Одобрено")
            elif action == "reject":
                reject_redemption(request_obj, manager, "Награда временно недоступна")
            elif action == "issue":
                approve_redemption(request_obj, manager, "Одобрено")
                issue_redemption(request_obj, manager)

    def _content(self, admin):
        news = [
            (
                "Старт программы лояльности",
                "start-programmy",
                "Теперь за покупки можно получать баллы и обменивать их на награды.",
                "Мы запустили программу лояльности. Зарегистрируйтесь, получите карту "
                "и приветственные баллы. Баллы начисляются за каждую покупку, "
                "а их размер зависит от уровня.",
            ),
            (
                "Новые награды в каталоге",
                "novye-nagrady",
                "Добавили сертификаты, мерч и привилегии.",
                "В каталоге появились сертификаты на 500, 1000 и 2000 рублей, "
                "фирменный мерч и приоритетная примерка. Количество наград ограничено.",
            ),
            (
                "Как быстрее перейти на «Серебро»",
                "kak-perejti-na-serebro",
                "Суммируем покупки за 12 месяцев и пересчитываем уровень автоматически.",
                "Уровень определяется суммой подтверждённых покупок за последние 12 месяцев. "
                "Достаточно накопить 5000 рублей, чтобы получать 5% баллами.",
            ),
            (
                "Бонус ко дню рождения",
                "bonus-den-rozhdeniya",
                "Участникам начисляется 500 баллов в день рождения.",
                "Укажите дату рождения в профиле — в день рождения система начислит 500 баллов. "
                "Бонус начисляется один раз в год.",
            ),
        ]
        for title, slug, excerpt, body in news:
            News.objects.update_or_create(
                slug=slug,
                defaults={
                    "title": title,
                    "excerpt": excerpt,
                    "body": body,
                    "is_published": True,
                    "author": admin,
                },
            )

        faq_items = [
            (
                "Как стать участником?",
                "Зарегистрируйтесь на сайте, заполните профиль "
                "и получите номер карты. Участие бесплатное.",
            ),
            (
                "Как начисляются баллы?",
                "За каждую подтверждённую покупку начисляется процент от суммы: "
                "3% на «Бронзе», 5% на «Серебре», 7% на «Золоте».",
            ),
            (
                "Где посмотреть баланс?",
                "В личном кабинете на главной странице и в разделе «История баллов».",
            ),
            (
                "Сколько живут баллы?",
                "Баллы действуют 12 месяцев с момента начисления. "
                "Просроченные баллы списываются автоматически.",
            ),
            (
                "Как получить награду?",
                "Выберите награду в каталоге и отправьте заявку. "
                "После одобрения баллы спишутся, награду можно получить в магазине.",
            ),
            (
                "Можно ли оплатить баллами всю покупку?",
                "Нет, баллами можно оплатить до 50% стоимости покупки. "
                "Остаток оплачивается деньгами.",
            ),
        ]
        for order, (question, answer) in enumerate(faq_items):
            FAQ.objects.update_or_create(
                question=question,
                defaults={"answer": answer, "order": order, "is_published": True},
            )

        promotions = [
            (
                "Двойные баллы на книги",
                "Только до конца месяца",
                "При покупке учебной литературы начисляем двойные баллы. "
                "Уровень и остальные правила сохраняются.",
            ),
            (
                "Приведи друга",
                "Бонус за рекомендацию",
                "Друг регистрируется по вашей карте, "
                "вы получаете 300 баллов после его первой покупки.",
            ),
            (
                "Мерч по специальной цене",
                "Для уровней «Серебро» и «Золото»",
                "Фирменная одежда и аксессуары доступны за баллы по сниженной стоимости.",
            ),
        ]
        today = timezone.localdate()
        for idx, (title, subtitle, body) in enumerate(promotions):
            Promotion.objects.update_or_create(
                title=title,
                defaults={
                    "subtitle": subtitle,
                    "body": body,
                    "starts_at": today - timedelta(days=idx * 5),
                    "ends_at": today + timedelta(days=30 - idx * 5),
                    "is_active": True,
                },
            )

    def _feedback(self):
        items = [
            (
                "Мария",
                "maria@example.com",
                "Вопрос по баллам",
                "Подскажите, когда начислятся баллы за последнюю покупку?",
            ),
            (
                "Алексей",
                "alexey@example.com",
                "Проблема с заявкой",
                "Отправил заявку на сертификат, но статус не меняется.",
            ),
            (
                "Ольга",
                "olga@example.com",
                "Предложение",
                "Хотелось бы видеть в каталоге больше книг.",
            ),
        ]
        for name, email, topic, message in items:
            Feedback.objects.get_or_create(
                name=name,
                email=email,
                topic=topic,
                defaults={"message": message},
            )
