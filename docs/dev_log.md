# Дневник разработки

## 2026-11-01 — Начало разделения на приложения
- Создана папка docs/
- Создан CONTEXT.md с описанием проекта
- Начинаем с шага 1: выделение core (UserProfile, GlobalSettings, Child, WORK_TYPES)

(дополняется после каждого шага)

### Шаг 0: Подготовка
- Бэкап базы: `db_backup_before_split.sqlite3`
- Git-коммит `Initial commit`, тег `v1.0-pre-split`
- Экспорт данных: `full_backup.json` (если сделали)
- Созданы приложения: core, declarations, references, quizzes, hr, messaging