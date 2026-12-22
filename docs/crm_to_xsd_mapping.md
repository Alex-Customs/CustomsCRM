# Маппинг моделей CustomsCRM → XSD ESADout_CU 5.28.0

> Назначение: для каждого поля модели CRM указать, в какой XPath XSD оно попадает,
> и какие поля нужно добавить/изменить, чтобы ДТ была валидной.
>
> Обозначения: ✅ — поле есть в CRM; ⚠️ — есть, но требует преобразования;
> ❌ — поля нет, нужно добавить (миграция); 🔀 — поле есть, но в XSD это несколько элементов.

## 0. Общая схема преобразования
declarations.Declaration
├─ deal (FK → crm.Deal) ──────────────► ESADout_CUGoodsShipment/ESADout_CUMainContractTerms
│ (гр. 11, 20, 22, 23, 24)
├─ sender (FK → crm.Company) ─────────► ESADout_CUConsignor (гр. 2)
├─ receiver (FK → crm.Company) ───────► ESADout_CUConsignee (гр. 8)
├─ fin_responsible (FK → crm.Company) ► ESADout_CUFinancialAdjustingResponsiblePerson (гр. 9)
├─ declarant_company (FK → crm.Company) ► ESADout_CUDeclarant (гр. 14)
├─ items (1..∞) ──────────────────────► ESADout_CUGoods (гр. 31–47)
├─ documents (0..∞) ──────────────────► ESADout_CUPresentedDocument (гр. 44)
└─ (прочие поля) ─────────────────────► шапка ESADout_CU / ESADout_CUConsigment

crm.Company ──────────────────────────► OrganizationBaseType + RFOrganizationFeatures
crm.Broker ───────────────────────────► CUESADCustomsRepresentative
crm.Deal ─────────────────────────────► ESADout_CUMainContractTerms + ESADout_CUConsigment
crm.Document / DocumentChecklistItem ─► ESADout_CUPresentedDocument (гр. 44)


## 1. `declarations.Declaration` → шапка `ESADout_CU`

### 1.1. Идентификация и шапка

| Поле CRM | XPath в ESADout_CU | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `id` | `cat_ru:DocumentID` | `DocumentIDType` (1..36) | ✅ | UUID, генерировать при создании |
| `index` | `GTDNumber` (вне ESADout_CU, в ED_Container) | `GTDIDType` (1..7) | ⚠️ | `index` = `{deal.index}-ДТ`, а `GTDNumber` — только рег. номер (до 7 цифр). Нужно отдельное поле `gtd_number` |
| `created_at` / `updated_at` | `EECEDocHeaderAddInfo/EDocDateTime` | `DateTimeCustType` | ⚠️ | Формат `YYYY-MM-DDThh:mm:ss` |
| — | `EECEDocHeaderAddInfo/EDocCode` | `EDocCodeType` | ❌ | Всегда `R.036` для ДТ |
| — | `EECEDocHeaderAddInfo/LanguageCode` | `LanguageCodeType` | ❌ | Всегда `RU` |
| — | `EECEDocHeaderAddInfo/SourceCountryCode` | `CountryA2CodeType` | ❌ | Всегда `RU` |
| — | `EECEDocHeaderAddInfo/DestinationCountryCode` | `CountryA2CodeType` | ❌ | Всегда `RU` |
| — | `ElectronicDocumentSign` | `Code2Type` | ❌ | Всегда `ЭД` |

### 1.2. Графа 1 (декларация)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `declaration_type` | 🔀 **разбить на 3 элемента** | — | ⚠️ | `"ЭК 10 ЭД"` → `CustomsProcedure=ЭК`, `CustomsModeCode=10`, `ElectronicDocumentSign=ЭД`. **Лучше хранить как 3 отдельных поля** |
| `declaration_type` (часть 1) | `CustomsProcedure` | `CUCustomsProcedureType` | ⚠️ | `ИМ` / `ЭК` |
| `declaration_type` (часть 2) | `CustomsModeCode` | `CustomsModeCodeType` | ⚠️ | 2 симв., напр. `10` |
| `declaration_type` (часть 3) | `ElectronicDocumentSign` | `Code2Type` | ⚠️ | `ЭД` |
| `reference_number` | `DeclarationKind` | `CustomsDeclarationKindType` | ❌ | **Не путать**: `reference_number` — это гр. 7 «Справочный номер», а `DeclarationKind` — «Код особенности декларирования». Нужно отдельное поле `declaration_kind` |
| — | `DocUsageCode` | `CodeVariable3Type` | ❌ | `СД` (если ДТ используется как таможенная декларация) |
| — | `SubsoilSign` | `LetterIndicatorType` | ❌ | Для РК, обычно не заполняется |
| — | `RegNumberDoc` | `DocumentNumberType` | ❌ | Для РБ, обычно не заполняется |

### 1.3. Графа 3–7 (общие сведения)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `forms_count` | `ESADout_CUGoodsShipment/catESAD_cu:TotalSheetNumber` | `Count3Type` | ⚠️ | `forms_count` — это «Формы (гр. 3)» = количество листов. В XSD `TotalSheetNumber` — «Количество листов». Семантически совпадает, но в CRM `forms_count` — строка `"1"`, нужен `int` |
| `total_goods` | `.../TotalGoodsNumber` | `Count3Type` | ⚠️ | Авто из `items.count()`. В CRM `PositiveIntegerField`, но в XSD `Count3Type` (1..3 цифры, ≥ 0) — ок |
| `total_places` | `.../TotalPackageNumber` | `PakageNumberType` | ⚠️ | Сумма `packaging_quantity` по товарам. В CRM `PositiveIntegerField`, в XSD `PakageNumberType` (до 8 цифр, ≥ 0) — ок |
| `total_customs_value` | `.../TotalCustCost` | `AmountType` | ⚠️ | Авто из `items.sum(customs_value)`. В CRM `DecimalField(15, 2)`, в XSD `AmountType` (20 цифр, 2 знака) — ок |
| — | `.../CustCostCurrencyCode` | `CurrencyA3CodeType` | ❌ | `RUB` |
| — | `.../OriginCountryName` | `CountryNameType` | ❌ | Если все товары из одной страны — можно взять из `items[0].country_origin` |
| — | `.../OriginCountryCode` | `CountryA2CodeType` | ❌ | То же |
| `departure_spec` | — | — | ⚠️ | В XSD нет прямого аналога `departure_spec` (гр. 4 «Отгр. спец.»). Ближайшее — `SpecificationNumber`/`SpecificationListNumber`, но это про спецификации, не про «Отгр. спец.». **Нужно уточнить, что такое `departure_spec`** |
| `reference_number` | — | — | ⚠️ | В XSD нет прямого аналога гр. 7 «Справочный номер» (он есть в `DeclarationKind`? — нет). **Проверить, куда идёт `reference_number`** |

### 1.4. Графа 8–9 (получатель, фин. урегулирование)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `receiver` | `ESADout_CUGoodsShipment/ESADout_CUConsignee` | `RUDECLcat:GoodsShipmentSubjectDetailsType` | ✅ | FK → `crm.Company` |
| `fin_responsible` | `.../ESADout_CUFinancialAdjustingResponsiblePerson` | `ESADout_CUFinancialAdjustingResponsiblePersonType` | ✅ | FK → `crm.Company` |
| — | `.../DeclarantEqualFlag` | `IndicatorType` | ❌ | `1`, если фин. ответственный = декларант (гр. 9 = гр. 14) |

### 1.5. Графа 11 (торгующая страна)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `trade_country` | `ESADout_CUGoodsShipment/ESADout_CUMainContractTerms/catESAD_cu:TradeCountryCode` | `CountryA2CodeType` | ⚠️ | В CRM — строка `"ПОЛЬША"` (название), в XSD — код `PL`. **Нужно хранить код (ISO alpha-2)**, а не название |

### 1.6. Графа 14 (декларант)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `declarant_company` | `ESADout_CUGoodsShipment/ESADout_CUDeclarant` | `RUDECLcat:AEODeclarantDetailsType` | ✅ | FK → `crm.Company` |
| `declarant_info` | — | — | ⚠️ | Текстовая строка — дублирует `declarant_company`. В XSD нет аналога. **Либо убрать, либо использовать как fallback, если `declarant_company` не заполнен** |
| `declarant` (FK → User) | `FilledPerson` | `RUDECLcat:SignatoryPersonDetailsType` | ⚠️ | `User` → `PersonSurname`/`PersonName`/`PersonMiddleName`/`PersonPost`/`IdentityCard`/`SigningDetails`. Нужно профилирование `UserProfile` |

### 1.7. Графа 15–17 (страны)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `country_departure` | `.../ESADout_CUConsigment/catESAD_cu:DispatchCountryCode` | `CountryA2CodeType` | ⚠️ | В CRM — название, в XSD — код. **Хранить код** |
| `country_destination` | `.../catESAD_cu:DestinationCountryCode` | `CountryA2CodeType` | ⚠️ | То же |
| `country_origin` | `.../catESAD_cu:OriginCountryCode` | `CountryA2CodeType` | ⚠️ | То же. В XSD есть на уровне `ESADout_CUGoodsShipment` и на уровне `ESADout_CUGoods` |
| — | `.../catESAD_cu:DispatchCountryName` | `CountryNameType` | ❌ | Можно заполнять из справочника по коду |
| — | `.../catESAD_cu:DestinationCountryName` | `CountryNameType` | ❌ | То же |

### 1.8. Графа 18, 21 (транспорт)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `transport_at_departure` | 🔀 `.../ESADout_CUConsigment/ESADout_CUDepartureArrivalTransport` | `ESADout_CUDepartureArrivalTransportType` | ⚠️ | В CRM — строка `"С329ОА67"`, в XSD — сложный блок: `TransportModeCode`, `TransportNationalityCode`, `TransportMeansQuantity`, `RUTransportMeans/TransportIdentifier` + `TransportMeansNationalityCode` + `ActiveTransportIdentifier`. **Нужно разбить на поля** |
| `transport_at_border` | 🔀 `.../ESADout_CUConsigment/ESADout_CUBorderTransport` | `ESADout_CUBorderTransportType` | ⚠️ | То же |
| — | `.../ESADout_CUConsigment/ContainerIndicator` | `IndicatorType` | ⚠️ | `containers` — текст, нужно `bool` (`1`/`0`) |
| `containers` | `.../ContainerIndicator` + `ESADContainer` | `IndicatorType` / `ESADContainerType` | ⚠️ | Если `containers` — список номеров, то `ContainerIndicator=1`, а сами номера — в `ESADContainer/ContainerNumber`. **Нужно разбить** |
| `transport_mode_border` | `.../ESADout_CUBorderTransport/cat_ru:TransportModeCode` | `TransportModeCodeType` | ⚠️ | В CRM — строка `"31"` или `"Авто"`. Нужно `2`-значный код |
| `transport_mode_inside` | `.../ESADout_CUDepartureArrivalTransport/cat_ru:TransportModeCode` | `TransportModeCodeType` | ⚠️ | То же |

### 1.9. Графа 19 (контейнеры)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `containers` | `.../ESADout_CUConsigment/ContainerIndicator` | `IndicatorType` | ⚠️ | `1`, если есть контейнеры |
| `containers` (номера) | `.../ESADout_CUGoods/ESADContainer/ContainerNumber/ContainerIdentificaror` | `ContainerIdentityType` | ⚠️ | Если `containers` — список номеров, разбить по строкам и заполнить `ESADContainer` |

### 1.10. Графа 20 (условия поставки)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `delivery_terms` | `ESADout_CUGoodsShipment/ESADout_CUMainContractTerms/catESAD_cu:CUESADDeliveryTerms/cat_ru:DeliveryTermsStringCode` | `IncotermsDeliveryStringCodeType` | ⚠️ | В CRM — строка `"FCA"`, в XSD — 3 буквы. Ок, если в CRM уже код. Если `"FCA Саратов"` — разбить |
| — | `.../CUESADDeliveryTerms/cat_ru:DeliveryPlace` | `Text50Type` | ❌ | Нас. пункт / место передачи товара. Можно добавить `delivery_place` |
| — | `.../CUESADDeliveryTerms/cat_ru:DeliveryTermsRBCode` | `Code2Type` | ❌ | Для РБ, обычно не заполняется |

### 1.11. Графа 22–24 (валюта, курс, сделка)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `invoice_currency` | `.../ESADout_CUMainContractTerms/catESAD_cu:ContractCurrencyCode` | `CurrencyA3CodeType` | ✅ | `USD` → ок, но в XSD `EUR`/`RUB`/`USD` — 3 буквы |
| `invoice_amount` | `.../catESAD_cu:TotalInvoiceAmount` | `AmountType` | ✅ | — |
| `currency_rate` | `.../catESAD_cu:ContractCurrencyRate` | `CurrencyRateType` | ✅ | — |
| `deal_character` | 🔀 `.../catESAD_cu:DealFeatureCode` + `DealNatureCode` | `Code2Type` / `DealNatureCodeType` | ⚠️ | В CRM — строка `"010"`, в XSD — `DealFeatureCode` (2 симв.) + `DealNatureCode` (3 симв.). **Нужно разбить** |
| — | `.../catESAD_cu:CurrencyQuantity` | `Count6Type` | ❌ | Обычно `1` |
| — | `.../catESAD_cu:TotalAmount` | `AmountType` | ❌ | Для несобранного/разобранного товара |
| — | `.../catESAD_cu:RBCountryCode` | `Code3Type` | ❌ | Для РБ |

### 1.12. Графа 25–26 (вид транспорта)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `transport_mode_border` | `.../ESADout_CUBorderTransport/cat_ru:TransportModeCode` | `TransportModeCodeType` | ⚠️ | См. 1.8 |
| `transport_mode_inside` | `.../ESADout_CUDepartureArrivalTransport/cat_ru:TransportModeCode` | `TransportModeCodeType` | ⚠️ | См. 1.8 |

### 1.13. Графа 29–30 (таможенный орган, местонахождение)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `customs_office` | `.../ESADout_CUConsigment/catESAD_cu:BorderCustomsOffice` | `cat_ru:CUCustomsType` | ⚠️ | В CRM — строка, в XSD — `Code` (2/5/8 цифр) + `OfficeName`. **Нужно хранить код** |
| `goods_location` | `ESADout_CUGoodsShipment/ESADout_CUGoodsLocation` | `ESADout_CUGoodsLocationType` | ⚠️ | Сложный блок: `InformationTypeCode`, `CustomsOffice`, `CustomsCountryCode` (обяз.), `Address`, `GoodsLocationPlace`, `GoodsLocationWarehouse`, `Transport` |
| — | `.../ESADout_CUGoodsLocation/InformationTypeCode` | `Code2Type` | ❌ | Код места нахождения (99 — иное) |
| — | `.../ESADout_CUGoodsLocation/CustomsOffice` | `CustomsCodeType` | ❌ | Код таможенного органа |
| — | `.../ESADout_CUGoodsLocation/CustomsCountryCode` | `CountryA2CodeType` | ❌ | **Обязательное поле**, `RU` |

### 1.14. Графа 54 (место и дата)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `place_and_date` | `FilledPerson/RUDECLcat:SigningDetails/RUScat_ru:SigningDate` | `DateTimeCustType` | ⚠️ | `place_and_date` — строка `"Москва, 01.12.2026"`. В XSD — `SigningDate` (`YYYY-MM-DDThh:mm:ss`) + `PersonPost`/`PersonSurname`/... **Нужно разбить** |
| — | `FilledPerson/RUDECLcat:SigningDetails/cat_ru:PersonSurname` | `NameType` | ❌ | Из `User` |
| — | `.../PersonName` | `NameType` | ❌ | Из `User` |
| — | `.../PersonMiddleName` | `NameType` | ❌ | Из `User` |
| — | `.../PersonPost` | `PostType` | ❌ | Из `UserProfile` |
| — | `.../RUScat_ru:CommunicationDetails/cat_ru:Phone` | `PhoneNumberType` | ❌ | Из `UserProfile` |
| — | `FilledPerson/RUDECLcat:SignatoryPersonIdentityDetails` | `RUDECLcat:SignatoryPersonIdentityDetailsType` | ❌ | Паспортные данные физлица (`RUIdentityCardType`) |
| — | `FilledPerson/RUDECLcat:PowerOfAttorneyDetails` | `RUDECLcat:PowerOfAttorneyDetailsType` | ❌ | Доверенность (если декларант — не руководитель) |

### 1.15. Графа C, D (служебные отметки)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `service_notes` | `ESADCommonOfficialMarkType` (в `ESADout_CU`? — нет, это отдельный тип) | — | ⚠️ | В `ESADout_CU.xsd` нет `ESADCommonOfficialMarkType`. Служебные отметки — это внутренний формат, не для генерации ДТ. **Оставить в CRM, не мапить** |
| `completion_info` | — | — | ⚠️ | То же |

## 2. `declarations.DeclarationItem` → товар `ESADout_CUGoods`

| Поле CRM | XPath в `ESADout_CUGoods` | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `item_number` | `catESAD_cu:GoodsNumeric` | `Count3Type` | ✅ | 1..999 |
| `description` | `catESAD_cu:GoodsDescription` | `FreeText250Type` (0..4) | ✅ | Гр. 31. Если описание длинное — разбить на несколько `GoodsDescription` (до 4) |
| `tnved_code` | `catESAD_cu:GoodsTNVEDCode` | `CUGoodsNomenclatuerCodeType` | ✅ | 4/6/8/10 цифр |
| `country_origin` | `catESAD_cu:OriginCountryCode` | `CountryA2CodeType` | ⚠️ | В CRM — `"РОССИЯ"` или `"RU"`. Нужно `RU` |
| `gross_weight` | `catESAD_cu:GrossWeightQuantity` | `QuantityBasisType` | ✅ | 24 цифры, 6 знаков. В CRM `DecimalField(12, 3)` — ок |
| `net_weight` | `catESAD_cu:NetWeightQuantity` | `QuantityBasisType` | ✅ | То же |
| `preferences` | `catESAD_cu:Preferencii` | `CUPreferenciiType` | ⚠️ | В CRM — строка `"ОО"`, в XSD — 4 поля: `CustomsTax` (2), `CustomsDuty` (2), `Excise` (1), `Rate` (2). **Нужно разбить** |
| `procedure` | 🔀 `ESADCustomsProcedure` | `ESADCustomsProcedureType` | ⚠️ | В CRM — строка `"10 00 000"`, в XSD — `MainCustomsModeCode`, `PrecedingCustomsModeCode`, `GoodsTransferFeature`. **Нужно разбить** |
| `quota` | `ESADGoodsQuota` | `ESADGoodsQuotaType` | ⚠️ | В CRM — строка `"100"`, в XSD — `ESADProductQuantityQuota` + `ESADCurrencyQuota`. **Нужно разбить** |
| `prev_document` | `ESADout_CUPrecedingDocument` | `CUPrecedingDocumentType` | ⚠️ | В CRM — строка, в XSD — сложный блок: `LineNumber`, `PrecedingDocumentCustomsCode`, `PrecedingDocumentDate`, `PrecedingDocumentNumber`, `PrecedingDocumentGoodsNumeric`, `CustomsCost`, `NetWeight`, `SupplementaryGoodsQuantity` (0..2) |
| `additional_unit` | `SupplementaryGoodsQuantity` | `cat_ru:SupplementaryQuantityType` | ⚠️ | В CRM — строка `"КГ"`, в XSD — `GoodsQuantity` + `MeasureUnitQualifierCode` + `MeasureUnitQualifierName`. **Нужно разбить** |
| `price` | `catESAD_cu:InvoicedCost` | `AmountType` | ✅ | Гр. 42 |
| `mos_code` | `catESAD_cu:CustomsCostCorrectMethod` | `CustomsCostAppraiseMethodType` | ⚠️ | В CRM — строка `"1"`, в XSD — 1 симв. Ок, если `"1"` |
| `customs_value` | `catESAD_cu:CustomsCost` | `AmountType` | ✅ | Гр. 45 |
| `stat_value` | `catESAD_cu:StatisticalCost` | `AmountType` | ✅ | Гр. 46 |
| `quantity` | `SupplementaryGoodsQuantity/catESAD_cu:GoodsQuantity` | `QuantityBasisType` | ⚠️ | См. `additional_unit` |
| `unit` | `SupplementaryGoodsQuantity/MeasureUnitQualifierCode` | `CodeVariable4Type` | ⚠️ | В CRM — `"КГ"`, в XSD — код `166`. **Нужно хранить код** |
| — | `catESAD_cu:GoodFeatures` | `Code3Type` | ❌ | МПО/ЭКГ, обычно пусто |
| — | `catESAD_cu:IntellectPropertySign` | `LetterIndicatorType` | ❌ | `N` (нет) / `Y` (да) |
| — | `catESAD_cu:AdditionalSheetCount` | `SheetNumberType` | ❌ | `1` |
| — | `catESAD_cu:GoodsClassificationCode` | `LetterIndicatorType` | ❌ | `О` / `С` |
| — | `catESAD_cu:AdditionalSign` | `LetterIndicatorType` | ❌ | `С` (нетарифное регулирование) |
| — | `catESAD_cu:GoodsTraceabilityCode` | `LetterIndicatorType` | ❌ | `П` (прослеживаемость) |
| — | `catESAD_cu:CIMSign` | `LetterIndicatorType` | ❌ | `М` (маркировка) |
| — | `ESADGoodsPackaging` | `ESADGoodsPackagingType` | ❌ | Грузовые места: `PakageQuantity`, `PakageTypeCode`, `PackagePalleteInformation` |
| — | `GoodsGroupDescription` | `GoodsGroupDescriptionType` | ❌ | Группа товаров (гр. 31): `GoodsDescription` (1..∞), `GoodsGroupInformation` (0..∞) — `Manufacturer`, `ManufacturerINN`, `ManufacturerKPP`, `ManufacturerOKATO`, `GoodsStandard`, `GoodsMark`, `GoodsModel`, `GoodsMarking`, `GoodsSort`, `GoodsGroupQuantity`, `ArticleWeight`, `InvoicedCost`, `DrugStartingMaterialDetails` |
| — | `ESADout_CUCustomsPaymentCalculation` | `CUCustomsPaymentCalculationType` | ❌ | Гр. 47: `PaymentModeCode`, `PaymentAmount`, `TaxBase`, `Rate`, `RateTypeCode`, `RateCurrencyCode`, `RateUseDate`, `PaymentCode` |
| — | `LanguageGoods` | `LanguageCodeType` | ❌ | `RU` |
| — | `MilitaryProducts` | `IndicatorType` | ❌ | Для продукции военного назначения |
| — | `CurrencyCode` | `CurrencyA3CodeType` | ❌ | Для ТД |
| — | `ESADout_CUPresentedDocument` | `CUPresentedDocumentsType` | ❌ | Гр. 44 (если документ привязан к товару — через `related_item`) |
| — | `ESADContainer` | `ESADContainerType` | ❌ | Контейнеры (если есть) |

## 3. `declarations.DeclarationDocument` → гр. 44

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `doc_code` | `ESADout_CUPresentedDocument/ESADout_CUPresentedDocument/catESAD_cu:PresentedDocumentModeCode` | `CustomsDocumentCodeType` | ⚠️ | В CRM — `"01207"`, в XSD — 5 симв. Ок |
| `name` | `.../cat_ru:PrDocumentName` | `DocumentNameType` | ✅ | — |
| `number` | `.../cat_ru:PrDocumentNumber` | `DocumentNumberType` | ✅ | — |
| `date` | `.../cat_ru:PrDocumentDate` | `DateCustType` | ✅ | — |
| `related_item` | (если `related_item` задан) → в `ESADout_CUGoods/ESADout_CUPresentedDocument`, иначе → в `ESADout_CUGoodsShipment/ESADout_CUGoods/ESADout_CUPresentedDocument` (на уровне партии) | — | ⚠️ | В XSD документы гр. 44 могут быть на уровне товара (`ESADout_CUGoods/ESADout_CUPresentedDocument`) или на уровне партии (`ESADout_CUGoodsShipment/ESADout_CUGoods/ESADout_CUPresentedDocument` — нет, только на уровне товара). **Уточнить** |
| — | `.../catESAD_cu:RecordID` | `DocumentIDType` | ❌ | UUID записи (для РФ) |
| — | `.../RUDECLcat:DocumentPresentingDetails` | `RUDECLcat:DocumentPresentingDetailsType` | ❌ | `DocPresentKindCode` (0/1/2/3), `PresentedDocumentModeCode`, `CustomsDocIdDetails` (рег. номер ДТ, к которой приложен документ) |
| — | `.../catESAD_cu:CustomsCode` | `CustomsCodeType` | ❌ | Код таможенного органа, зарегистрировавшего документ |
| — | `.../catESAD_cu:CountryCode` | `CountryA2CodeType` | ❌ | Страна выдачи сертификата |
| — | `.../catESAD_cu:ExecutiveName` | `Text150Type` (0..2) | ❌ | Наименование органа, выдавшего документ |

## 4. `crm.Company` → `OrganizationBaseType` + `RFOrganizationFeatures`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `name` | `cat_ru:OrganizationName` | `NameType` (1..150) | ✅ | — |
| `short_name` | `cat_ru:ShortName` | `ShortNameType` (1..120) | ✅ | — |
| `inn` | `cat_ru:RFOrganizationFeatures/cat_ru:INN` | `INNIDType` (10..12) | ✅ | — |
| `kpp` | `cat_ru:RFOrganizationFeatures/cat_ru:KPP` | `KPPCodeType` (9) | ✅ | — |
| `ogrn` | `cat_ru:RFOrganizationFeatures/cat_ru:OGRN` | `OGRNIDType` (13 или 15) | ✅ | — |
| `legal_address` | `RUScat_ru:SubjectAddressDetails` | `RUAddressType` | ⚠️ | `legal_address` — текст, в XSD — `RUAddressType` (PostalCode, CountryCode, Region, City, StreetHouse, House, Room, AddressText, ...). **Либо парсить, либо использовать `AddressText`** |
| `email` | `RUScat_ru:CommunicationDetails/cat_ru:E_mail` | `Text50Type` (0..∞) | ✅ | — |
| `phone` | `RUScat_ru:CommunicationDetails/cat_ru:Phone` | `PhoneNumberType` (0..∞) | ✅ | — |
| `authorized_person` | `FilledPerson/RUDECLcat:SigningDetails/cat_ru:PersonSurname` + `PersonName` + `PersonMiddleName` | `NameType` | ⚠️ | В CRM — `"Иванов Иван Иванович"` одной строкой. **Нужно разбить** |
| `authorized_position` | `FilledPerson/RUDECLcat:SigningDetails/cat_ru:PersonPost` | `PostType` | ✅ | — |
| `bank_name` | `RUScat_ru:BankInformation/cat_ru:BankName` | `NameType` | ✅ | — |
| `bank_account` | `RUScat_ru:BankInformation/cat_ru:BankAccount` | `ForeignAccountType` (1..50) | ✅ | — |
| `bank_corr` | `RUScat_ru:BankInformation/cat_ru:CorrAccount` | `ForeignAccountType` | ✅ | — |
| `bank_bik` | `RUScat_ru:BankInformation/cat_ru:BICID` | `BICIDType` (9) | ✅ | — |
| `website` | — | — | ⚠️ | В XSD нет поля для сайта. **Не мапить** |
| `edo` | — | — | ⚠️ | В XSD нет поля для ЭДО. **Не мапить** |
| `dadata_status` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `notes_for_declarants` / `notes_for_management` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `fts_login` / `fts_password` / `fts_login_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| — | `cat_ru:OrganizationLanguage` | `LanguageCodeType` | ❌ | `RU` |
| — | `catESAD_cu:AEORegistryIdDetails` | `AEORegistryIdDetailsType` | ❌ | Если компания — УЭО |
| — | `RUScat_ru:SubjectBaseDetailsType/catESAD_cu:UITN` | `UITN40Type` | ❌ | Уникальный идентификационный таможенный номер |
| — | `RUScat_ru:SubjectBranch` | `OrganizationType` | ❌ | Обособленное подразделение |

## 5. `crm.Broker` → `CUESADCustomsRepresentative`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `name` | `CUESADCustomsRepresentative/RFOrganizationFeatures/cat_ru:OrganizationName` | `NameType` | ⚠️ | В XSD `CUESADCustomsRepresentative` — это `RUDECLcat:SignatoryRepresentativeDetailsType`, у него нет `OrganizationName` напрямую. Он содержит `BrokerRegistryDocDetails` + `RepresentativeContractDetails`. **Организация брокера** — это `ESADout_CU/CUESADCustomsRepresentative`? — проверить. В `ESADout_CU.xsd` есть `CUESADCustomsRepresentative` типа `RUDECLcat:SignatoryRepresentativeDetailsType` — это **подписант от брокера**, а не сама организация. **Для организации брокера** используется `ESADout_CUDeclarant` (если брокер = декларант) или отдельное поле |
| `inn` | `.../BrokerRegistryDocDetails`? | — | ⚠️ | Уточнить |
| `kpp` | — | — | ⚠️ | Уточнить |
| `ogrn` | — | — | ⚠️ | Уточнить |
| `contract_number` / `contract_date` | `CUESADCustomsRepresentative/RUDECLcat:RepresentativeContractDetails` | `RUDECLcat:RepresentativeContractDetailsType` | ⚠️ | `PrDocumentName`, `PrDocumentNumber`, `PrDocumentDate` |
| `certificate_number` / `certificate_date` | `CUESADCustomsRepresentative/RUDECLcat:BrokerRegistryDocDetails` | `RUDECLcat:BrokerRegistryDocDetailsType` | ❌ | `DocKindCode`, `CountryA2Code`, `RegistrationNumberId` (1..25) |

> **Важно:** в `ESADout_CU.xsd` `CUESADCustomsRepresentative` — это `RUDECLcat:SignatoryRepresentativeDetailsType`, то есть **подписант от таможенного представителя**, а не сама организация-брокер. Организация-брокер (если она не совпадает с декларантом) в XSD ДТ не представлена отдельным блоком — она идёт либо как `ESADout_CUDeclarant` (если брокер = декларант), либо как `CUESADCustomsRepresentative` с `BrokerRegistryDocDetails` + `RepresentativeContractDetails`. **Нужно уточнить, как в вашей CRM брокер соотносится с декларантом.**

## 6. `crm.Deal` → `ESADout_CUMainContractTerms` + `ESADout_CUConsigment`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `dt_number` | `GTDNumber` (вне ESADout_CU) | `GTDIDType` | ⚠️ | В CRM — `"10000000/161226/0002489"` (полный номер), в XSD — `CustomsCode` + `RegistrationDate` + `GTDNumber` (1..7). **Нужно разбить** |
| `contract_number` / `contract_date` | `ESADout_CUMainContractTerms/ForeignTradeContractDetails/DealPassportNumber`? | — | ⚠️ | Уточнить |
| `amount` | — | — | ⚠️ | В XSD ДТ нет поля «сумма сделки» (есть `TotalInvoiceAmount` — это гр. 22, `TotalCustCost` — гр. 12). **Не мапить напрямую** |
| `work_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `closing_status`, `result_code`, `security_amount`, `security_deadline` | — | — | ⚠️ | В XSD ДТ нет. Это внутренние поля CRM. **Не мапить** |
| `checklist_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `payment_type`, `is_paid`, `invoice_number`, `payment_date` | — | — | ⚠️ | В XSD ДТ нет. **Не мапить** |
| `broker` | `CUESADCustomsRepresentative`? | — | ⚠️ | См. раздел 5 |
| `company` | `ESADout_CUDeclarant` / `ESADout_CUConsignor` / `ESADout_CUConsignee` | — | ⚠️ | Зависит от роли компании в сделке. В `Declaration` есть отдельные FK `sender`, `receiver`, `declarant_company`, `fin_responsible` — использовать их |

## 7. Что нужно добавить/изменить в CRM (миграции)

### 7.1. `declarations.Declaration` — новые поля

| Поле | Тип | Зачем |
|---|---|---|
| `gtd_number` | `CharField(max_length=7)` | Рег. номер ДТ (1..7) — для `GTDNumber` |
| `gtd_customs_code` | `CharField(max_length=8)` | Код таможенного органа, зарегистрировавшего ДТ (2/5/8) |
| `gtd_registration_date` | `DateField` | Дата регистрации ДТ |
| `customs_procedure` | `CharField(max_length=2)` | `ИМ` / `ЭК` (выделить из `declaration_type`) |
| `customs_mode_code` | `CharField(max_length=2)` | Код таможенной процедуры (`10`) |
| `electronic_document_sign` | `CharField(max_length=2, default='ЭД')` | Признак ЭД |
| `declaration_kind` | `CharField(max_length=3, blank=True)` | Код особенности декларирования (гр. 7) |
| `doc_usage_code` | `CharField(max_length=3, blank=True)` | `СД` |
| `total_sheet_number` | `PositiveIntegerField(default=1)` | Количество листов (гр. 3) — сейчас `forms_count` строка |
| `cust_cost_currency_code` | `CharField(max_length=3, default='RUB')` | Валюта таможенной стоимости |
| `origin_country_code` | `CharField(max_length=2, blank=True)` | Страна происхождения (код) |
| `origin_country_name` | `CharField(max_length=40, blank=True)` | Страна происхождения (название) |
| `trade_country_code` | `CharField(max_length=2, blank=True)` | Торгующая страна (код) — сейчас `trade_country` строка |
| `dispatch_country_code` | `CharField(max_length=2, blank=True)` | Страна отправления (код) — сейчас `country_departure` строка |
| `destination_country_code` | `CharField(max_length=2, blank=True)` | Страна назначения (код) — сейчас `country_destination` строка |
| `container_indicator` | `BooleanField(default=False)` | Признак контейнерных перевозок (гр. 19) |
| `container_numbers` | `JSONField(default=list)` | Список номеров контейнеров |
| `transport_departure_mode` | `CharField(max_length=2, blank=True)` | Вид транспорта при отправлении (гр. 18) |
| `transport_departure_nationality` | `CharField(max_length=2, blank=True)` | Страна регистрации ТС (гр. 18) |
| `transport_departure_identifier` | `CharField(max_length=40, blank=True)` | Номер ТС (гр. 18) |
| `transport_departure_active_identifier` | `CharField(max_length=40, blank=True)` | Активное ТС (для прицепа) |
| `transport_departure_quantity` | `PositiveIntegerField(default=1)` | Количество ТС |
| `transport_border_mode` | `CharField(max_length=2, blank=True)` | Вид транспорта на границе (гр. 21) |
| `transport_border_nationality` | `CharField(max_length=2, blank=True)` | Страна регистрации ТС (гр. 21) |
| `transport_border_identifier` | `CharField(max_length=40, blank=True)` | Номер ТС (гр. 21) |
| `transport_border_active_identifier` | `CharField(max_length=40, blank=True)` | Активное ТС |
| `transport_border_quantity` | `PositiveIntegerField(default=1)` | Количество ТС |
| `delivery_terms_code` | `CharField(max_length=3, blank=True)` | Incoterms (гр. 20) — сейчас `delivery_terms` строка |
| `delivery_place` | `CharField(max_length=50, blank=True)` | Место поставки (гр. 20) |
| `deal_feature_code` | `CharField(max_length=2, blank=True)` | Особенность сделки (гр. 24) |
| `deal_nature_code` | `CharField(max_length=3, blank=True)` | Характер сделки (гр. 24) |
| `currency_quantity` | `PositiveIntegerField(default=1)` | Количество единиц валюты |
| `border_customs_office_code` | `CharField(max_length=8, blank=True)` | Код таможенного органа (гр. 29) |
| `border_customs_office_name` | `CharField(max_length=50, blank=True)` | Наименование таможенного органа (гр. 29) |
| `goods_location_type_code` | `CharField(max_length=2, blank=True)` | Код места нахождения товаров (гр. 30) |
| `goods_location_customs_office` | `CharField(max_length=8, blank=True)` | Код таможенного органа (гр. 30) |
| `goods_location_country_code` | `CharField(max_length=2, default='RU')` | Страна таможенного органа (гр. 30) |
| `goods_location_address` | `TextField(blank=True)` | Адрес местонахождения товаров |
| `signing_date` | `DateTimeField(null=True, blank=True)` | Дата подписания (гр. 54) |
| `signing_person_surname` | `CharField(max_length=150, blank=True)` | Фамилия подписанта |
| `signing_person_name` | `CharField(max_length=150, blank=True)` | Имя подписанта |
| `signing_person_middle_name` | `CharField(max_length=150, blank=True)` | Отчество подписанта |
| `signing_person_post` | `CharField(max_length=250, blank=True)` | Должность подписанта |
| `signing_person_phone` | `CharField(max_length=24, blank=True)` | Телефон подписанта |
| `signing_person_email` | `CharField(max_length=50, blank=True)` | Email подписанта |
| `signing_person_identity_card_code` | `CharField(max_length=7, blank=True)` | Код документа, удостоверяющего личность |
| `signing_person_identity_card_name` | `CharField(max_length=40, blank=True)` | Наименование документа |
| `signing_person_identity_card_series` | `CharField(max_length=11, blank=True)` | Серия |
| `signing_person_identity_card_number` | `CharField(max_length=25, blank=True)` | Номер |
| `signing_person_identity_card_date` | `DateField(null=True, blank=True)` | Дата выдачи |
| `signing_person_identity_card_issuer` | `CharField(max_length=150, blank=True)` | Кем выдан |
| `power_of_attorney_name` | `CharField(max_length=250, blank=True)` | Наименование доверенности |
| `power_of_attorney_number` | `CharField(max_length=50, blank=True)` | Номер доверенности |
| `power_of_attorney_date` | `DateField(null=True, blank=True)` | Дата доверенности |
| `power_of_attorney_validity_date` | `DateField(null=True, blank=True)` | Срок действия доверенности |
| `power_of_attorney_doc_kind_code` | `CharField(max_length=5, blank=True)` | Код вида документа (`11003`) |
| `financial_responsible_equal_declarant` | `BooleanField(default=False)` | `DeclarantEqualFlag` (гр. 9 = гр. 14) |

### 7.2. `declarations.DeclarationItem` — новые поля

| Поле | Тип | Зачем |
|---|---|---|
| `good_features` | `CharField(max_length=3, blank=True)` | `GoodFeatures` (МПО/ЭКГ) |
| `intellect_property_sign` | `CharField(max_length=1, default='N')` | `IntellectPropertySign` |
| `goods_classification_code` | `CharField(max_length=1, blank=True)` | `GoodsClassificationCode` (`О`/`С`) |
| `additional_sign` | `CharField(max_length=1, blank=True)` | `AdditionalSign` (`С`) |
| `goods_traceability_code` | `CharField(max_length=1, blank=True)` | `GoodsTraceabilityCode` (`П`) |
| `cim_sign` | `CharField(max_length=1, blank=True)` | `CIMSign` (`М`) |
| `additional_sheet_count` | `PositiveIntegerField(default=1)` | `AdditionalSheetCount` |
| `language_goods` | `CharField(max_length=2, default='RU')` | `LanguageGoods` |
| `military_products` | `BooleanField(default=False)` | `MilitaryProducts` |
| `currency_code` | `CharField(max_length=3, blank=True)` | `CurrencyCode` (для ТД) |
| `preference_customs_tax` | `CharField(max_length=2, blank=True)` | `Preferencii/CustomsTax` |
| `preference_customs_duty` | `CharField(max_length=2, blank=True)` | `Preferencii/CustomsDuty` |
| `preference_excise` | `CharField(max_length=1, blank=True)` | `Preferencii/Excise` |
| `preference_rate` | `CharField(max_length=2, blank=True)` | `Preferencii/Rate` |
| `procedure_main_code` | `CharField(max_length=2, blank=True)` | `ESADCustomsProcedure/MainCustomsModeCode` |
| `procedure_preceding_code` | `CharField(max_length=2, blank=True)` | `ESADCustomsProcedure/PrecedingCustomsModeCode` |
| `procedure_transfer_feature` | `CharField(max_length=3, blank=True)` | `ESADCustomsProcedure/GoodsTransferFeature` |
| `packaging_quantity` | `PositiveIntegerField(default=0)` | `ESADGoodsPackaging/PakageQuantity` |
| `packaging_type_code` | `CharField(max_length=2, blank=True)` | `ESADGoodsPackaging/PakageTypeCode` |
| `pallet_code` | `CharField(max_length=2, blank=True)` | `PackagePalleteInformation/PalleteCode` |
| `pallet_quantity` | `PositiveIntegerField(default=0)` | `PackagePalleteInformation/PalleteQuantity` |
| `manufacturer` | `CharField(max_length=150, blank=True)` | `GoodsGroupInformation/Manufacturer` |
| `manufacturer_inn` | `CharField(max_length=12, blank=True)` | `GoodsGroupInformation/ManufacturerINN` |
| `manufacturer_kpp` | `CharField(max_length=9, blank=True)` | `GoodsGroupInformation/ManufacturerKPP` |
| `manufacturer_okato` | `CharField(max_length=11, blank=True)` | `GoodsGroupInformation/ManufacturerOKATO` |
| `goods_standard` | `CharField(max_length=50, blank=True)` | `GoodsGroupInformation/GoodsStandard` |
| `goods_mark` | `CharField(max_length=50, blank=True)` | `GoodsGroupInformation/GoodsMark` |
| `goods_model` | `CharField(max_length=50, blank=True)` | `GoodsGroupInformation/GoodsModel` |
| `goods_marking` | `CharField(max_length=50, blank=True)` | `GoodsGroupInformation/GoodsMarking` |
| `goods_sort` | `CharField(max_length=50, blank=True)` | `GoodsGroupInformation/GoodsSort` |
| `group_description` | `TextField(blank=True)` | `GoodsGroupDescription/GoodsDescription` (1..∞) |
| `group_num` | `PositiveIntegerField(default=1)` | `GoodsGroupDescription/GroupNum` |
| `article_weight` | `DecimalField(max_digits=12, decimal_places=6, default=0)` | `GoodsGroupInformation/ArticleWeight` |
| `drug_starting_material_id` | `CharField(max_length=20, blank=True)` | `DrugStartingMaterialDetails/StartingMaterialId` (лекарства, 2025) |
| `drug_chemical_substance_id` | `CharField(max_length=20, blank=True)` | `DrugStartingMaterialDetails/ChemicalSubstanceId` |
| `drug_registry_id` | `CharField(max_length=20, blank=True)` | `DrugStartingMaterialDetails/RegistryId` |
| `drug_starting_material_name` | `CharField(max_length=250, blank=True)` | `DrugStartingMaterialDetails/StartingMaterialName` |
| `drug_product_series_ids` | `JSONField(default=list)` | `DrugStartingMaterialDetails/ProductSeriesId` (0..∞) |
| `drug_goods_measure` | `DecimalField(max_digits=24, decimal_places=8, null=True, blank=True)` | `DrugStartingMaterialDetails/GoodsMeasure` |
| `drug_fact_goods_measure` | `DecimalField(max_digits=24, decimal_places=8, null=True, blank=True)` | `DrugStartingMaterialDetails/FactGoodsMeasure` |

### 7.3. `declarations.DeclarationDocument` — новые поля

| Поле | Тип | Зачем |
|---|---|---|
| `presented_document_mode_code` | `CharField(max_length=5, blank=True)` | `PresentedDocumentModeCode` (5 симв.) — можно переиспользовать `doc_code` |
| `record_id` | `UUIDField(null=True, blank=True)` | `RecordID` (для РФ) |
| `doc_present_kind_code` | `CharField(max_length=1, blank=True)` | `DocPresentKindCode` (0/1/2/3) |
| `customs_doc_id_customs_code` | `CharField(max_length=8, blank=True)` | `CustomsDocIdDetails/CustomsCode` |
| `customs_doc_id_registration_date` | `DateField(null=True, blank=True)` | `CustomsDocIdDetails/RegistrationDate` |
| `customs_doc_id_gtd_number` | `CharField(max_length=7, blank=True)` | `CustomsDocIdDetails/GTDNumber` |
| `customs_code` | `CharField(max_length=8, blank=True)` | `CustomsCode` (код таможенного органа, зарегистрировавшего документ) |
| `country_code` | `CharField(max_length=2, blank=True)` | `CountryCode` (страна выдачи) |
| `executive_name` | `CharField(max_length=150, blank=True)` | `ExecutiveName` (орган, выдавший документ) |

### 7.4. `crm.Company` — новые поля

| Поле | Тип | Зачем |
|---|---|---|
| `organization_language` | `CharField(max_length=2, default='RU')` | `OrganizationLanguage` |
| `uitn` | `CharField(max_length=40, blank=True)` | `UITN` |
| `person_id` | `CharField(max_length=20, blank=True)` | `PersonId` (уникальный идентификатор физлица) |
| `legal_address_postal_code` | `CharField(max_length=9, blank=True)` | `PostalCode` |
| `legal_address_country_code` | `CharField(max_length=2, default='RU', blank=True)` | `CountryCode` |
| `legal_address_region` | `CharField(max_length=120, blank=True)` | `Region` |
| `legal_address_city` | `CharField(max_length=120, blank=True)` | `City` |
| `legal_address_street` | `CharField(max_length=120, blank=True)` | `StreetHouse` |
| `legal_address_house` | `CharField(max_length=120, blank=True)` | `House` |
| `legal_address_room` | `CharField(max_length=120, blank=True)` | `Room` |
| `legal_address_text` | `CharField(max_length=1000, blank=True)` | `AddressText` (свободная форма) |
| `okpo` | `CharField(max_length=10, blank=True)` | `OKPOID` |
| `okato` | `CharField(max_length=11, blank=True)` | `OKATOCode` |
| `identity_card_code` | `CharField(max_length=7, blank=True)` | `RUIdentityCardType/IdentityCardCode` |
| `identity_card_name` | `CharField(max_length=40, blank=True)` | `IdentityCardName` |
| `identity_card_series` | `CharField(max_length=11, blank=True)` | `IdentityCardSeries` |
| `identity_card_number` | `CharField(max_length=25, blank=True)` | `IdentityCardNumber` |
| `identity_card_date` | `DateField(null=True, blank=True)` | `IdentityCardDate` |
| `identity_card_issuer` | `CharField(max_length=150, blank=True)` | `OrganizationName` (кем выдан) |
| `subject_branch` | `ForeignKey('self', null=True, blank=True)` | `SubjectBranch` (обособленное подразделение) |

### 7.5. `crm.Broker` — новые поля

| Поле | Тип | Зачем |
|---|---|---|
| `registry_number` | `CharField(max_length=25, blank=True)` | `BrokerRegistryDocDetails/RegistrationNumberId` (1..25) |
| `registry_doc_kind_code` | `CharField(max_length=5, blank=True)` | `BrokerRegistryDocDetails/DocKindCode` |
| `registry_country_code` | `CharField(max_length=2, default='RU', blank=True)` | `BrokerRegistryDocDetails/CountryA2Code` |
| `contract_doc_name` | `CharField(max_length=250, blank=True)` | `RepresentativeContractDetails/PrDocumentName` |
| `contract_doc_number` | `CharField(max_length=50, blank=True)` | `RepresentativeContractDetails/PrDocumentNumber` |
| `contract_doc_date` | `DateField(null=True, blank=True)` | `RepresentativeContractDetails/PrDocumentDate` |

## 8. План MVP: минимальная валидная ДТ

Чтобы получить **валидную минимальную ДТ** (шапка + 1 товар + платежи), нужно заполнить:

### 8.1. Обязательные поля шапки

- `cat_ru:DocumentID` — UUID
- `EECEDocHeaderAddInfo/EDocCode` — `R.036`
- `EECEDocHeaderAddInfo/EDocDateTime` — дата/время
- `CustomsProcedure` — `ИМ` / `ЭК`
- `ESADout_CUGoodsShipment` — обяз.
  - `ESADout_CUDeclarant` — обяз.
  - `ESADout_CUGoods` — обяз., 1..∞
  - `ESADout_CUGoodsLocation/CustomsCountryCode` — обяз., `RU`

### 8.2. Обязательные поля товара

- `GoodsNumeric` — 1..3 цифры
- `GoodsDescription` — до 250
- `GoodsTNVEDCode` — 4/6/8/10 цифр
- `OriginCountryCode` — 2 буквы
- `GrossWeightQuantity` — 24 цифры, 6 знаков
- `NetWeightQuantity` — 24 цифры, 6 знаков
- `InvoicedCost` — 20 цифр, 2 знака
- `CustomsCost` — 20 цифр, 2 знака
- `StatisticalCost` — 20 цифр, 2 знака

### 8.3. Обязательные поля платежей (гр. B)

- `PaymentModeCode` — 4 симв. (`1010`, `3050`)
- `PaymentAmount` — 20 цифр, 2 знака
- `PaymentCurrencyCode` — 3 цифры (`643`)
- `xs:choice` — **ровно один** из `RFOrganizationFeatures` / `RK...` / `RB...` / `RA...` / `KG...`

### 8.4. Что уже есть в CRM

- `Declaration`: `declaration_type` (нужно разбить), `sender`, `receiver`, `declarant_company`, `fin_responsible`, `trade_country` (нужно код), `total_customs_value`, `country_departure`, `country_destination`, `country_origin`, `transport_at_departure`, `transport_at_border`, `containers`, `delivery_terms`, `invoice_currency`, `invoice_amount`, `currency_rate`, `deal_character` (нужно разбить), `transport_mode_border`, `transport_mode_inside`, `customs_office`, `goods_location`, `place_and_date`.
- `DeclarationItem`: `item_number`, `description`, `tnved_code`, `country_origin`, `gross_weight`, `net_weight`, `price`, `customs_value`, `stat_value`, `quantity`, `unit` (нужно код), `preferences` (нужно разбить), `procedure` (нужно разбить), `mos_code`, `additional_unit` (нужно разбить).
- `DeclarationDocument`: `doc_code`, `name`, `number`, `date`, `related_item`.
- `Company`: `name`, `short_name`, `inn`, `kpp`, `ogrn`, `legal_address`, `email`, `phone`, `authorized_person`, `authorized_position`, `bank_*`.
- `Broker`: `name`, `inn`, `kpp`, `ogrn`, `contract_number`, `contract_date`.

### 8.5. Что критично добавить в первую очередь

1. `Declaration.gtd_number`, `gtd_customs_code`, `gtd_registration_date` — для `GTDNumber` (вне ESADout_CU, в ED_Container).
2. `Declaration.customs_procedure`, `customs_mode_code`, `electronic_document_sign` — разбить `declaration_type`.
3. `Declaration.deal_feature_code`, `deal_nature_code` — разбить `deal_character`.
4. `Declaration.delivery_terms_code`, `delivery_place` — разбить `delivery_terms`.
5. `Declaration.transport_departure_*` и `transport_border_*` — разбить `transport_at_departure` / `transport_at_border` на `mode`, `nationality`, `identifier`, `active_identifier`, `quantity`.
6. `DeclarationItem.preference_*` — разбить `preferences`.
7. `DeclarationItem.procedure_*` — разбить `procedure`.
8. `DeclarationItem.unit_code` — хранить код ед. изм. (`166`), а не `"КГ"`.
9. `DeclarationItem.additional_unit_code` — то же.
10. `DeclarationItem.country_origin_code` — хранить код (`RU`), а не `"РОССИЯ"`.
11. `Declaration.trade_country_code`, `dispatch_country_code`, `destination_country_code` — хранить коды.
12. `Declaration.signing_*` — ФИО, должность, телефон, email, паспорт, доверенность подписанта (из `User` + `UserProfile`).
13. `Company.identity_card_*` — паспортные данные физлица (если декларант — ИП/физлицо).
14. `Broker.registry_number`, `registry_doc_kind_code`, `registry_country_code`, `contract_doc_*` — для `CUESADCustomsRepresentative`.
15. `DeclarationDocument.record_id`, `doc_present_kind_code`, `customs_doc_id_*` — для гр. 44.

## 9. Открытые вопросы

1. **`declaration_type`** — как именно хранится? `"ЭК 10 ЭД"` — это три поля через пробел? Или есть отдельные поля? Нужно уточнить и разбить.
2. **`transport_at_departure`** / **`transport_at_border`** — что именно хранится? Номер ТС? Марка? Всё вместе? Как в примерах: `С329ОА67` + `2TR9846` + `RU` + `31`? Нужно разбить.
3. **`deal_character`** — `"010"` — это `DealFeatureCode` + `DealNatureCode`? Или только `DealNatureCode`? В XSD `DealFeatureCode` (2) + `DealNatureCode` (3). В примерах: `DealFeatureCode=00`, `DealNatureCode=010`.
4. **`delivery_terms`** — `"FCA"` или `"FCA Саратов"`? В XSD `DeliveryTermsStringCode` (3 буквы) + `DeliveryPlace` (до 50).
5. **`preferences`** — `"ОО"` — это `CustomsTax=ОО` + `CustomsDuty=ОО`? Или только одно? В XSD 4 поля.
6. **`procedure`** — `"10 00 000"` — это `MainCustomsModeCode=10`, `PrecedingCustomsModeCode=00`, `GoodsTransferFeature=000`?
7. **`additional_unit`** / **`unit`** — `"КГ"` — это название или код? В XSD `MeasureUnitQualifierCode` (3 цифры) + `MeasureUnitQualifierName` (до 50). Нужно хранить и код, и название.
8. **`country_origin`** — `"РОССИЯ"` или `"RU"`? В XSD `CountryA2CodeType` (`RU`). Нужно хранить код.
9. **`trade_country`** — `"ПОЛЬША"` или `"PL"`? То же.
10. **`country_departure`** / **`country_destination`** — то же.
11. **`customs_office`** — `"10413070"` или `"Саратовская таможня"`? В XSD `CustomsCodeType` (2/5/8 цифр) + `OfficeName`. Нужно хранить код.
12. **`goods_location`** — что хранится? Адрес? Код? В XSD `ESADout_CUGoodsLocationType` — сложный блок: `InformationTypeCode`, `CustomsOffice`, `CustomsCountryCode` (обяз.), `Address`, `GoodsLocationPlace`, `GoodsLocationWarehouse`, `Transport`.
13. **`broker`** — как брокер соотносится с декларантом? В XSD `CUESADCustomsRepresentative` — это подписант от брокера (`SignatoryRepresentativeDetailsType`), а не организация. Если брокер = декларант, то `ESADout_CUDeclarant`. Если брокер — отдельное лицо, то в XSD ДТ нет отдельного блока для организации-брокера — только `CUESADCustomsRepresentative` (подписант) и `ESADout_CUDeclarant` (декларант). **Нужно уточнить, как в CRM моделируется брокер и декларант.**

# Маппинг моделей CustomsCRM → XSD ESADout_CU 5.28.0 (часть 2)

> Продолжение части 1. Здесь — детальные маппинги по документам, компаниям, брокерам,
> сделкам и вложенным блокам товара. Обозначения те же: ✅ / ⚠️ / ❌ / 🔀.

## 10. `declarations.DeclarationDocument` → `ESADout_CUPresentedDocument` (гр. 44)

### 10.1. Структура XSD

ESADout_CUPresentedDocument (CUPresentedDocumentsType)
├─ cat_ru:PrDocumentName (0..1, 1..250)
├─ cat_ru:PrDocumentNumber (0..1, 1..50)
├─ cat_ru:PrDocumentDate (0..1, YYYY-MM-DD)
├─ catESAD_cu:CustomsCode (0..1, 2/5/8 цифр)
├─ catESAD_cu:CustomsControlZoneId (0..1, 1..50)
├─ catESAD_cu:PresentedDocumentModeCode (обяз., ровно 5) ← ключевое поле!
├─ catESAD_cu:DocumentBeginActionsDate (0..1)
├─ catESAD_cu:DocumentEndActionsDate (0..1)
├─ catESAD_cu:TemporaryImportCode (0..1, 0..9)
├─ catESAD_cu:TemporaryStorageImportDate (0..1)
├─ catESAD_cu:CustomsPaymentModeCodeType (0..1, 4 симв.)
├─ catESAD_cu:SupplyStatus (0..1, "11" — опережающая поставка)
├─ catESAD_cu:CountryCode (0..1, страна выдачи)
├─ catESAD_cu:TotalDocuments (0..1)
├─ catESAD_cu:PreferenciiCountryCode (0..1, РБ)
├─ catESAD_cu:PreferenciiDocID (0..1, РБ)
├─ catESAD_cu:ProcessingGoodsCostInfo (0..1)
├─ catESAD_cu:RecordID (0..1, UUID, для РФ)
├─ catESAD_cu:ExecutiveBodyID (0..1)
├─ catESAD_cu:ExecutiveName (0..2, 1..150)
├─ catESAD_cu:LicenseGoods (0..1)
├─ catESAD_cu:GoodsNumeric (0..1, 1..3)
├─ catESAD_cu:RFG44PresentedDocId (0..1, для РФ)
├─ catESAD_cu:TIRPageNumber (0..1)
├─ catESAD_cu:TIRHolderID (0..1)
├─ RUDECLcat:InformationSourceDetails (0..1)
├─ RUDECLcat:DocumentPresentingDetails (0..1)
│ ├─ DocPresentKindCode (0..1: 0/1/2/3)
│ ├─ PresentedDocumentModeCode (0..1)
│ ├─ DocPresentDate (0..1)
│ ├─ CustomsDocIdDetails (0..1, GTDIDType)
│ ├─ DTMDocDetails (0..1)
│ ├─ TIRIdDetails (0..1)
│ ├─ OtherPrecedingDocId (0..1)
│ └─ OtherPrecedingDocDate (0..1)


### 10.2. Маппинг полей CRM

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `doc_code` | `catESAD_cu:PresentedDocumentModeCode` | `CustomsDocumentCodeType` (5) | ⚠️ | В CRM — `"01207"`. Проверить длину (ровно 5) |
| `name` | `cat_ru:PrDocumentName` | `DocumentNameType` (1..250) | ✅ | — |
| `number` | `cat_ru:PrDocumentNumber` | `DocumentNumberType` (1..50) | ✅ | — |
| `date` | `cat_ru:PrDocumentDate` | `DateCustType` | ✅ | — |
| `related_item` | (см. 10.3 — куда класть) | — | ⚠️ | Влияет на размещение блока |
| `file` | — | — | ⚠️ | В XSD нет ссылки на файл — только реквизиты. **Не мапить**, файл остаётся в CRM |
| — | `catESAD_cu:RecordID` | `DocumentIDType` (1..36) | ❌ | UUID записи (для РФ). Можно генерировать из `id` |
| — | `catESAD_cu:CountryCode` | `CountryA2CodeType` | ❌ | Страна выдачи сертификата (если применимо) |
| — | `catESAD_cu:CustomsCode` | `CustomsCodeType` | ❌ | Код таможенного органа, зарегистрировавшего документ |
| — | `catESAD_cu:ExecutiveName` | `Text150Type` (0..2) | ❌ | Наименование органа, выдавшего документ |
| — | `RUDECLcat:DocumentPresentingDetails/DocPresentKindCode` | `LetterIndicatorType` (0..1) | ❌ | 0 — не представлен; 1 — представлен при подаче; 2 — не представлен (ст. 80 ТК ЕАЭС); 3 — будет представлен после выпуска |
| — | `RUDECLcat:DocumentPresentingDetails/PresentedDocumentModeCode` | `CustomsDocumentCodeType` | ❌ | Дублирует `PresentedDocumentModeCode` — обычно заполняется |
| — | `RUDECLcat:DocumentPresentingDetails/CustomsDocIdDetails` | `CustomsDocIDType` (GTDIDType) | ❌ | Рег. номер ДТ, к которой приложен документ (например, для контракта из предшествующей ДТ) |
| — | `RUDECLcat:InformationSourceDetails` | `InformationSourceDetailsType` | ❌ | Для электронных ресурсов: `DetailsResourceId` (1..2048), `EventDate` |

### 10.3. Куда класть документ: уровень партии vs уровень товара

В XSD `ESADout_CUPresentedDocument` может быть:
- на уровне товара: `ESADout_CUGoods/ESADout_CUPresentedDocument` — если документ относится к конкретному товару;
- на уровне партии: `ESADout_CUGoodsShipment/ESADout_CUGoods/ESADout_CUPresentedDocument` — **нет такого пути!** В `ESADout_CUGoodsShipmentType` нет `ESADout_CUPresentedDocument` напрямую. Проверьте по `ESADout_CU.xsd` — там `ESADout_CUPresentedDocument` только внутри `ESADout_CUGoodsType` (товар) и `ESADout_CUGoodsShipmentType` (нет).

**Вывод:** в актуальной схеме `ESADout_CU.xsd` все документы гр. 44 идут **на уровне товара** (`ESADout_CUGoods/ESADout_CUPresentedDocument`). Если в CRM документ не привязан к товару (`related_item = null`), его нужно **продублировать на каждый товар** (или привязать к первому товару, если так принято в вашей практике). Это важный нюанс.

**Рекомендация:** в `DeclarationDocument` сделать `related_item` **обязательным** (или добавить логику «если null — привязать ко всем товарам»).

### 10.4. Пример из `ESAD0010.XML`

```xml
<ESADout_CUPresentedDocument>
  <cat_ru:PrDocumentName>ФИТОСАНИТАРНЫЙ СЕРТИФИКАТ</cat_ru:PrDocumentName>
  <cat_ru:PrDocumentNumber>616640015161226051</cat_ru:PrDocumentNumber>
  <cat_ru:PrDocumentDate>2026-12-16</cat_ru:PrDocumentDate>
  <catESAD_cu:PresentedDocumentModeCode>01207</catESAD_cu:PresentedDocumentModeCode>
  <catESAD_cu:RecordID>94D73E82-DAF4-4CE7-89E6-20F8718145ED</catESAD_cu:RecordID>
  <RUDECLcat:DocumentPresentingDetails>
    <RUDECLcat:DocPresentKindCode>0</RUDECLcat:DocPresentKindCode>
    <RUDECLcat:PresentedDocumentModeCode>01207</RUDECLcat:PresentedDocumentModeCode>
  </RUDECLcat:DocumentPresentingDetails>
</ESADout_CUPresentedDocument>

### 11.1. Структура XSD (сводно)
RUDECLcat:AEODeclarantDetailsType : RUScat_ru:SubjectBranchDetailsType
├─ (из RUScat_ru:SubjectBaseDetailsType : cat_ru:OrganizationBaseType):
│ ├─ OrganizationName (0..1, NameType)
│ ├─ ShortName (0..1, ShortNameType)
│ ├─ OrganizationLanguage (0..1, LanguageCodeType)
│ ├─ xs:choice (0..1) ← RF/RK/RB/RA/KGOrganizationFeatures
│ ├─ CountryA2Code (0..1)
│ ├─ BusinessEntityTypeCode (0..1, UnifiedCode20Type)
│ ├─ BusinessEntityTypeName (0..2, Text150Type)
│ └─ UITN (0..1, UITN40Type)
├─ (из RUScat_ru:SubjectDetailsType):
│ ├─ PersonId (0..1, 1..20)
│ ├─ IdentityCard (0..1, RUScat_ru:RUIdentityCardType)
│ ├─ SubjectAddressDetails (0..∞, RUScat_ru:RUAddressType)
│ └─ CommunicationDetails (0..1, cat_ru:ContactType)
├─ (из RUScat_ru:SubjectBranchDetailsType):
│ └─ SubjectBranch (0..1, RUScat_ru:OrganizationType)
└─ (из RUDECLcat:AEODeclarantDetailsType):
└─ AEORegistryIdDetails (0..1, catESAD_cu:AEORegistryIdDetailsType)


RUDECLcat:GoodsShipmentSubjectDetailsType : RUScat_ru:SubjectBranchDetailsType
├─ (все поля SubjectBranchDetailsType)
└─ (плюс):
├─ AEORegistryIdDetails (0..1)
├─ EqualIndicator (0..1, IndicatorType)
├─ ExchangePostOfficeCode (0..1, Code6Type)
└─ SubjectAdditionalCode (0..1, LetterIndicatorType)


ESADout_CUFinancialAdjustingResponsiblePersonType : RUScat_ru:SubjectBranchDetailsType
├─ (все поля SubjectBranchDetailsType)
└─ DeclarantEqualFlag (0..1, IndicatorType)

### 11.2. Маппинг полей `crm.Company`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `name` | `cat_ru:OrganizationName` | `NameType` (1..150) | ✅ | — |
| `short_name` | `cat_ru:ShortName` | `ShortNameType` (1..120) | ✅ | — |
| `inn` | `cat_ru:RFOrganizationFeatures/cat_ru:INN` | `INNIDType` (10..12) | ✅ | — |
| `kpp` | `cat_ru:RFOrganizationFeatures/cat_ru:KPP` | `KPPCodeType` (9) | ✅ | — |
| `ogrn` | `cat_ru:RFOrganizationFeatures/cat_ru:OGRN` | `OGRNIDType` (13/15) | ✅ | — |
| `legal_address` | `RUScat_ru:SubjectAddressDetails` | `RUScat_ru:RUAddressType` | ⚠️ | `legal_address` — свободный текст, а `RUAddressType` — 20+ полей. Варианты: (a) парсить, (b) использовать `AddressText` (1..1000) — в `RUScat_ru:RUAddressType` `AddressText` типа `RUSclt_ru:AddressTextType` (1..1000). Можно положить весь текст туда. |
| `email` | `RUScat_ru:CommunicationDetails/cat_ru:E_mail` | `Text50Type` (0..∞) | ✅ | — |
| `phone` | `RUScat_ru:CommunicationDetails/cat_ru:Phone` | `PhoneNumberType` (0..∞) | ✅ | — |
| `authorized_person` | `RUDECLcat:SigningDetails/cat_ru:PersonSurname` + `PersonName` + `PersonMiddleName` | `NameType` | ⚠️ | В CRM — `"Иванов Иван Иванович"` строкой. **Нужно разбить** на 3 поля (или парсить при генерации) |
| `authorized_person_initials` | — | — | ⚠️ | В XSD нет отдельного поля «инициалы». **Не мапить** (или использовать как fallback) |
| `authorized_position` | `RUDECLcat:SigningDetails/cat_ru:PersonPost` | `PostType` (1..250) | ✅ | — |
| `bank_name` | `RUScat_ru:BankInformation/cat_ru:BankName` | `NameType` | ✅ | — |
| `bank_account` | `RUScat_ru:BankInformation/cat_ru:BankAccount` | `ForeignAccountType` (1..50) | ✅ | В CRM `CharField(30)`, в XSD 1..50 — ок |
| `bank_corr` | `RUScat_ru:BankInformation/cat_ru:CorrAccount` | `ForeignAccountType` | ✅ | — |
| `bank_bik` | `RUScat_ru:BankInformation/cat_ru:BICID` | `BICIDType` (9) | ⚠️ | В CRM `CharField(15)`, в XSD — 9 цифр. Валидировать |
| `website` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `edo` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `dadata_status` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `notes_for_declarants` / `notes_for_management` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `fts_login` / `fts_password` / `fts_login_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| — | `cat_ru:OrganizationLanguage` | `LanguageCodeType` | ❌ | `RU` |
| — | `RUScat_ru:CountryA2Code` | `CountryA2CodeType` | ❌ | Код страны (`RU`) |
| — | `RUScat_ru:UITN` | `UITN40Type` | ❌ | Уникальный идентификационный таможенный номер |
| — | `RUScat_ru:PersonId` | `PersonIdType` (1..20) | ❌ | Для физлиц |
| — | `RUScat_ru:SubjectBranch` | `OrganizationType` | ❌ | Обособленное подразделение |
| — | `RUDECLcat:AEORegistryIdDetails` | `AEORegistryIdDetailsType` | ❌ | Если компания — УЭО |
| — | `RUDECLcat:EqualIndicator` | `IndicatorType` | ❌ | `1`, если отправитель = декларант (для `ESADout_CUConsignor`) |
| — | `ESADout_CUFinancialAdjustingResponsiblePersonType/DeclarantEqualFlag` | `IndicatorType` | ❌ | `1`, если фин. ответственный = декларант |

### 11.3. Особенности по ролям

| Роль в ДТ | Тип XSD | Отличия |
|---|---|---|
| `ESADout_CUDeclarant` (гр. 14) | `RUDECLcat:AEODeclarantDetailsType` | + `AEORegistryIdDetails` (0..1) |
| `ESADout_CUConsignor` (гр. 2) | `RUDECLcat:GoodsShipmentSubjectDetailsType` | + `AEORegistryIdDetails`, `EqualIndicator`, `ExchangePostOfficeCode`, `SubjectAdditionalCode` |
| `ESADout_CUConsignee` (гр. 8) | `RUDECLcat:GoodsShipmentSubjectDetailsType` | то же |
| `ESADout_CUFinancialAdjustingResponsiblePerson` (гр. 9) | `ESADout_CUFinancialAdjustingResponsiblePersonType` | + `DeclarantEqualFlag` |

<ESADout_CUDeclarant>
  <cat_ru:OrganizationName>ИП ТИМОФЕЕВА ЯНА АРТУРОВНА</cat_ru:OrganizationName>
  <cat_ru:RFOrganizationFeatures>
    <cat_ru:OGRN>326028000094791</cat_ru:OGRN>
    <cat_ru:INN>026826555088</cat_ru:INN>
  </cat_ru:RFOrganizationFeatures>
  <RUScat_ru:SubjectAddressDetails>
    <RUScat_ru:PostalCode>453120</RUScat_ru:PostalCode>
    <RUScat_ru:CountryCode>RU</RUScat_ru:CountryCode>
    <RUScat_ru:CounryName>РОССИЯ</RUScat_ru:CounryName>
    <RUScat_ru:Region>РЕСПУБЛИКА БАШКОРТОСТАН</RUScat_ru:Region>
    <RUScat_ru:City>Г. СТЕРЛИТАМАК</RUScat_ru:City>
    <RUScat_ru:StreetHouse>УЛ. КОММУНИСТИЧЕСКАЯ</RUScat_ru:StreetHouse>
    <RUScat_ru:House>84, 170</RUScat_ru:House>
  </RUScat_ru:SubjectAddressDetails>
</ESADout_CUDeclarant>

### 12.1. Структура XSD
CUESADCustomsRepresentative (RUDECLcat:SignatoryRepresentativeDetailsType)
├─ RUDECLcat:BrokerRegistryDocDetails     (обяз.)
│  ├─ DocKindCode                         (0..1, 5 симв.)
│  ├─ CountryA2Code                       (0..1)
│  └─ RegistrationNumberId                (обяз., 1..25)
└─ RUDECLcat:RepresentativeContractDetails (обяз.)
   ├─ PrDocumentName                      (0..1, 1..250)
   ├─ PrDocumentNumber                    (0..1, 1..50)
   ├─ PrDocumentDate                      (0..1, YYYY-MM-DD)
   ├─ DocStartDate                        (0..1)
   ├─ DocValidityDate                     (0..1)
   └─ DocArchIdDetails                    (0..1, RFBasePresentedDocIDType)

## 12. `crm.Broker` → `CUESADCustomsRepresentative`

### 12.1. Структура XSD
CUESADCustomsRepresentative (RUDECLcat:SignatoryRepresentativeDetailsType)
├─ RUDECLcat:BrokerRegistryDocDetails (обяз.)
│ ├─ DocKindCode (0..1, 5 симв.)
│ ├─ CountryA2Code (0..1)
│ └─ RegistrationNumberId (обяз., 1..25)
└─ RUDECLcat:RepresentativeContractDetails (обяз.)
├─ PrDocumentName (0..1, 1..250)
├─ PrDocumentNumber (0..1, 1..50)
├─ PrDocumentDate (0..1, YYYY-MM-DD)
├─ DocStartDate (0..1)
├─ DocValidityDate (0..1)
└─ DocArchIdDetails (0..1, RFBasePresentedDocIDType)


### 12.2. Маппинг полей `crm.Broker`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `name` | — | — | ⚠️ | В XSD `CUESADCustomsRepresentative` — **подписант от брокера**, а не организация. Организация-брокер в XSD ДТ отдельным блоком не представлена. Если брокер = декларант, то `ESADout_CUDeclarant`. Если брокер — отдельное лицо, то его реквизиты идут в `BrokerRegistryDocDetails` + `RepresentativeContractDetails`. **Нужно уточнить, как в CRM моделируется брокер и декларант.** |
| `inn` | — | — | ⚠️ | См. выше |
| `kpp` | — | — | ⚠️ | См. выше |
| `ogrn` | — | — | ⚠️ | См. выше |
| `address` | — | — | ⚠️ | См. выше |
| `director` | — | — | ⚠️ | См. выше |
| `phone` | — | — | ⚠️ | См. выше |
| `email` | — | — | ⚠️ | См. выше |
| `contract_number` | `RepresentativeContractDetails/PrDocumentNumber` | `DocumentNumberType` | ⚠️ | В CRM — `CharField(50)`, в XSD 1..50 — ок |
| `contract_date` | `RepresentativeContractDetails/PrDocumentDate` | `DateCustType` | ⚠️ | — |
| — | `RepresentativeContractDetails/PrDocumentName` | `DocumentNameType` | ❌ | `"Договор таможенного представителя с декларантом"` |
| — | `BrokerRegistryDocDetails/RegistrationNumberId` | `Id25Type` (1..25) | ❌ | Рег. номер в реестре таможенных представителей |
| — | `BrokerRegistryDocDetails/DocKindCode` | `CustomsDocumentCodeType` (5) | ❌ | Код вида документа свидетельства |
| — | `BrokerRegistryDocDetails/CountryA2Code` | `CountryA2CodeType` | ❌ | `RU` |

### 12.3. Важное замечание

В `ESADout_CU.xsd` `CUESADCustomsRepresentative` имеет тип `RUDECLcat:SignatoryRepresentativeDetailsType`. Это **не организация-брокер**, а **подписант от брокера** — с `BrokerRegistryDocDetails` (свидетельство о включении в реестр) и `RepresentativeContractDetails` (договор с декларантом). Организация-брокер как таковая в XSD ДТ отдельным блоком не представлена.

**Вопросы для уточнения:**
1. В вашей CRM `Broker` — это организация (брокер) или физлицо-подписант?
2. Если `Broker` — организация, а подписант — отдельное физлицо, то в `CUESADCustomsRepresentative` должен идти подписант, а не организация.
3. Если `Broker` = декларант (ИП/ООО, которое подаёт ДТ), то `crm.Broker` должен мапиться в `ESADout_CUDeclarant`, а не в `CUESADCustomsRepresentative`.

## 13. `crm.Deal` → `ESADout_CUMainContractTerms` + `ESADout_CUConsigment`

### 13.1. Структура XSD
ESADout_CUMainContractTerms (CUESADMainContractTermsType)
├─ (из ContractCostType):
│ ├─ ContractCurrencyCode (0..1)
│ ├─ CurrencyQuantity (0..1)
│ ├─ ContractCurrencyRate (0..1)
│ ├─ TotalInvoiceAmount (0..1)
│ └─ TotalAmount (0..1)
├─ TradeCountryCode (0..1)
├─ RBCountryCode (0..1, РБ)
├─ DealFeatureCode (0..1, 2 симв.)
├─ DealNatureCode (0..1, 3 симв.)
└─ CUESADDeliveryTerms (0..1)
├─ DeliveryPlace (0..1)
├─ DeliveryTermsStringCode (0..1, 3 буквы)
└─ DeliveryTermsRBCode (0..1)


### 13.2. Маппинг полей `crm.Deal`

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `dt_number` | — | — | ⚠️ | Полный номер ДТ (`10000000/161226/0002489`). В XSD `GTDIDType` — `CustomsCode` + `RegistrationDate` + `GTDNumber` (1..7). **Нужно разбить** на 3 поля в `Declaration`, а не в `Deal` |
| `contract_number` | `RepresentativeContractDetails`? | — | ⚠️ | В `ESADout_CUMainContractTerms` нет `ContractNumber` напрямую. Есть `ForeignTradeContractDetails` в `ESADout_CUGoods` (0..∞), но там `DealPassportNumber` + `ForeignMainContractDetails` (`DocBaseType`). **Нужно уточнить**, куда идёт номер контракта (гр. 44 / `ForeignTradeContractDetails`) |
| `contract_date` | `ForeignTradeContractDetails/ForeignMainContractDetails/PrDocumentDate` | `DateCustType` | ❌ | См. выше |
| `amount` | — | — | ⚠️ | В XSD ДТ нет поля «сумма сделки». `TotalInvoiceAmount` (гр. 22) — это сумма по счёту, `TotalCustCost` (гр. 12) — таможенная стоимость. **Не мапить напрямую** |
| `work_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `closing_status` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `result_code` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `security_amount` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `security_deadline` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `checklist_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `payment_type` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `is_paid` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `invoice_number` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `payment_date` | — | — | ⚠️ | В XSD нет. **Не мапить** |
| `broker` | — | — | ⚠️ | См. раздел 12 |
| `company` | — | — | ⚠️ | В `Declaration` есть `sender`, `receiver`, `declarant_company`, `fin_responsible` — использовать их, а не `Deal.company` |

### 13.3. Что реально нужно для `ESADout_CUMainContractTerms`

Из `Declaration`:
- `trade_country` → `TradeCountryCode` (нужен код ISO alpha-2)
- `invoice_currency` → `ContractCurrencyCode`
- `currency_rate` → `ContractCurrencyRate`
- `invoice_amount` → `TotalInvoiceAmount`
- `deal_character` → 🔀 `DealFeatureCode` + `DealNatureCode` (разбить)
- `delivery_terms` → 🔀 `CUESADDeliveryTerms/DeliveryTermsStringCode` + `DeliveryPlace` (разбить)

---

## 14. `DeclarationItem` → вложенные блоки товара

### 14.1. `GoodsGroupDescription` (гр. 31 — группа товаров)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `description` (часть) | `GoodsGroupDescription/GoodsDescription` | `FreeText250Type` (1..∞) | ⚠️ | В XSD 1..∞ (не 0..1). Если группа одна — одно описание. Если несколько — несколько `GoodsDescription` |
| — | `GoodsGroupDescription/GroupNum` | `Count4Type` | ❌ | Порядковый номер группы (1..9999) |
| `manufacturer` | `GoodsGroupInformation/Manufacturer` | `NameType` | ❌ | Производитель |
| `manufacturer_inn` | `GoodsGroupInformation/ManufacturerINN` | `INNIDType` | ❌ | — |
| `manufacturer_kpp` | `GoodsGroupInformation/ManufacturerKPP` | `KPPCodeType` | ❌ | — |
| `manufacturer_okato` | `GoodsGroupInformation/ManufacturerOKATO` | `OKATOCodeType` | ❌ | — |
| `goods_standard` | `GoodsGroupInformation/GoodsStandard` | `GoodsArticulType` (1..50) | ❌ | — |
| `goods_mark` | `GoodsGroupInformation/GoodsMark` | `GoodsArticulType` | ❌ | — |
| `goods_model` | `GoodsGroupInformation/GoodsModel` | `GoodsArticulType` | ❌ | — |
| `goods_marking` | `GoodsGroupInformation/GoodsMarking` | `GoodsArticulType` | ❌ | — |
| `goods_sort` | `GoodsGroupInformation/GoodsSort` | `GoodsArticulType` | ❌ | — |
| `article_weight` | `GoodsGroupInformation/ArticleWeight` | `QuantityBasisType` | ❌ | — |
| `group_quantity` | `GoodsGroupInformation/GoodsGroupQuantity/GoodsQuantity` | `QuantityBasisType` | ⚠️ | — |
| `group_unit_code` | `GoodsGroupInformation/GoodsGroupQuantity/MeasureUnitQualifierCode` | `MeasureUnitQualifierCodeType` | ⚠️ | — |
| `group_unit_name` | `GoodsGroupInformation/GoodsGroupQuantity/MeasureUnitQualifierName` | `Text50Type` | ⚠️ | — |
| `drug_*` | `GoodsGroupInformation/DrugStartingMaterialDetails/*` | `DrugStartingMaterialDetailsType` | ❌ | Для лекарств (2025) |

### 14.2. `ESADGoodsPackaging` (грузовые места)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| — | `ESADGoodsPackaging/PakageQuantity` | `PakageNumberType` | ❌ | Общее количество грузовых мест |
| — | `ESADGoodsPackaging/PakageTypeCode` | `LetterIndicatorType` | ❌ | `0` — без упаковки; `1` — с упаковкой; `2` — без упаковки в оборудованных емкостях |
| — | `ESADGoodsPackaging/PackagePalleteInformation/InfoKindCode` | `LetterIndicatorType` | ❌ | `0` — упаковка; `1` — тара; `2` — груз; `3` — поддоны; `4` — индивидуальная упаковка |
| — | `ESADGoodsPackaging/PackagePalleteInformation/PalleteCode` | `PackageCodeType` | ❌ | `FX`, `5H` и т.д. |
| — | `ESADGoodsPackaging/PackagePalleteInformation/PalleteQuantity` | `PackagesQuantityType` | ❌ | — |

### 14.3. `ESADCustomsProcedure` (гр. 37)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `procedure` | 🔀 разбить на 3 поля: | — | ⚠️ | В CRM — строка `"10 00 000"` |
| `procedure_main_code` | `ESADCustomsProcedure/MainCustomsModeCode` | `CustomsModeCodeType` (2) | ❌ | `10` |
| `procedure_preceding_code` | `ESADCustomsProcedure/PrecedingCustomsModeCode` | `CustomsModeCodeType` (2) | ❌ | `00` |
| `procedure_transfer_feature` | `ESADCustomsProcedure/GoodsTransferFeature` | `GoodsTransferFeatureType` (3) | ❌ | `000` |

### 14.4. `Preferencii` (гр. 36)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| `preferences` | 🔀 разбить на 4 поля: | — | ⚠️ | В CRM — строка `"ОО"` |
| `preference_customs_tax` | `Preferencii/CustomsTax` | `Code2Type` | ❌ | `ОО` |
| `preference_customs_duty` | `Preferencii/CustomsDuty` | `Code2Type` | ❌ | `ОО` |
| `preference_excise` | `Preferencii/Excise` | `LetterIndicatorType` | ❌ | `-` |
| `preference_rate` | `Preferencii/Rate` | `Code2Type` | ❌ | `--` |

### 14.5. `ESADout_CUCustomsPaymentCalculation` (гр. 47)

| Поле CRM | XPath | Тип XSD | Статус | Прим. |
|---|---|---|---|---|
| — | `PaymentModeCode` | `CUCustomsPaymentCodeType` (4) | ❌ | `1010`, `3050` |
| — | `PaymentAmount` | `AmountType` | ❌ | — |
| — | `PaymentCurrencyCode` | `CurrencyN3CodeType` | ❌ | `643` |
| — | `TaxBase` | `QuantityBasisType` | ❌ | — |
| — | `TaxBaseCurrencyCode` | `CurrencyN3CodeType` | ❌ | `643` |
| — | `Rate` | `RateType` | ❌ | — |
| — | `RateTypeCode` | `LetterIndicatorType` | ❌ | `*` / `%` |
| — | `RateCurrencyCode` | `CurrencyN3CodeType` | ❌ | `643` |
| — | `RateUseDate` | `DateCustType` | ❌ | — |
| — | `PaymentCode` | `Code2Type` | ❌ | `ИУ` |

### 14.6. Пример из `ESAD0010.XML` (платёж)

```xml
<ESADout_CUCustomsPaymentCalculation>
  <catESAD_cu:PaymentModeCode>1010</catESAD_cu:PaymentModeCode>
  <catESAD_cu:PaymentAmount>2134</catESAD_cu:PaymentAmount>
  <catESAD_cu:PaymentCurrencyCode>643</catESAD_cu:PaymentCurrencyCode>
  <catESAD_cu:TaxBase>394441.08</catESAD_cu:TaxBase>
  <catESAD_cu:TaxBaseCurrencyCode>643</catESAD_cu:TaxBaseCurrencyCode>
  <catESAD_cu:Rate>2134</catESAD_cu:Rate>
  <catESAD_cu:RateTypeCode>*</catESAD_cu:RateTypeCode>
  <catESAD_cu:RateCurrencyCode>643</catESAD_cu:RateCurrencyCode>
  <catESAD_cu:RateUseDate>2026-12-16</catESAD_cu:RateUseDate>
  <catESAD_cu:PaymentCode>ИУ</catESAD_cu:PaymentCode>
</ESADout_CUCustomsPaymentCalculation>

