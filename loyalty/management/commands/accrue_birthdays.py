"""Запуск начисления бонуса ко дню рождения."""

from django.core.management.base import BaseCommand

from loyalty.services import accrue_birthday_bonus


class Command(BaseCommand):
    help = "Начисляет бонус участникам, чей день рождения наступает сегодня."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Показать число участников без начисления баллов.",
        )

    def handle(self, *args, **options):
        affected = accrue_birthday_bonus(dry_run=options["dry_run"])
        if options["dry_run"]:
            self.stdout.write(
                f"Бонус будет начислен участникам: {affected}. "
                "Изменения не вносились."
            )
        else:
            self.stdout.write(f"Начисление выполнено. Участников обработано: {affected}.")
