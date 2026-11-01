from django.conf import settings
import requests

def get_company_by_inn(inn):
    API_KEY = settings.DADATA_API_KEY
    if not API_KEY:
        print("ОШИБКА: DADATA_API_KEY не задан в .env")
        return None

    url = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Token {API_KEY}"
    }
    data = {"query": inn}

    try:
        response = requests.post(url, json=data, headers=headers, timeout=10)
        response.raise_for_status()
        result = response.json()
        if result.get("suggestions"):
            company = result["suggestions"][0]["data"]
            return {
                "name": result["suggestions"][0]["value"],
                "inn": company.get("inn"),
                "kpp": company.get("kpp"),
                "ogrn": company.get("ogrn"),
                "address": company.get("address", {}).get("value"),
            }
    except Exception as e:
        print(f"Ошибка при запросе к DaData: {e}")
        return None