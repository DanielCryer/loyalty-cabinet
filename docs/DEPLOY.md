# Развёртывание

Сайт развёрнут на бесплатном хостинге Alwaysdata: <https://loyaltycabinet.alwaysdata.net/>. Документ описывает фактическую конфигурацию, повторное развёртывание и альтернативы для Docker и Render.

## Архитектура запуска

Браузер → Apache и TLS Alwaysdata → uWSGI (сайт типа Python WSGI) → Django → PostgreSQL 17. Статику отдаёт WhiteNoise из `staticfiles/`, загруженные файлы из `media/` — Django при `DEBUG=0`. Выгрузки XLSX и DOCX формируются на сервере и отдаются как вложения, не сохраняясь на диске.

## Переменные окружения

| Переменная | Назначение | Пример |
|------------|------------|--------|
| `DJANGO_SECRET_KEY` | Секретный ключ Django | уникальное случайное значение |
| `DJANGO_DEBUG` | Режим отладки, в production `0` | `0` |
| `DJANGO_ALLOWED_HOSTS` | Разрешённые хосты | `loyaltycabinet.alwaysdata.net` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Доверенные источники CSRF | `https://loyaltycabinet.alwaysdata.net` |
| `DATABASE_URL` | Подключение к PostgreSQL | `postgres://user:password@postgresql-account.alwaysdata.net:5432/account_loyalty` |

Шаблон — `.env.example`. Файл `.env` в репозиторий не попадает. Без `DATABASE_URL` приложение работает на SQLite из корня проекта.

## Alwaysdata

1. В панели **Databases → PostgreSQL** создать базу с именем `<аккаунт>_loyalty` и локалью `ru_RU.UTF-8`, права full.
2. В **Databases → PostgreSQL → Users** создать отдельного пользователя приложения с паролем и полными правами на базу. Не использовать пароль основной учётной записи.
3. Подключиться по SSH и клонировать публичный репозиторий:

   ```sh
   git clone https://github.com/DanielCryer/loyalty-cabinet.git ~/loyalty-cabinet
   python -m venv ~/.venvs/loyalty
   ~/.venvs/loyalty/bin/pip install -r ~/loyalty-cabinet/requirements.txt
   ```

4. Создать `~/loyalty-cabinet/.env` с переменными из таблицы и выставить `chmod 600`.
5. В **Web → Sites** переключить тип сайта на **Python WSGI** и указать пути относительно домашнего каталога:
   - Application path: `loyalty-cabinet/deploy/alwaysdata_wsgi.py`;
   - Working directory: `loyalty-cabinet`;
   - Virtualenv directory: `.venvs/loyalty`;
   - Python version: `3.14`;
   - Environment: те же переменные, что в `.env`;
   - Force SSL: включено.
6. Собрать статику, применить миграции и загрузить демо-данные:

   ```sh
   cd ~/loyalty-cabinet
   ~/.venvs/loyalty/bin/python manage.py collectstatic --noinput
   ~/.venvs/loyalty/bin/python manage.py migrate --noinput
   ~/.venvs/loyalty/bin/python manage.py seed_demo
   ```

7. Проверить сайт: главная по HTTPS, вход под тремя ролями, `/manage/settings/` для менеджера отдаёт 403, загрузка аватара и изображения награды открывается, XLSX и DOCX скачиваются.
8. Смоук-проверка на сервере использует тестовый клиент Django и боевую базу:

   ```sh
   DJANGO_ALLOWED_HOSTS=loyaltycabinet.alwaysdata.net,testserver \
     ~/.venvs/loyalty/bin/python scripts/smoke_check.py
   ```

Логи uWSGI — `~/admin/logs/uwsgi/<id-сайта>.log`; идентификатор сайта виден в **Web → Sites**.

## Проверенные значения

- Python 3.14.10, Django 5.2.20, PostgreSQL 17.12.
- 22 миграции применяются без ошибок; в базе 25 таблиц, включая служебные Django.
- Смоук: 40 адресов, 0 провалов.
- `manage.py check --deploy` даёт одно предупреждение W008: HTTPS-редирект выполняет Alwaysdata (Force SSL), а не Django.
- Полный `manage.py test` на сервере не запускается: пользователю базы не выдано право `CREATEDB`. Набор из 129 тестов выполняется на SQLite.

## Docker

```powershell
docker build -t loyalty-cabinet .
docker run --rm -p 8000:8000 --env-file .env loyalty-cabinet
```

Образ собирает статику и при старте применяет миграции, затем запускает Gunicorn с `gunicorn.conf.py`.

## Render

`render.yaml` описывает веб-сервис `loyalty-cabinet` и базу `loyalty-db` свободного плана. `Procfile` содержит команды `web` и `release` для платформ без Docker. Это резервный путь; основной хостинг — Alwaysdata.

## Ограничения

- Free-тариф Alwaysdata: 1 ГБ диска и 256 МБ RAM; запас небольшой, виртуальное окружение и статика помещаются, но кэши и лишние файлы нужно чистить.
- Загруженные файлы отдаёт Python-процесс; при росте нагрузки нужен статический сервер или object storage.
- Демонстрационные учётные записи публичны (D29); production-секреты с ними не связаны.
- SQLite непригодна для параллельной записи в production; целевая СУБД — PostgreSQL.
