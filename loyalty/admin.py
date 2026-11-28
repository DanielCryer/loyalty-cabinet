"""Регистрация моделей в служебной админке Django."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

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
    list_display = ("receipt_number", "participant", "purchased_at", "amount", "points_accrued", "status")
    search_fields = ("receipt_number", "participant__card_number", "participant__user__last_name")
    list_filter = ("status", "purchased_at")
    readonly_fields = ("points_accrued",)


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


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = ("title", "published_at", "is_published")
    list_filter = ("is_published",)
    prepopulated_fields = {"slug": ("title",)}


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ("question", "order", "is_published")


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ("title", "starts_at", "ends_at", "is_active")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("name", "topic", "status", "created_at")
    list_filter = ("status",)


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
