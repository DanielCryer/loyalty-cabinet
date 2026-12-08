# Тестирование

Проверки делятся на три команды: системная проверка Django, модульные и функциональные тесты, смоук-проверка страниц. Все команды выполняются из корня репозитория.

## Быстрый прогон

```powershell
cd D:\projects\loyalty-cabinet
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" manage.py check
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" manage.py test
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" scripts\smoke_check.py
```

`check` сообщает об отсутствии проблем, `test` выполняет 95 тестов, `smoke_check.py` проходит 41 адрес без провалов и ожидает 403 на `/manage/settings/` для менеджера.

Отдельные прогоны: `test_access` — 6, `test_views` — 16, `test_admin_pages` — 17 тестов.

## Структура тестов

| Файл | Область |
|------|---------|
|`test_services.py`|Баллы и уровни, заявки, оплата покупки баллами (лимит под блокировкой, начисление на нетто), отмена с возвратом списанного и сторно, CSV-импорт с `points_spent` и ошибками строк, фиксированная стоимость заявки|
|`test_views.py`|Публичные страницы, регистрация, кабинет, покупка, заявки, настройки; списание в списке покупок, карточке участника, обзоре и истории баллов|
|`test_access.py`|Аноним, 403 для чужих ролей, доступ администратора|
|`test_admin_pages.py`|Страницы администратора, поиск и пагинация журнала, рассылка по аудиториям, массовые действия Django admin|
|`test_exports.py`|XLSX и DOCX: MIME-тип, содержимое, колонка «Списано» в отчёте покупок|
|`test_seed_demo.py`|Демо-заявки четырёх статусов и повторный запуск|
|`test_expire_points_command.py`, `test_accrue_birthdays_command.py`|`dry-run`, идемпотентность команд|
|`test_forms_registration.py`, `test_forms_purchase.py`|Валидация форм, дубликаты номера чека, лимит списания по балансу и проценту из настроек|
|`test_views_requests.py`, `test_views_bulk.py`, `test_views_import.py`|Сценарии кабинета и панели, массовые действия, импорт CSV (включая `points_spent` и ошибки строк)|

Общие фикстуры находятся в `loyalty/tests/base.py`. Новые тесты бизнес-логики добавляются в `test_services.py` или отдельный модуль с наследованием от `LoyaltyTestCase`; тесты команд используют `call_command` и `StringIO`.

## Исправленные дефекты

Навигация на средних ширинах, неполный набор статусов в демо-данных, списание текущей цены награды вместо сохранённой и неверное число баллов в flash-сообщении исправлены отдельными коммитами `fix:` и покрыты тестами.
