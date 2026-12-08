"""Бизнес-логика программы лояльности: баллы, уровни, заявки, импорт."""

from __future__ import annotations

import csv
import io
from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    AuditLog,
    Level,
    Notification,
    ParticipantProfile,
    PointTransaction,
    Purchase,
    RedemptionRequest,
    Reward,
    StoreSettings,
    User,
)


def site_settings() -> StoreSettings:
    return StoreSettings.load()


def spend_percent_limit(
    amount: Decimal,
    settings_obj: StoreSettings | None = None,
) -> int:
    """Максимум списания по проценту от суммы покупки, с округлением вниз."""
    settings_obj = settings_obj or site_settings()
    return int(
        (amount * Decimal(settings_obj.max_spend_percent) / Decimal("100"))
        .to_integral_value(rounding=ROUND_FLOOR)
    )


def max_points_to_spend(
    amount: Decimal,
    balance: int,
    settings_obj: StoreSettings | None = None,
) -> int:
    """Меньшее из баланса и процентного лимита; отрицательным не бывает."""
    return max(0, min(balance, spend_percent_limit(amount, settings_obj)))


def log_action(
    user,
    action: str,
    entity: str = "",
    entity_id: str = "",
    details: str = "",
    ip=None,
):
    """Пишет действие в журнал. Ошибка логирования не должна ломать операцию."""
    try:
        AuditLog.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id or ""),
            details=details,
            ip=ip,
        )
    except Exception:  # noqa: BLE001 - журнал не должен прерывать бизнес-операцию
        pass


def notify(user, title: str, message: str, link: str = ""):
    if user is None:
        return
    Notification.objects.create(user=user, title=title, message=message, link=link)


def notify_managers(title: str, message: str, link: str = ""):
    for manager in User.objects.filter(
        role__in=[User.Role.MANAGER, User.Role.ADMIN],
        is_active=True,
    ):
        notify(manager, title, message, link)


def recalculate_level(profile: ParticipantProfile) -> Level | None:
    """Пересчитывает накопления за 12 месяцев и уровень участника."""
    since = timezone.now() - timedelta(days=365)
    total = (
        Purchase.objects.filter(
            participant=profile,
            status=Purchase.Status.CONFIRMED,
            purchased_at__gte=since,
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0")
    )
    profile.total_spent = total
    level = Level.objects.filter(min_spent__lte=total).order_by("-min_spent", "order").first()
    if level is None:
        level = Level.objects.order_by("min_spent").first()
    profile.level = level
    profile.save(update_fields=["total_spent", "level", "updated_at"])
    return level


def _change_balance(
    profile: ParticipantProfile,
    points: int,
    tx_type: str,
    reason: str,
    user,
    purchase=None,
    redemption=None,
    allow_negative=False,
):
    """Меняет баланс и создаёт операцию. Вызывается внутри atomic-блока."""
    new_balance = profile.points_balance + points
    if new_balance < 0 and not allow_negative:
        raise ValidationError("Недостаточно баллов на балансе для этой операции.")
    profile.points_balance = new_balance
    profile.save(update_fields=["points_balance", "updated_at"])
    return PointTransaction.objects.create(
        participant=profile,
        type=tx_type,
        points=points,
        balance_after=new_balance,
        reason=reason,
        purchase=purchase,
        redemption=redemption,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )


def accrue_for_purchase(purchase: Purchase, user=None) -> int:
    """Списывает оплату баллами и начисляет баллы на сумму за вычетом списания."""
    with transaction.atomic():
        settings_obj = site_settings()
        purchase = Purchase.objects.select_for_update().get(pk=purchase.pk)
        if purchase.status != Purchase.Status.CONFIRMED:
            raise ValidationError("Нельзя начислить баллы по отменённой покупке.")
        already_processed = PointTransaction.objects.filter(
            purchase=purchase,
            type__in=[PointTransaction.Type.SPENDING, PointTransaction.Type.ACCRUAL],
        ).exists()
        if purchase.points_accrued or already_processed:
            raise ValidationError("Баллы по этой покупке уже начислены или списаны.")
        profile = ParticipantProfile.objects.select_for_update().get(pk=purchase.participant_id)
        spent = purchase.points_spent or 0
        maximum = max_points_to_spend(purchase.amount, profile.points_balance, settings_obj)
        if spent > maximum:
            raise ValidationError(
                f"Нельзя списать {spent} баллов по чеку {purchase.receipt_number}: "
                f"доступно не более {maximum} (баланс {profile.points_balance}, "
                f"лимит {settings_obj.max_spend_percent}% от суммы)."
            )
        if spent:
            _change_balance(
                profile,
                -spent,
                PointTransaction.Type.SPENDING,
                f"Оплата баллами по чеку {purchase.receipt_number}",
                user,
                purchase=purchase,
            )
        level = profile.level or Level.objects.order_by("min_spent").first()
        percent = level.accrual_percent if level else Decimal("3")
        net_amount = max(Decimal("0"), purchase.amount - Decimal(spent))
        points = int(
            (net_amount * percent / Decimal("100")).to_integral_value(
                rounding=ROUND_FLOOR
            )
        )
        purchase.points_accrued = points
        purchase.save(update_fields=["points_accrued"])
        if points:
            _change_balance(
                profile,
                points,
                PointTransaction.Type.ACCRUAL,
                f"Покупка по чеку {purchase.receipt_number}",
                user,
                purchase=purchase,
            )
        recalculate_level(profile)
        notify(
            profile.user,
            "Начислены баллы",
            f"За покупку на {purchase.amount} ₽ начислено {points} баллов.",
            "/cabinet/history/",
        )
        log_action(user, "Начисление баллов", "Purchase", purchase.pk, f"{points} баллов")
        return points


def reverse_purchase(purchase: Purchase, user=None) -> int:
    """Отменяет покупку: зачисляет обратно списанные баллы, сторнирует начисленные.

    Возвращает число начисленных баллов (points_accrued), не списанных.
    """
    with transaction.atomic():
        purchase = Purchase.objects.select_for_update().get(pk=purchase.pk)
        if purchase.status != Purchase.Status.CONFIRMED:
            raise ValidationError("Покупка уже отменена.")
        profile = ParticipantProfile.objects.select_for_update().get(pk=purchase.participant_id)
        spent = purchase.points_spent or 0
        points = purchase.points_accrued
        if spent:
            _change_balance(
                profile,
                spent,
                PointTransaction.Type.REVERSAL,
                f"Возврат баллов по чеку {purchase.receipt_number}",
                user,
                purchase=purchase,
            )
        if points:
            _change_balance(
                profile,
                -points,
                PointTransaction.Type.REVERSAL,
                f"Сторно начисления по чеку {purchase.receipt_number}",
                user,
                purchase=purchase,
                allow_negative=True,
            )
        purchase.status = Purchase.Status.CANCELLED
        purchase.save(update_fields=["status"])
        recalculate_level(profile)
        balance = profile.points_balance
        if balance < 0:
            balance_text = f"Баланс ушёл в минус: {balance} баллов."
        else:
            balance_text = f"Баланс: {balance} баллов."
        notify(
            profile.user,
            "Покупка отменена",
            f"Покупка по чеку {purchase.receipt_number} отменена. {balance_text}",
            "/cabinet/history/",
        )
        log_action(
            user,
            "Отмена покупки",
            "Purchase",
            purchase.pk,
            f"Возврат {spent} баллов, сторно {points} баллов, баланс {balance}",
        )
        return points


def create_redemption(
    profile: ParticipantProfile,
    reward: Reward,
    comment: str = "",
    user=None,
) -> RedemptionRequest:
    """Создаёт заявку на награду. Баллы списываются только при одобрении."""
    with transaction.atomic():
        profile = ParticipantProfile.objects.select_for_update().get(pk=profile.pk)
        reward = Reward.objects.select_for_update().get(pk=reward.pk)
        if not reward.is_active:
            raise ValidationError("Награда недоступна.")
        if reward.stock <= 0:
            raise ValidationError("Награда закончилась.")
        if profile.points_balance < reward.cost_points:
            raise ValidationError(
                f"Недостаточно баллов: нужно {reward.cost_points}, "
                f"на балансе {profile.points_balance}."
            )
        request_obj = RedemptionRequest.objects.create(
            participant=profile,
            reward=reward,
            points_spent=reward.cost_points,
            comment=comment,
        )
        notify(
            profile.user,
            "Заявка создана",
            f"Заявка на «{reward.name}» принята и ожидает решения менеджера.",
            "/cabinet/requests/",
        )
        notify_managers(
            "Новая заявка на награду",
            f"{profile.user.full_name} запросил «{reward.name}».",
            "/manage/requests/",
        )
        log_action(user, "Создана заявка на награду", "RedemptionRequest", request_obj.pk)
        return request_obj


def approve_redemption(
    request_obj: RedemptionRequest,
    user=None,
    comment: str = "",
) -> RedemptionRequest:
    with transaction.atomic():
        request_obj = (
            RedemptionRequest.objects.select_for_update()
            .select_related("participant", "reward")
            .get(pk=request_obj.pk)
        )
        if request_obj.status != RedemptionRequest.Status.NEW:
            raise ValidationError("Одобрить можно только новую заявку.")
        profile = ParticipantProfile.objects.select_for_update().get(pk=request_obj.participant_id)
        reward = Reward.objects.select_for_update().get(pk=request_obj.reward_id)
        if reward.stock <= 0:
            raise ValidationError("Награда закончилась, заявку нельзя одобрить.")
        points = request_obj.points_spent
        if profile.points_balance < points:
            raise ValidationError("У участника недостаточно баллов.")
        _change_balance(
            profile,
            -points,
            PointTransaction.Type.SPENDING,
            f"Награда «{reward.name}»",
            user,
            redemption=request_obj,
        )
        reward.stock -= 1
        reward.save(update_fields=["stock"])
        request_obj.status = RedemptionRequest.Status.APPROVED
        request_obj.manager_comment = comment
        request_obj.processed_by = user if getattr(user, "is_authenticated", False) else None
        request_obj.processed_at = timezone.now()
        request_obj.save(
            update_fields=[
                "status",
                "points_spent",
                "manager_comment",
                "processed_by",
                "processed_at",
            ]
        )
        notify(
            profile.user,
            "Заявка одобрена",
            f"Заявка на «{reward.name}» одобрена. Сможете получить награду в магазине.",
            "/cabinet/requests/",
        )
        log_action(user, "Одобрена заявка на награду", "RedemptionRequest", request_obj.pk)
        return request_obj


def reject_redemption(
    request_obj: RedemptionRequest,
    user=None,
    comment: str = "",
) -> RedemptionRequest:
    with transaction.atomic():
        request_obj = RedemptionRequest.objects.select_for_update().get(pk=request_obj.pk)
        if request_obj.status != RedemptionRequest.Status.NEW:
            raise ValidationError("Отклонить можно только новую заявку.")
        request_obj.status = RedemptionRequest.Status.REJECTED
        request_obj.manager_comment = comment
        request_obj.processed_by = user if getattr(user, "is_authenticated", False) else None
        request_obj.processed_at = timezone.now()
        request_obj.save(
            update_fields=[
                "status",
                "manager_comment",
                "processed_by",
                "processed_at",
            ]
        )
        notify(
            request_obj.participant.user,
            "Заявка отклонена",
            f"Заявка на «{request_obj.reward.name}» отклонена. {comment}".strip(),
            "/cabinet/requests/",
        )
        log_action(user, "Отклонена заявка на награду", "RedemptionRequest", request_obj.pk)
        return request_obj


def issue_redemption(request_obj: RedemptionRequest, user=None) -> RedemptionRequest:
    with transaction.atomic():
        request_obj = RedemptionRequest.objects.select_for_update().get(pk=request_obj.pk)
        if request_obj.status != RedemptionRequest.Status.APPROVED:
            raise ValidationError("Выдать можно только одобренную заявку.")
        request_obj.status = RedemptionRequest.Status.ISSUED
        request_obj.processed_by = user if getattr(user, "is_authenticated", False) else None
        request_obj.processed_at = timezone.now()
        request_obj.save(update_fields=["status", "processed_by", "processed_at"])
        notify(
            request_obj.participant.user,
            "Награда выдана",
            f"Награда «{request_obj.reward.name}» выдана. Спасибо, что участвуете!",
            "/cabinet/requests/",
        )
        log_action(user, "Выдана награда", "RedemptionRequest", request_obj.pk)
        return request_obj


def cancel_redemption(request_obj: RedemptionRequest, user=None) -> RedemptionRequest:
    """Отменяет одобренную заявку и возвращает баллы."""
    with transaction.atomic():
        request_obj = (
            RedemptionRequest.objects.select_for_update()
            .select_related("participant", "reward")
            .get(pk=request_obj.pk)
        )
        if request_obj.status != RedemptionRequest.Status.APPROVED:
            raise ValidationError("Отменить можно только одобренную заявку.")
        profile = ParticipantProfile.objects.select_for_update().get(pk=request_obj.participant_id)
        reward = Reward.objects.select_for_update().get(pk=request_obj.reward_id)
        _change_balance(
            profile,
            request_obj.points_spent,
            PointTransaction.Type.ADJUSTMENT,
            f"Возврат за отменённую заявку «{reward.name}»",
            user,
            redemption=request_obj,
        )
        reward.stock += 1
        reward.save(update_fields=["stock"])
        request_obj.status = RedemptionRequest.Status.CANCELLED
        request_obj.processed_by = user if getattr(user, "is_authenticated", False) else None
        request_obj.processed_at = timezone.now()
        request_obj.save(update_fields=["status", "processed_by", "processed_at"])
        notify(
            profile.user,
            "Заявка отменена",
            f"Заявка на «{reward.name}» отменена, баллы возвращены на баланс.",
            "/cabinet/requests/",
        )
        log_action(user, "Отменена заявка на награду", "RedemptionRequest", request_obj.pk)
        return request_obj


def add_bonus(
    profile: ParticipantProfile,
    points: int,
    reason: str,
    user=None,
) -> PointTransaction:
    if points <= 0:
        raise ValidationError("Бонус должен быть положительным.")
    with transaction.atomic():
        profile = ParticipantProfile.objects.select_for_update().get(pk=profile.pk)
        tx = _change_balance(profile, points, PointTransaction.Type.BONUS, reason, user)
        notify(profile.user, "Начислен бонус", f"{reason}: +{points} баллов.", "/cabinet/history/")
        log_action(user, "Начислен бонус", "ParticipantProfile", profile.pk, f"{points} баллов")
        return tx


def _parse_points_spent(raw) -> int:
    """Баллы к списанию из CSV: пустое значение — 0, иначе целое неотрицательное."""
    text = (raw or "").strip()
    if not text:
        return 0
    try:
        value = int(text)
    except ValueError as exc:
        raise ValueError("points_spent должен быть целым неотрицательным") from exc
    if value < 0:
        raise ValueError("points_spent должен быть целым неотрицательным")
    return value


def import_purchases_csv(uploaded_file, user=None) -> tuple[int, list[tuple[int, str]]]:
    """Импорт покупок из CSV. Возвращает число созданных и список ошибок."""
    raw = uploaded_file.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    required = {"receipt_number", "card_number", "amount"}
    if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
        raise ValidationError("CSV должен содержать колонки receipt_number, card_number, amount.")
    created = 0
    errors: list[tuple[int, str]] = []
    for line_no, row in enumerate(reader, start=2):
        try:
            receipt = (row.get("receipt_number") or "").strip()
            card = (row.get("card_number") or "").strip()
            amount = Decimal((row.get("amount") or "0").replace(",", ".").strip())
            points_spent = _parse_points_spent(row.get("points_spent"))
            if not receipt or not card or amount <= 0:
                raise ValueError("пустые обязательные поля или сумма ≤ 0")
            profile = ParticipantProfile.objects.get(card_number=card)
            purchased_at = timezone.now()
            if row.get("purchased_at"):
                from django.utils.dateparse import parse_datetime

                parsed = parse_datetime(row["purchased_at"].strip())
                if parsed is not None:
                    purchased_at = (
                        parsed
                        if timezone.is_aware(parsed)
                        else timezone.make_aware(parsed)
                    )
            with transaction.atomic():
                if Purchase.objects.filter(receipt_number=receipt).exists():
                    raise ValueError(f"чек {receipt} уже существует")
                purchase = Purchase.objects.create(
                    participant=profile,
                    receipt_number=receipt,
                    purchased_at=purchased_at,
                    amount=amount,
                    points_spent=points_spent,
                    comment=(row.get("comment") or "")[:255],
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                )
                accrue_for_purchase(purchase, user)
            created += 1
        except ParticipantProfile.DoesNotExist:
            errors.append((line_no, f"карта {card or '—'} не найдена"))
        except ValidationError as exc:
            errors.append((line_no, exc.messages[0]))
        except Exception as exc:  # noqa: BLE001 - строка импорта не должна прерывать весь файл
            errors.append((line_no, str(exc)))
    log_action(user, "Импорт покупок", details=f"создано {created}, ошибок {len(errors)}")
    return created, errors


def expire_points(dry_run: bool = False) -> int:
    """Списывает баллы старше срока жизни. Возвращает число затронутых профилей."""
    settings_obj = site_settings()
    cutoff = timezone.now() - timedelta(days=settings_obj.points_ttl_days)
    affected = 0
    for profile in ParticipantProfile.objects.filter(points_balance__gt=0):
        old_accruals = (
            PointTransaction.objects.filter(
                participant=profile,
                type__in=[PointTransaction.Type.ACCRUAL, PointTransaction.Type.BONUS],
                created_at__lt=cutoff,
            ).aggregate(total=Sum("points"))["total"]
            or 0
        )
        already_expired = (
            PointTransaction.objects.filter(
                participant=profile,
                type=PointTransaction.Type.EXPIRY,
            ).aggregate(total=Sum("points"))["total"]
            or 0
        )
        available_old = old_accruals + already_expired  # already_expired отрицательный
        if available_old <= 0:
            continue
        if dry_run:
            affected += 1
            continue
        points = min(profile.points_balance, available_old)
        with transaction.atomic():
            profile = ParticipantProfile.objects.select_for_update().get(pk=profile.pk)
            _change_balance(
                profile,
                -points,
                PointTransaction.Type.EXPIRY,
                f"Сгорание баллов старше {settings_obj.points_ttl_days} дней",
                None,
            )
        affected += 1
    return affected


def accrue_birthday_bonus(dry_run: bool = False) -> int:
    """Начисляет бонус ко дню рождения один раз в год."""
    today = timezone.localdate()
    settings_obj = site_settings()
    count = 0
    for profile in ParticipantProfile.objects.filter(
        birth_date__month=today.month,
        birth_date__day=today.day,
    ):
        reason = f"Бонус ко дню рождения {today.year}"
        if PointTransaction.objects.filter(participant=profile, reason=reason).exists():
            continue
        if dry_run:
            count += 1
            continue
        add_bonus(profile, settings_obj.birthday_bonus, reason)
        count += 1
    return count
