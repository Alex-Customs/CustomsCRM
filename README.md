# CustomsCRM

CRM/ERP для таможенного брокера: сделки, задачи, документы, декларации,
справочники, тесты, зарплаты, счета и коммуникации.

## 📚 Документация

Вся документация — в папке [`docs/`](docs/):

| Документ | О чём |
|----------|-------|
| [CONTEXT.md](docs/CONTEXT.md) | Что это, стек, архитектура, статус модулей, известные проблемы |
| [SETUP.md](docs/SETUP.md) | Установка, запуск, переменные окружения |
| [DEVELOPMENT.md](docs/DEVELOPMENT.md) | Стиль кода, Git Flow, формат коммитов |
| [CHANGELOG.md](docs/CHANGELOG.md) | История версий (Keep a Changelog) |
| [dev_log.md](docs/dev_log.md) | Хронологический дневник разработки |
| [NEXT_STEPS.md](docs/NEXT_STEPS.md) | Roadmap и техдолг |

## 🚀 Быстрый старт

```bash
git clone <url> CustomsCRM
cd CustomsCRM
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac
pip install -r requirements.txt
cp .env.example .env           # заполнить переменные (см. docs/SETUP.md)
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver