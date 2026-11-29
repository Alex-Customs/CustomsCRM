# Установка и запуск

## Требования
- Python 3.14
- PostgreSQL (база `customs_crm`)

## Шаги

```bash
# 1. Клонировать репозиторий
git clone <url> CustomsCRM
cd CustomsCRM

# 2. Виртуальное окружение
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# 3. Зависимости
pip install -r requirements.txt

# 4. Настроить .env (DEBUG, DATABASE_URL и т.д.)

# 5. Миграции
python manage.py migrate

# 6. Суперпользователь
python manage.py createsuperuser

# 7. Запуск
python manage.py runserver