"""
Mapping граф ДТ (ESADout_CU 5.28.0) → поля модели Declaration.
Точные теги — из ESADout_CU.xsd, CUESADCommonAggregateTypesCust.xsd.
GoodsItemBaseType — по стандарту 5.28.0 (проверится валидатором).
"""

# ─────────────────────────────────────────────────────────────
# ШАПКА ДТ (корень ESADout_CU)
# ─────────────────────────────────────────────────────────────
# Формат: "графа": ("тег", "поле_модели", "тип")
# Тип: "str" | "decimal" | "int" | "code" | "date" | "nested" | "skip"

HEADER_MAP = {
    # Гр. 1 — ИМ/ЭК + код процедуры
    "1a": ("CustomsProcedure",          "declaration_type",     "str"),
    "1b": ("CustomsModeCode",           "customs_mode_code",    "code"),
    "1c": ("ElectronicDocumentSign",    "electronic_sign",      "str"),
    # Гр. 7 — особенность декларирования
    "7":  ("DeclarationKind",           "reference_number",     "code"),
    # Гр. 11 — торгующая страна
    "11": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.TradeCountryCode",
                                            "trade_country",    "code"),
    # Гр. 12 — общая таможенная стоимость
    "12": ("ESADout_CUGoodsShipment.TotalCustCost",
                                            "total_customs_value", "decimal"),
    # Гр. 14 — декларант
    "14": ("ESADout_CUGoodsShipment.ESADout_CUDeclarant",
                                            "declarant_company", "subject"),
    # Гр. 15 — страна отправления
    "15": ("ESADout_CUGoodsShipment.ESADout_CUConsigment.DispatchCountryCode",
                                            "country_departure", "code"),
    # Гр. 17 — страна назначения
    "17": ("ESADout_CUGoodsShipment.ESADout_CUConsigment.DestinationCountryCode",
                                            "country_destination", "code"),
    # Гр. 19 — признак контейнеров
    "19": ("ESADout_CUGoodsShipment.ESADout_CUConsigment.ContainerIndicator",
                                            "containers",        "bool_str"),
    # Гр. 20 — условия поставки
    "20": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.CUESADDeliveryTerms.DeliveryTermsStringCode",
                                            "delivery_terms",    "code"),
    # Гр. 22 — валюта + сумма
    "22a": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.ContractCurrencyCode",
                                            "invoice_currency",  "code"),
    "22b": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.TotalInvoiceAmount",
                                            "invoice_amount",    "decimal"),
    # Гр. 23 — курс
    "23": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.ContractCurrencyRate",
                                            "currency_rate",     "decimal"),
    # Гр. 24 — характер сделки
    "24": ("ESADout_CUGoodsShipment.ESADout_CUMainContractTerms.DealNatureCode",
                                            "deal_character",    "code"),
    # Гр. 29 — таможенный орган въезда
    "29": ("ESADout_CUGoodsShipment.ESADout_CUConsigment.BorderCustomsOffice",
                                            "customs_office",    "code"),
    # Гр. 30 — местонахождение товаров
    "30": ("ESADout_CUGoodsShipment.ESADout_CUGoodsLocation.CustomsOffice",
                                            "goods_location",    "code"),
    # Гр. 54 — место и дата
    "54": ("FilledPerson.SigningDetails", "place_and_date",     "str"),
}

# ─────────────────────────────────────────────────────────────
# ТОВАРЫ (ESADout_CUGoods, наследует CUESADGoodsItemType + GoodsItemBaseType)
# ─────────────────────────────────────────────────────────────
GOODS_MAP = {
    "31": ("GoodsDescription",          "description",       "str"),
    "32": ("GoodsNumeric",              "item_number",       "int"),
    "33": ("GoodsTNVEDCode",            "tnved_code",        "str"),
    "34": ("OriginCountryCode",         "country_origin",    "code"),
    "35": ("GrossWeightQuantity",       "gross_weight",      "decimal"),
    "36": ("Preferencii.CustomsDuty",   "preferences",       "code"),
    "37": ("ESADCustomsProcedure.MainCustomsModeCode",
                                        "procedure",         "code"),
    "38": ("NetWeightQuantity",         "net_weight",        "decimal"),
    "39": ("ESADGoodsQuota",            "quota",             "str"),
    "40": ("ESADout_CUPrecedingDocument.DocumentModeCode",
                                        "prev_document",     "code"),
    "41": ("SupplementaryGoodsQuantity.MeasureUnitQualifierCode",
                                        "additional_unit",   "code"),
    # Гр. 42 — InvoicedCost + InvoicedCurrencyCode (НЕ CurrencyValueType!)
    "42": ("InvoicedCost",              "price",             "decimal"),
    "42cur": ("InvoicedCurrencyCode",   None,                "currency_code"),
    "43": ("CustomsCostCorrectMethod",  "mos_code",          "code"),
    # ── 45 и 46 — УБРАНЫ до выяснения точных тегов ──
    # "45": ("CustomsCost",             "customs_value",     "decimal"),
    # "46": ("StatCost",                "stat_value",        "decimal"),
}

# ─────────────────────────────────────────────────────────────
# ГР. 47 — платежи (CUCustomsPaymentCalculationType)
# ─────────────────────────────────────────────────────────────
PAYMENT_MAP = {
    "PaymentModeCode": "payment_code",       # код вида платежа
    "PaymentAmount":   "payment_amount",     # сумма
    "TaxBase":         "tax_base",           # основа начисления
    "Rate":            "rate",               # ставка
    "RateTypeCode":    "rate_type",          # "%" / "*" / "S"
}

# ─────────────────────────────────────────────────────────────
# ГР. 48 — отсрочка (CUDelayPaymentsType)
# ─────────────────────────────────────────────────────────────
DELAY_PAYMENT_MAP = {
    "PaymentModeCode": "payment_code",
    "EndDate":         "end_date",
}