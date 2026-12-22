"""Загрузка официальных курсов ЦБ РФ.

    python manage.py update_currency_rates --days=30
    python manage.py update_currency_rates --date=2026-12-21

Используется для автоподстановки курса в графу 23 ДТ.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import requests
from django.core.management.base import BaseCommand, CommandError
from lxml import etree

from declarations.models import CurrencyRate

CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def _decimal(value: str) -> Decimal:
    return Decimal((value or "0").replace(",", ".").replace(" ", ""))


def fetch_day(day: date) -> list[CurrencyRate]:
    response = requests.get(
        CBR_URL, params={"date_req": day.strftime("%d/%m/%Y")}, timeout=20
    )
    response.raise_for_status()
    root = etree.fromstring(response.content)
    result = []
    for node in root.findall("Valute"):
        code = (node.findtext("CharCode") or "").strip().upper()
        num_code = (node.findtext("NumCode") or "").strip()
        try:
            nominal = int(node.findtext("Nominal") or 1)
            value = _decimal(node.findtext("Value") or "0")
            vunit = _decimal(node.findtext("VunitRate") or "0")
        except (ValueError, InvalidOperation):
            continue
        rate = vunit or (value / nominal if nominal else value)
        if not code or rate <= 0:
            continue
        result.append(CurrencyRate(
            code=code, num_code=num_code, nominal=nominal,
            date=day, rate=rate, source='cbr',
        ))
    return result


class Command(BaseCommand):
    help = "Обновляет курсы валют ЦБ РФ в БД"

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Дата в формате YYYY-MM-DD")
        parser.add_argument(
            "--days", type=int, default=30,
            help="Сколько последних дней загрузить (по умолчанию 30)"
        )

    def handle(self, *args, **options):
        if options.get("date"):
            try:
                days = [date.fromisoformat(options["date"])]
            except ValueError as exc:
                raise CommandError(f"Неверная дата: {exc}")
        else:
            count = max(1, options["days"])
            today = date.today()
            days = [today - timedelta(days=i) for i in range(count)]

        created = 0
        for day in days:
            try:
                rows = fetch_day(day)
            except Exception as exc:
                self.stderr.write(f"{day}: ошибка загрузки — {exc}")
                continue
            # Курс на прошедшую дату не меняется — конфликтующие строки
            # просто пропускаем.
            CurrencyRate.objects.bulk_create(rows, ignore_conflicts=True)
            created += len(rows)
            self.stdout.write(f"{day}: {len(rows)} валют")

        self.stdout.write(self.style.SUCCESS(f"Обработано записей: {created}"))
