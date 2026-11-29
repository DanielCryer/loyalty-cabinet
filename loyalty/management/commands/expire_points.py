"""Запуск сгорания баллов старше срока жизни."""

from django.core.management.base import BaseCommand

from loyalty.services import expire_points


class Command(BaseCommand):
    help = "Списывает баллы, срок жизни которых истёк."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Показать число затронутых профилей без записи изменений.",
        )

    def handle(self, *args, **options):
        affected = expire_points(dry_run=options["dry_run"])
        if options["dry_run"]:
            self.stdout.write(f"Будет обработано профилей: {affected}. Изменения не вносились.")
        else:
            self.stdout.write(f"Сгорание баллов выполнено. Обработано профилей: {affected}.")
