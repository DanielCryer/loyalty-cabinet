"""Модели предметной области программы лояльности."""

from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


class User(AbstractUser):
    """Пользователь с ролью. Роль определяет доступ к разделам сервиса."""

    class Role(models.TextChoices):
        PARTICIPANT = "participant", "Участник"
        MANAGER = "manager", "Менеджер"
        ADMIN = "admin", "Администратор"

    role = models.CharField("Роль", max_length=20, choices=Role.choices, default=Role.PARTICIPANT)
    phone = models.CharField("Телефон", max_length=32, blank=True)

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    @property
    def full_name(self):
        name = f"{self.last_name} {self.first_name}".strip()
        return name or self.username

    @property
    def is_participant(self):
        return self.role == self.Role.PARTICIPANT

    @property
    def is_manager(self):
        return self.role == self.Role.MANAGER

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN


class StoreSettings(models.Model):
    """Настройки магазина: одна запись, меняется администратором."""

    store_name = models.CharField("Название магазина", max_length=120, default="Лояльность")
    slogan = models.CharField("Слоган", max_length=200, blank=True, default="Покупайте выгоднее")
    logo = models.ImageField("Логотип", upload_to="brand/", blank=True)
    primary_color = models.CharField("Основной цвет", max_length=7, default="#1f4e79")
    phone = models.CharField("Телефон", max_length=32, blank=True)
    email = models.EmailField("Email", blank=True)
    address = models.CharField("Адрес", max_length=255, blank=True)
    work_hours = models.CharField(
        "Часы работы",
        max_length=120,
        blank=True,
        default="Пн–Сб, 10:00–20:00",
    )
    welcome_bonus = models.PositiveIntegerField("Приветственный бонус", default=200)
    birthday_bonus = models.PositiveIntegerField("Бонус ко дню рождения", default=500)
    max_spend_percent = models.PositiveSmallIntegerField("Максимум оплаты баллами, %", default=50)
    points_ttl_days = models.PositiveIntegerField("Срок жизни баллов, дней", default=365)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name = "Настройки магазина"
        verbose_name_plural = "Настройки магазина"

    def __str__(self):
        return self.store_name

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Level(models.Model):
    """Уровень участника и процент начисления баллов."""

    name = models.CharField("Название", max_length=40, unique=True)
    min_spent = models.DecimalField(
        "Порог по сумме покупок",
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    accrual_percent = models.DecimalField(
        "Процент начисления",
        max_digits=5,
        decimal_places=2,
        default=3,
    )
    discount_percent = models.DecimalField("Скидка, %", max_digits=5, decimal_places=2, default=0)
    color = models.CharField("Цвет", max_length=7, default="#adb5bd")
    benefits = models.TextField("Привилегии", blank=True)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["min_spent", "order"]
        verbose_name = "Уровень"
        verbose_name_plural = "Уровни"

    def __str__(self):
        return self.name


def default_level():
    return Level.objects.order_by("min_spent").values_list("pk", flat=True).first()


class ParticipantProfile(models.Model):
    """Профиль участника: карта, баланс, накопления и уровень."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Пользователь",
    )
    card_number = models.CharField("Номер карты", max_length=32, unique=True, blank=True)
    birth_date = models.DateField("Дата рождения", null=True, blank=True)
    avatar = models.ImageField("Аватар", upload_to="avatars/", blank=True)
    level = models.ForeignKey(
        Level,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="participants",
        verbose_name="Уровень",
    )
    points_balance = models.IntegerField("Баланс баллов", default=0)
    total_spent = models.DecimalField(
        "Накопленная сумма покупок",
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    consent_pd = models.BooleanField("Согласие на обработку персональных данных", default=False)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлён", auto_now=True)

    class Meta:
        verbose_name = "Профиль участника"
        verbose_name_plural = "Профили участников"

    def __str__(self):
        return f"{self.user.full_name} ({self.card_number})"

    def save(self, *args, **kwargs):
        if not self.card_number:
            last_id = (
                ParticipantProfile.objects.order_by("-id")
                .values_list("id", flat=True)
                .first()
                or 0
            )
            self.card_number = f"LP-{last_id + 1:06d}"
        super().save(*args, **kwargs)

    @property
    def next_level(self):
        return (
            Level.objects.filter(min_spent__gt=self.total_spent)
            .order_by("min_spent")
            .first()
        )

    @property
    def level_progress(self):
        """Процент выполнения до следующего уровня."""
        nxt = self.next_level
        if not nxt:
            return 100
        current_min = self.level.min_spent if self.level else Decimal("0")
        span = nxt.min_spent - current_min
        if span <= 0:
            return 100
        done = self.total_spent - current_min
        return max(0, min(100, int(done / span * 100)))


class Category(models.Model):
    """Категория товаров магазина."""

    name = models.CharField("Название", max_length=80, unique=True)
    slug = models.SlugField("Слаг", max_length=80, unique=True)
    description = models.TextField("Описание", blank=True)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Категория товара"
        verbose_name_plural = "Категории товаров"

    def __str__(self):
        return self.name


class Product(models.Model):
    """Товар магазина. Нужен для витрины и демонстрации предметной области."""

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name="Категория",
    )
    name = models.CharField("Название", max_length=160)
    sku = models.CharField("Артикул", max_length=40, unique=True)
    price = models.DecimalField(
        "Цена",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    stock = models.PositiveIntegerField("Остаток", default=0)
    description = models.TextField("Описание", blank=True)
    image = models.ImageField("Изображение", upload_to="products/", blank=True)
    is_active = models.BooleanField("Активен", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Товар"
        verbose_name_plural = "Товары"

    def __str__(self):
        return f"{self.name} ({self.sku})"


class Purchase(models.Model):
    """Покупка, внесённая менеджером. Замена интеграции с кассой."""

    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Подтверждена"
        CANCELLED = "cancelled", "Отменена"

    participant = models.ForeignKey(
        ParticipantProfile,
        on_delete=models.PROTECT,
        related_name="purchases",
        verbose_name="Участник",
    )
    receipt_number = models.CharField("Номер чека", max_length=40, unique=True)
    purchased_at = models.DateTimeField("Дата покупки", default=timezone.now)
    amount = models.DecimalField(
        "Сумма",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    points_accrued = models.IntegerField("Начислено баллов", default=0)
    points_spent = models.PositiveIntegerField("Списано баллов", default=0)
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    comment = models.CharField("Комментарий", max_length=255, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_purchases",
        verbose_name="Создал",
    )
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        ordering = ["-purchased_at", "-id"]
        verbose_name = "Покупка"
        verbose_name_plural = "Покупки"
        indexes = [models.Index(fields=["participant", "-purchased_at"])]

    def __str__(self):
        return f"Чек {self.receipt_number} на {self.amount} ₽"


class PointTransaction(models.Model):
    """Движение баллов. Баланс после операции хранится для сверки."""

    class Type(models.TextChoices):
        ACCRUAL = "accrual", "Начисление"
        SPENDING = "spending", "Списание"
        REVERSAL = "reversal", "Сторно"
        BONUS = "bonus", "Бонус"
        EXPIRY = "expiry", "Сгорание"
        ADJUSTMENT = "adjustment", "Корректировка"

    participant = models.ForeignKey(
        ParticipantProfile,
        on_delete=models.PROTECT,
        related_name="transactions",
        verbose_name="Участник",
    )
    type = models.CharField("Тип", max_length=20, choices=Type.choices)
    points = models.IntegerField("Баллы")
    balance_after = models.IntegerField("Баланс после")
    reason = models.CharField("Основание", max_length=255)
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="Покупка",
    )
    redemption = models.ForeignKey(
        "RedemptionRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="Заявка",
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="point_transactions",
        verbose_name="Создал",
    )
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Операция с баллами"
        verbose_name_plural = "Операции с баллами"
        indexes = [models.Index(fields=["participant", "-created_at"])]

    def __str__(self):
        sign = "+" if self.points >= 0 else ""
        return (
            f"{self.participant.user.full_name}: {sign}{self.points} "
            f"({self.get_type_display()})"
        )


class RewardCategory(models.Model):
    name = models.CharField("Название", max_length=80, unique=True)
    slug = models.SlugField("Слаг", max_length=80, unique=True)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Категория награды"
        verbose_name_plural = "Категории наград"

    def __str__(self):
        return self.name


class Reward(models.Model):
    """Награда, которую участник получает за баллы."""

    category = models.ForeignKey(
        RewardCategory,
        on_delete=models.PROTECT,
        related_name="rewards",
        verbose_name="Категория",
    )
    name = models.CharField("Название", max_length=160)
    description = models.TextField("Описание", blank=True)
    cost_points = models.PositiveIntegerField("Стоимость в баллах", default=100)
    stock = models.PositiveIntegerField("Остаток", default=0)
    image = models.ImageField("Изображение", upload_to="rewards/", blank=True)
    terms = models.CharField("Условия", max_length=255, blank=True)
    is_active = models.BooleanField("Доступна", default=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        ordering = ["cost_points", "name"]
        verbose_name = "Награда"
        verbose_name_plural = "Награды"

    def __str__(self):
        return f"{self.name} — {self.cost_points} баллов"


class RedemptionRequest(models.Model):
    """Заявка участника на награду."""

    class Status(models.TextChoices):
        NEW = "new", "Новая"
        APPROVED = "approved", "Одобрена"
        REJECTED = "rejected", "Отклонена"
        ISSUED = "issued", "Выдана"
        CANCELLED = "cancelled", "Отменена"

    participant = models.ForeignKey(
        ParticipantProfile,
        on_delete=models.PROTECT,
        related_name="requests",
        verbose_name="Участник",
    )
    reward = models.ForeignKey(
        Reward,
        on_delete=models.PROTECT,
        related_name="requests",
        verbose_name="Награда",
    )
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    points_spent = models.PositiveIntegerField("Списано баллов", default=0)
    comment = models.CharField("Комментарий участника", max_length=255, blank=True)
    manager_comment = models.CharField("Комментарий менеджера", max_length=255, blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    processed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_requests",
        verbose_name="Обработал",
    )
    processed_at = models.DateTimeField("Обработана", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Заявка на награду"
        verbose_name_plural = "Заявки на награды"
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self):
        return f"Заявка №{self.pk}: {self.reward.name}"


class News(models.Model):
    title = models.CharField("Заголовок", max_length=200)
    slug = models.SlugField("Слаг", max_length=200, unique=True)
    excerpt = models.CharField("Краткое описание", max_length=300, blank=True)
    body = models.TextField("Текст")
    image = models.ImageField("Изображение", upload_to="news/", blank=True)
    published_at = models.DateTimeField("Опубликовано", default=timezone.now)
    is_published = models.BooleanField("Опубликовано", default=True)
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Автор",
    )

    class Meta:
        ordering = ["-published_at"]
        verbose_name = "Новость"
        verbose_name_plural = "Новости"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("loyalty:news_detail", args=[self.slug])


class FAQ(models.Model):
    question = models.CharField("Вопрос", max_length=255)
    answer = models.TextField("Ответ")
    order = models.PositiveSmallIntegerField("Порядок", default=0)
    is_published = models.BooleanField("Опубликован", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Вопрос FAQ"
        verbose_name_plural = "FAQ"

    def __str__(self):
        return self.question


class Promotion(models.Model):
    title = models.CharField("Заголовок", max_length=200)
    subtitle = models.CharField("Подзаголовок", max_length=255, blank=True)
    body = models.TextField("Описание", blank=True)
    image = models.ImageField("Изображение", upload_to="promotions/", blank=True)
    starts_at = models.DateField("Начало", default=timezone.localdate)
    ends_at = models.DateField("Окончание", null=True, blank=True)
    is_active = models.BooleanField("Активна", default=True)

    class Meta:
        ordering = ["-starts_at"]
        verbose_name = "Акция"
        verbose_name_plural = "Акции"

    def __str__(self):
        return self.title


class Notification(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Пользователь",
    )
    title = models.CharField("Заголовок", max_length=160)
    message = models.TextField("Текст")
    link = models.CharField("Ссылка", max_length=255, blank=True)
    is_read = models.BooleanField("Прочитано", default=False)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"

    def __str__(self):
        return self.title


class Feedback(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Новое"
        IN_PROGRESS = "in_progress", "В работе"
        CLOSED = "closed", "Закрыто"

    name = models.CharField("Имя", max_length=120)
    email = models.EmailField("Email")
    phone = models.CharField("Телефон", max_length=32, blank=True)
    topic = models.CharField("Тема", max_length=120)
    message = models.TextField("Сообщение")
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    response = models.TextField("Ответ", blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appeals",
        verbose_name="Участник",
    )
    processed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Обработал",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Обращение"
        verbose_name_plural = "Обращения"

    def __str__(self):
        return f"{self.name}: {self.topic}"


class AuditLog(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Пользователь",
    )
    action = models.CharField("Действие", max_length=120)
    entity = models.CharField("Объект", max_length=120, blank=True)
    entity_id = models.CharField("ID объекта", max_length=40, blank=True)
    details = models.TextField("Подробности", blank=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Журнал действий"
        verbose_name_plural = "Журнал действий"

    def __str__(self):
        return f"{self.action} — {self.user}"
