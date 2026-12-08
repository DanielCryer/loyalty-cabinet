"""Регистрация моделей в служебной админке Django."""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import ValidationError

from .models import (
    FAQ,
    AuditLog,
    Category,
    Feedback,
    Level,
    News,
    Notification,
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
from .services import approve_redemption, issue_redemption, notify, reject_redemption


def _process_redemptions(model_admin, request, queryset, handler, required_status, label):
    selected_count = queryset.count()
    eligible = queryset.filter(status=required_status)
    eligible_count = eligible.count()
    done = 0
    errors = 0
    for request_obj in eligible:
        try:
            handler(request_obj, request.user)
        except ValidationError:
            errors += 1
        else:
            done += 1
    skipped = selected_count - eligible_count
    level = messages.SUCCESS
    if errors:
        level = messages.ERROR
    elif not done:
        level = messages.WARNING
    model_admin.message_user(
        request,
        f"{label}: {done}. Пропущено: {skipped}. Ошибок: {errors}.",
        level,
    )


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "full_name", "email", "role", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Роль и контакты", {"fields": ("role", "phone")}),)


@admin.register(ParticipantProfile)
class ParticipantProfileAdmin(admin.ModelAdmin):
    list_display = ("card_number", "user", "level", "points_balance", "total_spent")
    search_fields = ("card_number", "user__last_name", "user__email")
    list_filter = ("level",)


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ("name", "min_spent", "accrual_percent", "discount_percent", "order")
    ordering = ("min_spent",)


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_number",
        "participant",
        "purchased_at",
        "amount",
        "points_accrued",
        "points_spent",
        "status",
    )
    search_fields = ("receipt_number", "participant__card_number", "participant__user__last_name")
    list_filter = ("status", "purchased_at")
    readonly_fields = ("points_accrued", "points_spent")


@admin.register(PointTransaction)
class PointTransactionAdmin(admin.ModelAdmin):
    list_display = ("participant", "type", "points", "balance_after", "created_at")
    list_filter = ("type", "created_at")
    search_fields = ("participant__user__last_name", "reason")


@admin.register(Reward)
class RewardAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "cost_points", "stock", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("name",)


@admin.register(RedemptionRequest)
class RedemptionRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "participant", "reward", "status", "points_spent", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("participant__user__last_name", "reward__name")
    actions = ("approve_selected", "reject_selected", "issue_selected")

    @admin.action(description="Одобрить выбранные")
    def approve_selected(self, request, queryset):
        _process_redemptions(
            self,
            request,
            queryset,
            approve_redemption,
            RedemptionRequest.Status.NEW,
            "Одобрено",
        )

    @admin.action(description="Отклонить выбранные")
    def reject_selected(self, request, queryset):
        _process_redemptions(
            self,
            request,
            queryset,
            reject_redemption,
            RedemptionRequest.Status.NEW,
            "Отклонено",
        )

    @admin.action(description="Выдать выбранные")
    def issue_selected(self, request, queryset):
        _process_redemptions(
            self,
            request,
            queryset,
            issue_redemption,
            RedemptionRequest.Status.APPROVED,
            "Выдано",
        )


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = ("title", "published_at", "is_published")
    list_filter = ("is_published",)
    prepopulated_fields = {"slug": ("title",)}
    actions = ("publish_selected", "unpublish_selected")

    @admin.action(description="Опубликовать выбранные")
    def publish_selected(self, request, queryset):
        updated = queryset.filter(is_published=False).update(is_published=True)
        self.message_user(request, f"Опубликовано новостей: {updated}.")

    @admin.action(description="Снять с публикации")
    def unpublish_selected(self, request, queryset):
        updated = queryset.filter(is_published=True).update(is_published=False)
        self.message_user(
            request,
            f"Снято с публикации новостей: {updated}.",
        )


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ("question", "order", "is_published")


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ("title", "starts_at", "ends_at", "is_active")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("name", "topic", "status", "user", "created_at")
    list_filter = ("status",)
    actions = ("close_selected",)

    @admin.action(description="Закрыть выбранные")
    def close_selected(self, request, queryset):
        closed = 0
        for obj in queryset.exclude(status=Feedback.Status.CLOSED).select_related("user"):
            obj.status = Feedback.Status.CLOSED
            obj.processed_by = request.user
            obj.save(update_fields=["status", "processed_by"])
            closed += 1
            if obj.user_id:
                notify(
                    obj.user,
                    "Статус обращения",
                    f"Обращение «{obj.topic}». Новый статус: {obj.get_status_display()}.",
                    "/cabinet/support/",
                )
        self.message_user(request, f"Закрыто обращений: {closed}.")


@admin.register(StoreSettings)
class StoreSettingsAdmin(admin.ModelAdmin):
    list_display = ("store_name", "phone", "email", "updated_at")

    def has_add_permission(self, request):
        return not StoreSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Category)
admin.site.register(Product)
admin.site.register(RewardCategory)
admin.site.register(Notification)
admin.site.register(AuditLog)
