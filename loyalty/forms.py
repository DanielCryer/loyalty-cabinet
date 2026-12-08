"""Формы приложения."""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from .models import (
    FAQ,
    Feedback,
    Level,
    News,
    ParticipantProfile,
    Promotion,
    Purchase,
    Reward,
    StoreSettings,
    User,
)
from .services import spend_percent_limit


class RegisterForm(UserCreationForm):
    email = forms.EmailField(label="Email", required=True)
    first_name = forms.CharField(label="Имя", max_length=60)
    last_name = forms.CharField(label="Фамилия", max_length=60, required=False)
    phone = forms.CharField(label="Телефон", max_length=32, required=False)
    consent_pd = forms.BooleanField(
        label="Согласен на обработку персональных данных",
        required=True,
    )

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "phone",
            "password1",
            "password2",
        )

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Пользователь с таким email уже зарегистрирован.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.phone = self.cleaned_data["phone"]
        user.role = User.Role.PARTICIPANT
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Имя", max_length=60)
    last_name = forms.CharField(label="Фамилия", max_length=60, required=False)
    email = forms.EmailField(label="Email")
    phone = forms.CharField(label="Телефон", max_length=32, required=False)

    class Meta:
        model = ParticipantProfile
        fields = ("birth_date", "avatar")
        widgets = {"birth_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user_id:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email
            self.fields["phone"].initial = self.instance.user.phone

    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data["phone"]
        if commit:
            user.save()
            profile.save()
        return profile


class ParticipantBalanceSelect(forms.Select):
    """Опции несут баланс, чтобы страница считала лимит без отдельного запроса."""

    balance_map = None

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if value and self.balance_map is not None:
            option["attrs"]["data-balance"] = self.balance_map.get(str(value), 0)
        return option


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = (
            "participant",
            "receipt_number",
            "purchased_at",
            "amount",
            "points_spent",
            "comment",
        )
        labels = {"points_spent": "Списать баллов"}
        widgets = {
            "participant": ParticipantBalanceSelect(),
            "purchased_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "points_spent": forms.NumberInput(attrs={"min": "0", "step": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        participants = (
            ParticipantProfile.objects.select_related("user")
            .order_by("user__last_name")
        )
        self.fields["participant"].queryset = participants
        self.fields["participant"].widget.balance_map = {
            str(pk): balance
            for pk, balance in participants.values_list("pk", "points_balance")
        }
        self.fields["points_spent"].required = False
        if not self.initial.get("purchased_at"):
            self.initial["purchased_at"] = forms.DateTimeField().to_python(None)

    def clean_receipt_number(self):
        receipt = self.cleaned_data["receipt_number"].strip()
        qs = Purchase.objects.filter(receipt_number__iexact=receipt)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Покупка с таким номером чека уже существует.")
        return receipt

    def clean(self):
        cleaned_data = super().clean()
        points_spent = cleaned_data.get("points_spent") or 0
        cleaned_data["points_spent"] = points_spent
        participant = cleaned_data.get("participant")
        amount = cleaned_data.get("amount")
        if participant is None or amount is None or points_spent <= 0:
            return cleaned_data
        settings_obj = StoreSettings.load()
        percent_limit = spend_percent_limit(amount, settings_obj)
        if points_spent > participant.points_balance:
            self.add_error(
                "points_spent",
                f"Нельзя списать {points_spent} баллов: максимум по балансу — "
                f"{participant.points_balance} баллов.",
            )
        elif points_spent > percent_limit:
            self.add_error(
                "points_spent",
                f"Нельзя списать {points_spent} баллов: максимум по настройке "
                f"{settings_obj.max_spend_percent}% от суммы {amount} ₽ — "
                f"{percent_limit} баллов.",
            )
        return cleaned_data


class CSVUploadForm(forms.Form):
    file = forms.FileField(label="CSV-файл")


class RewardForm(forms.ModelForm):
    class Meta:
        model = Reward
        fields = (
            "category",
            "name",
            "description",
            "cost_points",
            "stock",
            "image",
            "terms",
            "is_active",
        )


class LevelForm(forms.ModelForm):
    class Meta:
        model = Level
        fields = (
            "name",
            "min_spent",
            "accrual_percent",
            "discount_percent",
            "color",
            "benefits",
            "order",
        )


class StoreSettingsForm(forms.ModelForm):
    class Meta:
        model = StoreSettings
        fields = (
            "store_name",
            "slogan",
            "logo",
            "primary_color",
            "phone",
            "email",
            "address",
            "work_hours",
            "welcome_bonus",
            "birthday_bonus",
            "max_spend_percent",
            "points_ttl_days",
        )
        widgets = {"primary_color": forms.TextInput(attrs={"type": "color"})}


class NewsForm(forms.ModelForm):
    class Meta:
        model = News
        fields = ("title", "slug", "excerpt", "body", "image", "published_at", "is_published")
        widgets = {
            "published_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
        }


class FAQForm(forms.ModelForm):
    class Meta:
        model = FAQ
        fields = ("question", "answer", "order", "is_published")


class PromotionForm(forms.ModelForm):
    class Meta:
        model = Promotion
        fields = ("title", "subtitle", "body", "image", "starts_at", "ends_at", "is_active")
        widgets = {
            "starts_at": forms.DateInput(attrs={"type": "date"}),
            "ends_at": forms.DateInput(attrs={"type": "date"}),
        }


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ("name", "email", "phone", "topic", "message")
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}


class RequestCommentForm(forms.Form):
    comment = forms.CharField(label="Комментарий", max_length=255, required=False)


class BonusForm(forms.Form):
    points = forms.IntegerField(label="Баллы", min_value=1, max_value=100000)
    reason = forms.CharField(label="Основание", max_length=200)


class ManagerResponseForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ("status", "response")
        widgets = {"response": forms.Textarea(attrs={"rows": 4})}


class NotificationForm(forms.Form):
    AUDIENCE_CHOICES = (
        ("participants", "Участники"),
        ("managers", "Менеджеры"),
        ("all", "Все"),
    )
    title = forms.CharField(label="Заголовок", max_length=160)
    message = forms.CharField(label="Текст", widget=forms.Textarea(attrs={"rows": 5}))
    audience = forms.ChoiceField(
        label="Кому",
        choices=AUDIENCE_CHOICES,
        initial="participants",
    )
