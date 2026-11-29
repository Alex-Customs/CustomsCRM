# Changelog

Формат: [Keep a Changelog](https://keepachangelog.com/ru/1.0.0/).
Версионирование: [Semantic Versioning](https://semver.org/lang/ru/).

## [Unreleased]

### Added
- Аналитика по сделкам: воронка продаж и эффективность сотрудников (`/analytics/deals/`).
- Фильтры периода на странице аналитики (месяц / квартал / год / кастом).
- График Chart.js с двумя осями (количество и сумма).
- Таблица эффективности сотрудников.
- Универсальный `Coalesce` с `output_field=DecimalField`.

### Fixed
- `NameError: DealStage` → переход на `Deal.stage_ref`.
- `FieldError: mixed types DecimalField, IntegerField` → явный `output_field`.

## [0.10.0] - 2026-11-12

### Added
- Дашборд с графиками и статистикой.
- Канбан-доска сделок с drag-and-drop.
- Модуль тестирования сотрудников.
- Внутренние чаты и внешние сообщения.
- Реестр договоров брокеров и счета.
- Чек-листы документов, самопроверка ДТ.