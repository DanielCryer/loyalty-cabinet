"""Тесты формы регистрации: почта, согласие и роль участника."""

from django.test import TestCase

from loyalty.forms import RegisterForm
from loyalty.models import User


class RegisterFormTests(TestCase):
    def data(self, **overrides):
        data = {
            "username": "new_user",
            "email": "New.User@Example.com",
            "first_name": "Новый",
            "last_name": "Участник",
            "phone": "+7 900 000-00-00",
            "password1": "StrongPass!2026",
            "password2": "StrongPass!2026",
            "consent_pd": "on",
        }
        data.update(overrides)
        return data

    def test_email_is_normalized_and_role_is_participant(self):
        form = RegisterForm(data=self.data())

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()

        self.assertEqual(user.email, "new.user@example.com")
        self.assertEqual(user.role, User.Role.PARTICIPANT)
        self.assertEqual(user.phone, "+7 900 000-00-00")

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username="existing",
            email="taken@example.com",
            password="StrongPass!2026",
        )
        form = RegisterForm(data=self.data(email="TAKEN@Example.com", username="another"))

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_consent_and_password_confirmation_are_required(self):
        without_consent = RegisterForm(data=self.data(consent_pd=""))
        mismatched = RegisterForm(data=self.data(password2="Different!2026"))

        self.assertFalse(without_consent.is_valid())
        self.assertIn("consent_pd", without_consent.errors)
        self.assertFalse(mismatched.is_valid())
        self.assertIn("password2", mismatched.errors)
