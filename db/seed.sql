-- Идемпотентные справочные данные программы лояльности.
-- Не создаёт пользователей, покупки, заявки и контент: для локальной демонстрации
-- используйте manage.py seed_demo.

BEGIN;

INSERT INTO loyalty_level (name, min_spent, accrual_percent, discount_percent, color, benefits, "order")
VALUES
    ('Бронза', 0, 3, 0, '#b08d57', 'Базовое начисление баллов и доступ к каталогу наград.', 0),
    ('Серебро', 5000, 5, 3, '#8c9aa8', 'Повышенное начисление и скидка 3% на отдельные категории.', 1),
    ('Золото', 20000, 7, 5, '#c9a227', 'Максимальное начисление, скидка 5% и приоритетное обслуживание.', 2)
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_category (name, slug, "order")
VALUES
    ('Сувениры', 'souvenirs', 0),
    ('Одежда и аксессуары', 'clothes', 1),
    ('Канцелярия', 'stationery', 2),
    ('Учебная литература', 'books', 3),
    ('Подарочные сертификаты', 'gift-cards', 4)
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_rewardcategory (name, slug, "order")
VALUES
    ('Сертификаты', 'certificates', 0),
    ('Мерч', 'merch', 1),
    ('Привилегии', 'privileges', 2),
    ('Книги', 'books', 3)
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Сертификат 500 ₽', 'Скидка 500 ₽ на следующую покупку.', 500, 20, 'Действует 30 дней', true
FROM loyalty_rewardcategory WHERE slug = 'certificates'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Сертификат 1000 ₽', 'Скидка 1000 ₽ на покупку от 3000 ₽.', 1000, 12, 'Действует 30 дней', true
FROM loyalty_rewardcategory WHERE slug = 'certificates'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Сертификат 2000 ₽', 'Скидка 2000 ₽ на покупку от 6000 ₽.', 2000, 6, 'Действует 30 дней', true
FROM loyalty_rewardcategory WHERE slug = 'certificates'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Фирменная футболка', 'Хлопковая футболка с логотипом магазина.', 1500, 15, 'Размеры S–XXL', true
FROM loyalty_rewardcategory WHERE slug = 'merch'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Керамическая кружка', 'Кружка 350 мл с фирменным принтом.', 800, 25, 'Самовывоз', true
FROM loyalty_rewardcategory WHERE slug = 'merch'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Блокнот и ручка', 'Набор для записей в фирменной упаковке.', 400, 40, 'Самовывоз', true
FROM loyalty_rewardcategory WHERE slug = 'merch'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Бесплатная доставка', 'Доставка заказа по городу бесплатно.', 300, 100, 'Один заказ', true
FROM loyalty_rewardcategory WHERE slug = 'privileges'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Приоритетная примерка', 'Отдельная примерочная без очереди.', 700, 30, 'По записи', true
FROM loyalty_rewardcategory WHERE slug = 'privileges'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Книга из подборки', 'Любая книга из специальной подборки.', 1200, 10, 'Наличие уточняется', true
FROM loyalty_rewardcategory WHERE slug = 'books'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_reward (category_id, name, description, cost_points, stock, terms, is_active)
SELECT id, 'Скидка 10% на заказ', 'Скидка 10% на одну покупку.', 600, 50, 'Не суммируется с другими наградами', true
FROM loyalty_rewardcategory WHERE slug = 'privileges'
ON CONFLICT DO NOTHING;

INSERT INTO loyalty_storesettings (
    id, store_name, slogan, primary_color, phone, email, address, work_hours,
    welcome_bonus, birthday_bonus, max_spend_percent, points_ttl_days
)
VALUES (
    1, 'Фирменный магазин', 'Покупайте выгоднее — копите баллы', '#1f4e79',
    '+7 (495) 120-45-67', 'shop@example.com', 'Москва, ул. Примерная, д. 10',
    'Пн–Сб, 10:00–20:00', 200, 500, 50, 365
)
ON CONFLICT (id) DO NOTHING;

COMMIT;
