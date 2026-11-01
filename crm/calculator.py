# crm/calculator.py

class CustomsCalculator:
    def __init__(self):
        self.currency_rates = {
            "RUB": 1.0,
            "USD": 90.0,
            "EUR": 100.0,
            "CNY": 12.5
        }

    def calculate(self, tnved_code, customs_value, weight_kg=0.0, currency="RUB", duty_type="ad_valorem", duty_rate=0.0, vat_rate=0.22):
        """Возвращает словарь с расчётами."""
        result = {
            "customs_value_rub": 0.0,
            "duty": 0.0,
            "vat": 0.0,
            "customs_fee": 0.0,
            "total_payments": 0.0,
        }

        # 1. Перевод в рубли
        rate = self.currency_rates.get(currency, 1.0)
        ts_rub = customs_value * rate
        result["customs_value_rub"] = round(ts_rub, 2)

        # 2. Пошлина
        duty = 0.0
        if duty_type == "ad_valorem":
            duty = ts_rub * duty_rate
        elif duty_type == "specific":
            eur_rate = self.currency_rates.get("EUR", 100.0)
            duty = weight_kg * duty_rate * eur_rate
        
        result["duty"] = round(duty, 2)

        # 3. НДС
        vat_base = ts_rub + result["duty"]
        vat = vat_base * vat_rate
        result["vat"] = round(vat, 2)

        # 4. Таможенный сбор (упрощенная шкала)
        if ts_rub <= 200000: fee = 1231
        elif ts_rub <= 450000: fee = 2462
        elif ts_rub <= 1200000: fee = 4924
        elif ts_rub <= 2700000: fee = 13541
        elif ts_rub <= 4200000: fee = 18465
        elif ts_rub <= 5500000: fee = 21344
        elif ts_rub <= 10000000: fee = 49240
        else: fee = 73860
        
        result["customs_fee"] = float(fee)

        # 5. Итого
        result["total_payments"] = round(result["duty"] + result["vat"] + result["customs_fee"], 2)

        return result