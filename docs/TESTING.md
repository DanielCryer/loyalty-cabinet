# Тестирование

Проверки делятся на четыре команды: системная проверка Django, модульные и функциональные тесты, смоук-обход страниц, нагрузочный прогон. Все команды выполняются из корня репозитория.

## Быстрый прогон

```powershell
cd D:\projects\loyalty-cabinet
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" manage.py check
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" manage.py test
& "C:\Users\Ximik\AppData\Local\Programs\Python\Python310\python.exe" scripts\smoke_check.py
```

`check` сообщает об отсутствии проблем, `test` выполняет 67 тестов, `smoke_check.py` проходит 41 адрес и ожидает 403 на `/manage/settings/` для менеджера.

## Структура тестов

| Файл | Область |
|------|---------|
|`test_services.py`|Баллы, уровни, заявки, CSV-импорт, фиксированная стоимость заявки|
|`test_views.py`|Публичные страницы, регистрация, кабинет, покупка, заявки, настройки|
|`test_access.py`|Аноним, 403 для чужих ролей, доступ администратора|
|`test_admin_pages.py`|Страницы администратора, поиск и пагинация журнала, рассылка по аудиториям, массовые действия Django admin|
|`test_exports.py`|XLSX и DOCX: MIME-тип и содержимое|
|`test_seed_demo.py`|Демо-заявки четырёх статусов и повторный запуск|
|`test_expire_points_command.py`, `test_accrue_birthdays_command.py`|`dry-run`, идемпотентность команд|
|`test_forms_registration.py`, `test_forms_purchase.py`|Валидация форм и дубликаты|
|`test_views_requests.py`, `test_views_bulk.py`, `test_views_import.py`|Сценарии кабинета и панели, массовые действия, импорт CSV|

Общие фикстуры находятся в `loyalty/tests/base.py`. Новые тесты бизнес-логики добавляются в `test_services.py` или отдельный модуль с наследованием от `LoyaltyTestCase`; тесты команд используют `call_command` и `StringIO`.

## Исправленные дефекты

Навигация на средних ширинах, неполный набор статусов в демо-данных, списание текущей цены награды вместо сохранённой и неверное число баллов в flash-сообщении исправлены отдельными коммитами `fix:` и покрыты тестами.
