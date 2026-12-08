"""Смоук-проверка страниц: аноним, участник, менеджер, администратор."""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.test import Client  # noqa: E402

ANON = [
    "/", "/about/", "/how-it-works/", "/levels/", "/rewards/", "/promotions/",
    "/news/", "/faq/", "/contacts/", "/feedback/", "/privacy/", "/help/",
    "/login/", "/register/",
]
PARTICIPANT = [
    "/cabinet/", "/cabinet/history/", "/cabinet/rewards/", "/cabinet/requests/",
    "/cabinet/profile/", "/cabinet/notifications/", "/cabinet/support/",
    "/cabinet/export/points/", "/cabinet/export/certificate/",
]
MANAGER = [
    "/manage/", "/manage/participants/", "/manage/purchases/", "/manage/purchases/new/",
    "/manage/purchases/import/", "/manage/rewards/", "/manage/requests/",
    "/manage/content/", "/manage/feedback/", "/manage/reports/",
    "/manage/export/purchases/", "/manage/export/requests/", "/manage/export/summary/",
]
ADMIN = [
    "/manage/settings/",
    "/manage/settings/levels/new/",
    "/manage/audit/",
    "/manage/notifications/",
]


def check(client, urls, label):
    failures = 0
    for url in urls:
        response = client.get(url, follow=False)
        ok = response.status_code in (200, 302)
        if not ok:
            failures += 1
        print(f"{label:12} {response.status_code} {url}")
    return failures


def login(username, password):
    client = Client()
    assert client.login(username=username, password=password), f"login failed: {username}"
    return client


def main():
    failures = 0
    failures += check(Client(), ANON, "anon")
    failures += check(login("participant", "Participant12345"), PARTICIPANT, "participant")
    manager = login("manager", "Manager12345")
    failures += check(manager, MANAGER, "manager")
    # Менеджер не должен видеть настройки администратора.
    response = manager.get("/manage/settings/")
    print(f"manager      403 {response.status_code} /manage/settings/ (ожидается 403)")
    if response.status_code != 403:
        failures += 1
    failures += check(login("admin", "Admin12345"), ADMIN, "admin")
    print(f"\nНе пройдено проверок: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
