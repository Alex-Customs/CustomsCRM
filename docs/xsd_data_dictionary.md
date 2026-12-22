# Словарь данных XSD-схем ЕАЭС (ESADout_CU 5.28.0)

> Назначение: компактный справочник по загруженным XSD-схемам и реальным XML-примерам
> для разработки заполнителя таможенной декларации в CustomsCRM.
> Обновляется по мере поступления новых схем.

## 1. Карта документов

| Документ | Root element | DocumentModeID | Namespace | Base type | Обязательные дети |
|---|---|---|---|---|---|
| ДТ (ЭК/ИМ) | `ESADout_CU` | `1006107E` | `urn:customs.ru:Information:CustomsDocuments:ESADout_CU:5.28.0` | `cat_ru:BaseDocType` | `EECEDocHeaderAddInfo`, `CustomsProcedure`, `ESADout_CUGoodsShipment` |
| ДТС | `DTSout_CU` | `1006112E` | `urn:customs.ru:Information:CustomsDocuments:DTSout_CU:5.28.0` | `cat_ru:BaseDocType` | `FormDTS`, `CustomsCostMethodCode`, `DTSoutSeller`, `DTSoutBuyer`, `DTSout_CUGoodsCustomsCost` (1..∞), `DTSout_CUFilledPerson`, `DTSoutDeclarant`, `DeliveryTerms` |
| КТС | `KTSout_CU` | `1006113E` | `urn:customs.ru:Information:CustomsDocuments:KTSout_CU:5.28.0` | `cat_ru:BaseDocType` | `KTSNumber`, `CurrencyCode`, `Adjustment`, `ExecutionDate`, `KTSout_CUGoodsShipment`, `FilledPerson` |
| ПИ (предварительное уведомление) | `ESADoutP` | `1006808E` | `urn:customs.ru:Information:CustomsDocuments:ESADoutP:5.28.0` | `cat_ru:BaseDocType` | `DTCountryCode`, `CustomsProcedure`, `ESADGoodsShipmentP` |
| ДТС (внутри ED_Container, из примеров) | `DTSout` | `1006044E` | `urn:customs.ru:Information:CustomsDocuments:DTSout:5.28.0` | — | (см. примеры) |
| ED_Container (конверт) | `ED_Container` | `1006058E` | `urn:customs.ru:Information:ExchangeDocuments:ED_Container:5.24.0` | — | `cat_ru:DocumentID`, `ContainerDoc` (1..∞) |

### 1.1. Верхний уровень `ESADout_CUType`
ESADout_CU (@DocumentModeID="1006107E")
├─ cat_ru:DocumentID (обяз., 1..36)
├─ cat_ru:RefDocumentID (0..1)
├─ cat_ru:INNSign (0..1, 10–12 цифр)
├─ cat_ru:MCD_ID (0..1)
├─ EECEDocHeaderAddInfo (обяз.)
├─ CustomsProcedure (обяз., ИМ/ЭК)
├─ CustomsModeCode (0..1, 2 симв.)
├─ ElectronicDocumentSign (0..1, ЭД)
├─ DocUsageCode (0..1, 1..3)
├─ DeclarationKind (0..1, 3 симв.)
├─ SubsoilSign (0..1, 1 симв., РК)
├─ RegNumberDoc (0..1, РБ)
├─ ESADout_CUGoodsShipment (обяз.)
├─ RBTechMarK (0..1, РБ)
├─ FilledPerson (0..1)
├─ SignCertifPerson (0..1)
└─ CUESADCustomsRepresentative (0..1)


### 1.2. Верхний уровень `ESADout_CUGoodsShipmentType`
ESADout_CUGoodsShipment
├─ (из catESAD_cu:CUESADGoodsShipmentType):
│ ├─ OriginCountryName (0..1)
│ ├─ OriginCountryCode (0..1)
│ ├─ RBOriginCountryCode (0..1)
│ ├─ SpecificationNumber (0..1)
│ ├─ SpecificationListNumber (0..1)
│ ├─ TotalGoodsNumber (0..1)
│ ├─ TotalPackageNumber (0..1)
│ ├─ TotalSheetNumber (0..1)
│ ├─ TotalCustCost (0..1)
│ ├─ TotalCustomsValueAmount (0..1)
│ └─ CustCostCurrencyCode (0..1)
├─ ESADout_CUConsignor (0..1)
├─ ESADout_CUConsignee (0..1)
├─ ESADout_CUFinancialAdjustingResponsiblePerson (0..1)
├─ ESADout_CUDeclarant (обяз.)
├─ ESADout_CUGoodsLocation (0..1)
├─ ESADout_CUConsigment (0..1)
├─ ESADout_CUMainContractTerms (0..1)
├─ ESADout_CUGoods (1..∞, обяз.)
├─ ESADout_CUPayments (0..1)
└─ Guarantee (0..∞)


### 1.3. Товар `ESADout_CUGoodsType`
ESADout_CUGoods
├─ (из GoodsItemBaseType):
│ ├─ GoodsNumeric (обяз., 1..3 цифры, гр. 32)
│ ├─ GoodFeatures (0..1, 3 симв.)
│ ├─ GoodsDescription (0..4, до 250, гр. 31)
│ ├─ GrossWeightQuantity (0..1, гр. 35)
│ ├─ NetWeightQuantity (0..1, гр. 38)
│ ├─ NetWeightQuantity2 (0..1, гр. 38)
│ ├─ InvoicedCost (0..1, гр. 42)
│ ├─ InvoicedCurrencyCode (0..1)
│ ├─ InvoicedCurrencyQuantity (0..1)
│ ├─ InvoicedCurrencyRate (0..1)
│ ├─ InvoicedCurrencyDate (0..1)
│ ├─ CustomsCost (0..1, гр. 45)
│ ├─ StatisticalCost (0..1, гр. 46)
│ └─ TotalStatisticValueAmount (0..1)
├─ (из CUESADGoodsItemType):
│ ├─ GoodsTNVEDCode (0..1, гр. 33)
│ ├─ GoodsClassificationCode (0..1)
│ ├─ AdditionalSign (0..1)
│ ├─ IntellectPropertySign (0..1)
│ ├─ GoodsTraceabilityCode (0..1)
│ ├─ CIMSign (0..1)
│ ├─ RestrictionSign (0..∞, РК)
│ ├─ BeginPeriodDate / EndPeriodDate (0..1)
│ ├─ OriginCountryCode (0..1, гр. 34)
│ ├─ OriginCountryName (0..1)
│ ├─ RBOriginCountryCode (0..1)
│ ├─ PrefOriginCountry (0..1)
│ ├─ CustomsCostCorrectMethod (0..1, гр. 43)
│ ├─ GoodsAddTNVEDCode (0..1)
│ ├─ LicenseGoodsKindCode (0..1)
│ ├─ DeliveryTime / DeliveryTimeEND (0..1)
│ ├─ AdditionalSheetCount (0..1)
│ ├─ QuantityFact (0..1)
│ ├─ OilField (0..∞)
│ ├─ TNVEDContract (0..1, РК)
│ ├─ IPObjectRegistryNum (0..∞)
│ ├─ CUESADDeliveryTerms (0..∞)
│ ├─ ForeignTradeContractDetails (0..∞)
│ ├─ GoodsGroupDescription (0..∞) ← см. 1.4
│ ├─ Preferencii (0..1, гр. 36)
│ ├─ CIMIdDetails (0..1, гр. 31 эл. 10)
│ ├─ DTIdentificationMeansDetails (0..1, гр. 31 эл. 13)
│ ├─ GoodsTraceabilityMeasureDetails (0..1)
│ ├─ WoodCodeDetails (0..∞)
│ └─ GoodsSTZ (0..∞)
└─ (локально в ESADout_CU):
├─ LanguageGoods (0..1, RU)
├─ MilitaryProducts (0..1)
├─ CurrencyCode (0..1)
├─ ESADout_CUPresentedDocument (0..∞, гр. 44)
├─ ESADout_CUPrecedingDocument (0..∞, гр. 40)
├─ ESADout_CUCustomsPaymentCalculation (0..∞, гр. 47)
├─ ESADout_CUCustomsConditions (0..1)
├─ SupplementaryGoodsQuantity (0..1, гр. 41)
├─ SupplementaryGoodsQuantity1 (0..3, гр. 31 эл. 1)
├─ ESADGoodsPackaging (0..1)
├─ ESADGoodsQuota (0..1, гр. 39)
├─ ESADContainer (0..∞)
├─ ESADCustomsProcedure (0..1, гр. 37)
├─ ESADExcise (0..∞, гр. 31 эл. 4)
├─ ElectricalEnergReceived/Given (0..∞)
├─ GoodsAutomobile (0..∞)
├─ RBSupplementaryGoodsQuantity (0..1, РБ)
├─ TotalGrossMassMeasure (0..1)
├─ TotalNetMassMeasure (0..1)
├─ InvestmentGoodsIdDetails (0..1)
└─ DestinationCountryDetails (0..∞)


### 1.4. `GoodsGroupDescriptionType` и `GoodsGroupInformationType` (гр. 31)
GoodsGroupDescription
├─ GoodsDescription (1..∞, до 250, гр. 31)
├─ RKTNVED (0..1)
├─ ObjectOrdinal (0..1)
├─ ComponentNumber (0..1)
├─ GoodsGroupInformation (0..∞)
│ ├─ InfoDescription (0..4, артикул)
│ ├─ Manufacturer (0..1)
│ ├─ ManufacturerINN (0..1, 10–12)
│ ├─ ManufacturerKPP (0..1, 9 цифр)
│ ├─ ManufacturerOKATO (0..1, 5–11)
│ ├─ TradeMark (0..1)
│ ├─ ProductionPlaceName (0..1)
│ ├─ GoodsMark (0..1)
│ ├─ GoodsModel (0..1)
│ ├─ GoodsMarking (0..1)
│ ├─ GoodsStandard (0..1)
│ ├─ GoodsSort (0..1)
│ ├─ WoodDescriptionDetails (0..1)
│ ├─ Dimensions (0..1)
│ ├─ DateIssue (0..1)
│ ├─ SerialNumber (0..∞)
│ ├─ GoodsGroupQuantity (0..1)
│ ├─ ArticleWeight (0..1)
│ ├─ RecordId (0..1)
│ ├─ LineNum (0..1)
│ ├─ InvoicedCost (0..1)
│ ├─ LicenseGroup (0..∞)
│ └─ DrugStartingMaterialDetails (0..1) ← лекарства (новое 2025)
└─ GroupNum (0..1)


### 1.5. Платежи `ESADout_CUPaymentsType` (гр. 48, B)
ESADout_CUPayments
├─ ESADout_CUCustomsPayment (0..∞)
│ ├─ PaymentModeCode (обяз., 4 симв., гр. B)
│ ├─ PaymentAmount (обяз., ≥ 0)
│ ├─ PaymentCurrencyCode (0..1, цифр. 3)
│ ├─ CurrencyRate (0..1, до 4 знаков)
│ ├─ PaymentWayCode (0..1, 2 симв.)
│ ├─ PaymentDocument (0..1)
│ │ ├─ PrDocumentName / Number / Date (0..1)
│ │ ├─ PaymentDate (0..1)
│ │ └─ DocumentModeCode (0..1, 5 симв.)
│ ├─ UITN (0..1, 1–40)
│ ├─ xs:choice ← только ОДИН из:
│ │ ├─ RFOrganizationFeatures
│ │ ├─ RKOrganizationFeatures
│ │ ├─ RBOrganizationFeatures
│ │ ├─ RAOrganizationFeatures
│ │ └─ KGOrganizationFeatures
│ ├─ PersonId (0..1)
│ └─ IdentityCard (0..1)
└─ CUDelayPayments (0..∞)
├─ PaymentModeCode (обяз.)
├─ EndDate (0..1)
└─ PaymentSheduleDetails (0..1)
├─ ObjectOrdinal (обяз.)
└─ EndDate (обяз.)


### 1.6. Условия сделки `ESADout_CUMainContractTermsType`
ESADout_CUMainContractTerms
├─ ContractCurrencyCode (0..1, 3 буквы, гр. 22)
├─ CurrencyQuantity (0..1)
├─ ContractCurrencyRate (0..1, до 4 знаков, гр. 23)
├─ TotalInvoiceAmount (0..1, гр. 22)
├─ TotalAmount (0..1)
├─ TradeCountryCode (0..1, гр. 11)
├─ RBCountryCode (0..1, РБ)
├─ DealFeatureCode (0..1, 2 симв., гр. 24)
├─ DealNatureCode (0..1, 3 симв., гр. 24)
└─ CUESADDeliveryTerms (0..1, гр. 20)
├─ DeliveryPlace (0..1)
├─ DeliveryTermsStringCode (0..1, 3 буквы, Incoterms)
└─ DeliveryTermsRBCode (0..1)


### 1.7. Перевозка `ESADout_CUConsigmentType`
ESADout_CUConsigment
├─ ContainerIndicator (0..1, гр. 19)
├─ DispatchCountryCode (0..1, гр. 15)
├─ RBDispatchCountryCode (0..1)
├─ DispatchCountryName (0..1)
├─ DestinationCountryCode (0..1, гр. 17)
├─ DestinationCountryName (0..1)
├─ RBDestinationCountryCode (0..1)
├─ BorderCustomsOffice (0..∞, гр. 29)
├─ ESADout_CUDepartureArrivalTransport (0..1, гр. 18, 26)
│ ├─ TransportModeCode (0..1, 2 симв.)
│ ├─ TransportNationalityCode (0..1, 2 буквы)
│ ├─ TransportMeansQuantity (0..1)
│ ├─ MethodTransport (0..1, 1–4)
│ ├─ NameObject (0..∞)
│ └─ RUTransportMeans (0..∞)
│ ├─ TransportIdentifier (обяз.)
│ ├─ TransportMeansNationalityCode (обяз.)
│ └─ ActiveTransportIdentifier (0..1)
└─ ESADout_CUBorderTransport (0..1, гр. 21, 25)
└─ (та же структура)


### 1.8. Местонахождение `ESADout_CUGoodsLocationType` (гр. 30)
ESADout_CUGoodsLocation
├─ InformationTypeCode (0..1, гр. 30)
├─ CustomsOffice (0..1, 2/5/8 цифр)
├─ CustomsCountryCode (обяз., 2 буквы)
├─ LocationName (0..1)
├─ GoodsLocationPlace (0..1)
├─ GoodsLocationWarehouse (0..1)
│ ├─ PrDocumentName / Number / Date
│ ├─ PresentedDocumentModeCode (0..1)
│ ├─ DocStartDate / DocValidityDate (0..1)
├─ RegisterDocumentIdDetails (0..1)
├─ Transport (0..1)
│ ├─ TransporKind (обяз., 2 симв.)
│ └─ TransporIdentifier (1..∞)
└─ Address (0..1, RUScat_ru:RUAddressType)


### 1.9. Документы гр. 44 `CUPresentedDocumentsType`
ESADout_CUPresentedDocument
├─ PrDocumentName (0..1, до 250)
├─ PrDocumentNumber (0..1, до 50)
├─ PrDocumentDate (0..1)
├─ CustomsCode (0..1)
├─ CustomsControlZoneId (0..1)
├─ PresentedDocumentModeCode (обяз., 5 симв., классификатор)
├─ DocumentBeginActionsDate (0..1)
├─ DocumentEndActionsDate (0..1)
├─ TemporaryImportCode (0..1)
├─ TemporaryStorageImportDate (0..1)
├─ CustomsPaymentModeCodeType (0..1)
├─ SupplyStatus (0..1, "11" — опережающая поставка)
├─ CountryCode (0..1)
├─ TotalDocuments (0..1)
├─ PreferenciiCountryCode (0..1, РБ)
├─ PreferenciiDocID (0..1, РБ)
├─ ProcessingGoodsCostInfo (0..1)
├─ RecordID (0..1, для РФ)
├─ ExecutiveBodyID (0..1)
├─ ExecutiveName (0..2)
├─ LicenseGoods (0..1)
├─ GoodsNumeric (0..1)
├─ RFG44PresentedDocId (0..1, для РФ)
├─ TIRPageNumber (0..1)
├─ TIRHolderID (0..1)
├─ InformationSourceDetails (0..1)
│ ├─ InformationSourceName (0..1)
│ ├─ DetailsResourceId (обяз., 1..2048)
│ └─ EventDate (0..1)
├─ DocumentPresentingDetails (0..1)
│ ├─ DocPresentKindCode (0..1: 0/1/2/3)
│ ├─ PresentedDocumentModeCode (0..1)
│ ├─ DocPresentDate (0..1)
│ ├─ CustomsDocIdDetails (0..1, GTDIDType + Code)
│ ├─ DTMDocDetails (0..1)
│ ├─ TIRIdDetails (0..1, TIRSeries + TIRID)
│ ├─ OtherPrecedingDocId (0..1)
│ └─ OtherPrecedingDocDate (0..1)
└─ (из P … — см. 1.10)


### 1.10. `CustomsPaymentType` (локальный в ESADout_CU)
ESADout_CUCustomsPayment
├─ PaymentModeCode (обяз., 4 симв.)
├─ PaymentAmount (обяз.)
├─ PaymentCurrencyCode (0..1, цифр. 3)
├─ CurrencyRate (0..1)
├─ PaymentWayCode (0..1, 2 симв.)
├─ PaymentDocument (0..1)
│ ├─ PrDocumentName / Number / Date
│ ├─ PaymentDate (0..1)
│ └─ DocumentModeCode (0..1)
├─ UITN (0..1)
├─ xs:choice (только ОДИН из RF/RK/RB/RA/KG)
├─ PersonId (0..1)
└─ IdentityCard (0..1, RUScat_ru:RUIdentityCardType)

### 1.11. Организации и физические лица

#### `OrganizationBaseType` (cat_ru)
OrganizationBaseType
├─ OrganizationName (0..1, clt_ru:NameType — до 150)
├─ ShortName (0..1, clt_ru:ShortNameType — до 120)
├─ OrganizationLanguage (0..1, clt_ru:LanguageCodeType — [A-Z]{2})
└─ xs:choice (0..1) ← только ОДИН из:
├─ RFOrganizationFeatures (РФ)
├─ RKOrganizationFeatures (РК)
├─ RBOrganizationFeatures (РБ)
├─ RAOrganizationFeatures (РА)
└─ KGOrganizationFeatures (КГ)

**Все поля опциональны.** На практике для РФ заполняют `OrganizationName` + `RFOrganizationFeatures` (`OGRN`, `INN`, `KPP`). Для ИП — `OGRN` 15 цифр (ОГРНИП) + `INN` 12 цифр, для ООО — `OGRN` 13 + `INN` 10 + `KPP` 9.

#### `OrganizationType` (cat_ru)

OrganizationType : OrganizationBaseType
├─ OKPOID (0..1, clt_ru:OKPOIDType — до 10)
├─ OKATOCode (0..1, clt_ru:OKATOCodeType — 5..11 цифр)
├─ Address (0..1, cat_ru:AddressType)
└─ Contact (0..1, cat_ru:ContactType)


#### `CUOrganizationType` (cat_ru, устаревший, до АФ 5.14.3)

CUOrganizationType : OrganizationBaseType
├─ Address (0..1, cat_ru:AddressType)
├─ IdentityCard (0..1, cat_ru:IdentityCardType)
└─ Contact (0..1, cat_ru:ContactType)


> Для новых ДТ использовать `RUScat_ru:SubjectDetailsType` / `RUScat_ru:OrganizationType` (см. `RUSCommonAggregateTypes.xsd`), а не `cat_ru:CUOrganizationType`.

#### `PersonBaseType` (cat_ru)

PersonBaseType
├─ PersonSurname (0..1, clt_ru:NameType — до 150)
├─ PersonName (0..1, clt_ru:NameType — до 150)
├─ PersonMiddleName (0..1, clt_ru:NameType — до 150)
└─ PersonPost (0..1, clt_ru:PostType — до 250)


**Все поля опциональны.** Используется в `SigningDetailsType`, `ESADFilledPersonType`, `CUDriverInformationType`.

#### `IdentityCardType` (cat_ru, устаревший, до АФ 5.14.3)

IdentityCardType
├─ IdentityCardCode (0..1, clt_ru:IdentityCardCodeType — \d{2})
├─ IdentityCardName (0..1, clt_ru:IdentityCardNameType — до 15)
├─ IdentityCardSeries (0..1, clt_ru:IdentityCardSeriesType — до 11)
├─ IdentityCardNumber (0..1, clt_ru:IdentityCardNumberType — до 25)
├─ IdentityCardDate (0..1, clt_ru:DateCustType)
└─ OrganizationName (0..1, clt_ru:NameType)

> **Важно:** для актуальных ДТ используются:
> - `catESAD_cu:CUIdentityCardType` (в `DTSoutFilledPerson/IdentityCard`, `CUDriverInformationType`) — полный набор (есть `FullIdentityCardName`, `DocValidityDate`, `IssuerCode`, `AuthorityId`, `CountryCode`);
> - `RUScat_ru:RUIdentityCardType` (в `FilledPerson/SignatoryPersonIdentityDetails`) — код `RUIdentityCardCodeType` (`\d{2}|[A-Z]{2}\d{5}`).
> `cat_ru:IdentityCardType` — только для устаревших документов.

#### `DriverInformationType` (cat_ru, устаревший, до АФ 5.14.3)

DriverInformationType : PersonBaseType
├─ RegCountryCode (0..1, CountryA2CodeType)
└─ IdentityCard (обяз., cat_ru:IdentityCardType)


> Актуальный аналог — `catESAD_cu:CUDriverInformationType` (в `CUESADCommonAggregateTypesCust.xsd`), использует `catESAD_cu:CUIdentityCardType`.

#### `CUBranchDescriptionType` (cat_ru)

CUBranchDescriptionType
├─ OrganizationName (обяз., clt_ru:ShortNameType — до 120)
├─ Address (0..1, cat_ru:AddressType)
└─ xs:choice (0..1) ← только ОДИН из RF/RK/RB/RA/KG


Используется в `KTSCUConsignorType`/`KTSCUConsigneeType`/`KTSCUDeclarantType` (КТС) для обособленных подразделений.

#### `RFOrganizationFeaturesType` (cat_ru)

RFOrganizationFeaturesType
├─ OGRN (0..1, clt_ru:OGRNIDType — 13 или 15 цифр)
├─ INN (0..1, clt_ru:INNIDType — 10..12 цифр)
└─ KPP (0..1, clt_ru:KPPCodeType — 9 цифр)


**Все опциональны.** ОГРН 15 — ИП (ОГРНИП), ОГРН 13 — ЮЛ. ИНН 12 — ФЛ/ИП, ИНН 10 — ЮЛ. КПП — только для ЮЛ (у ИП нет).

#### `RKOrganizationFeaturesType` (cat_ru)

RKOrganizationFeaturesType
├─ BIN (0..1, clt_ru:BINType — 12 цифр)
├─ IIN (0..1, clt_ru:IINType — 12 цифр)
└─ ITN (0..1, cat_ru:ITNKZType) ← не загружен, для РК


#### `RBOrganizationFeaturesType`, `RAOrganizationFeaturesType`, `KGOrganizationFeaturesType`

> **Не загружены.** Используются только для РБ/РА/КГ. Для РФ не критичны.
> Ожидаемые поля (по аналогии с типами `RUSclt_ru`):
> - РБ: `UNP` (`UNPTtype`, 9 цифр), `OKPO` (`OKPOIDType`);
> - РА: `UNN` (`UNNType`, 8 цифр), `SocialServiceNumber` (`SocialServiceNumberType`, 10 цифр), `SocialServiceCertificate` (`SocialServiceCertificateType`, 10 симв.);
> - КГ: `KGINN` (`KGINNIDType`, 14 цифр), `KGOKPO` (`KGOKPOIDType`, 8 цифр).
> При необходимости — запросить фрагменты `CommonAggregateTypesCust.xsd`.

#### `SupplementaryQuantityType` (cat_ru)

SupplementaryQuantityType
├─ GoodsQuantity (обяз., clt_ru:QuantityBasisType — 24 цифры, 6 знаков, ≥ 0)
├─ MeasureUnitQualifierName (0..1, clt_ru:Text50Type)
└─ MeasureUnitQualifierCode (0..1, clt_ru:CodeVariable4Type — 1..4)


> **Отличие от `RUScat_ru:SupplementaryQuantityType`:** в `RUScat_ru` — `Quantity24point8Type` (8 знаков) и `MeasureUnitQualifierCodeType` (`[0-9A-Z]{2,3}|\d{3,4}`). В `cat_ru` — 6 знаков и `CodeVariable4Type`. Это влияет на валидацию:
> - `ESADout_CUGoods/SupplementaryGoodsQuantity` → `cat_ru:SupplementaryQuantityType` (6 знаков);
> - `GoodsGroupInformationType/GoodsGroupQuantity` → `catESAD_cu:SupplementaryQuantityType` → `RUScat_ru:Quantity24point8Type` (8 знаков);
> - `CUPrecedingDocumentType/SupplementaryGoodsQuantity` → `cat_ru:SupplementaryQuantityType` (6 знаков).

#### `TransportMeansBaseType` (cat_ru)

TransportMeansBaseType
├─ VIN (0..1, clt_ru:VINIDType — до 40)
├─ TransportKindCode (0..1, clt_ru:Code3Type — 3 симв.)
├─ TransportTypeName (0..1, clt_ru:Text150Type)
├─ TransportMarkCode (0..1, clt_ru:Code3Type — 3 симв.)
├─ TransportIdentifier (0..1, clt_ru:TransportMeansIDType — до 40)
├─ TransportMeansNationalityCode (0..1, clt_ru:CountryA2CodeType)
├─ ActiveTransportIdentifier (0..1, clt_ru:TransportMeansIDType — до 40)
└─ TransportRegNumber (0..1, clt_ru:CodeVariable20Type — для РБ)


**Все поля опциональны.** Из XML-примеров реально заполняются: `TransportIdentifier` (номер ТС), `TransportMeansNationalityCode` (страна регистрации), `ActiveTransportIdentifier` (для прицепа — номер тягача).

#### `SubjectBranchDetailsType` (RUScat_ru)

SubjectBranchDetailsType : RUScat_ru:SubjectDetailsType
└─ SubjectBranch (0..1, RUScat_ru:OrganizationType)


Используется как база для `ESADout_CUDeclarant`, `ESADout_CUConsignee`, `ESADout_CUConsignor` (через `RUDECLcat:GoodsShipmentSubjectDetailsType` и `RUDECLcat:AEODeclarantDetailsType`).

#### `UITN40Type` (cat_ru и RUScat_ru)

UITN40Type
├─ UITNCode (обяз.)
├─ CountryCode (0..1, CountryA2CodeType)


> В `RUScat_ru:UITN40Type` — `UITNCode` типа `RUSclt_ru:UITNCode40Type` (1..40). В `catESAD_cu:UITN40Type` — `UITNCode` типа `clt_ru:Text40Type` (1..40). Разные пространства имён, одинаковый смысл.

### 1.12. Сводная карта: где какой тип субъекта используется

| Контекст в ДТ | Тип | Базовый | Особенности |
|---|---|---|---|
| `ESADout_CUDeclarant` | `RUDECLcat:AEODeclarantDetailsType` | `RUScat_ru:SubjectBranchDetailsType` | + `AEORegistryIdDetails` (0..1) |
| `ESADout_CUConsignor` | `RUDECLcat:GoodsShipmentSubjectDetailsType` | `RUScat_ru:SubjectBranchDetailsType` | + `AEORegistryIdDetails`, `EqualIndicator`, `ExchangePostOfficeCode`, `SubjectAdditionalCode` |
| `ESADout_CUConsignee` | `RUDECLcat:GoodsShipmentSubjectDetailsType` | `RUScat_ru:SubjectBranchDetailsType` | то же |
| `ESADout_CUFinancialAdjustingResponsiblePerson` | `ESADout_CUFinancialAdjustingResponsiblePersonType` | `RUScat_ru:SubjectBranchDetailsType` | + `DeclarantEqualFlag` (0..1) |
| `FilledPerson` | `RUDECLcat:SignatoryPersonDetailsType` | (sequence) | `SigningDetails`, `SignatoryPersonIdentityDetails`, `QualificationCertificate`, `PowerOfAttorneyDetails` |
| `SignCertifPerson` | `RUDECLcat:SignCertifPersonType` | `cat_ru:PersonBaseType` | + `RFOrganizationFeatures`, `SNILS`, `OrganizationName`, `SertifName` |
| `CUESADCustomsRepresentative` | `RUDECLcat:SignatoryRepresentativeDetailsType` | (sequence) | `BrokerRegistryDocDetails`, `RepresentativeContractDetails` |
| `ESADout_CUGoodsLocation/Transport` | `catESAD_cu:CUTransportType` | (sequence) | `TransporKind`, `TransporIdentifier` (1..∞) |
| `ESADout_CUDepartureArrivalTransport` | `ESADout_CUDepartureArrivalTransportType` | `cat_ru:CUTransportMeansType` | + `TransportMeansQuantity`, `MethodTransport`, `NameObject`, `RUTransportMeans` |
| `ESADout_CUBorderTransport` | `ESADout_CUBorderTransportType` | `cat_ru:CUTransportMeansType` | то же |
| `RUTransportMeans` | `cat_ru:TransportMeansBaseType` | — | `TransportIdentifier`, `TransportMeansNationalityCode`, `ActiveTransportIdentifier`, ... |
| `GoodsAutomobile` | `catESAD_cu:AutomobileType` | `catESAD_cu:AutomobileBaseType` | + `IdentityCardNumber`, `CarCostInfo`, `EngineMaxPowerMeasure` (0..2), `PassedKilometerQuantity` |
| `DTSoutSeller` / `DTSoutBuyer` | `RUDECLcat:GoodsShipmentSubjectDetailsType` | `RUScat_ru:SubjectBranchDetailsType` | — |
| `DTSoutDeclarant` | `RUDECLcat:AEODeclarantDetailsType` | `RUScat_ru:SubjectBranchDetailsType` | — |
| `DTSoutFilledPerson` | `RUDECLcat:SignatoryPersonDetailsType` | — | — |
| `KTS CUConsignor/Consignee/Declarant` | `KTSout_CU:KTSCU*Type` | `RUScat_ru:SubjectDetailsType` | + `BranchDescription` (0..1) |
| `KTS FilledPerson` | `catESAD_cu:ESADFilledPersonType` | `cat_ru:PersonBaseType` | + `QualificationCertificate`, `AuthoritesDocument`, `IdentityCard`, `Contact` |
| `ESADoutP*` (ПИ) | `RUScat_ru:SubjectDetailsType` | `RUScat_ru:SubjectBaseDetailsType` | — |

### 1.13. Идентификаторы организаций и физлиц

| Поле | Тип | Ограничение | Где | Примеры из XML |
|---|---|---|---|---|
| `OGRN` | `clt_ru:OGRNIDType` | 13 или 15 цифр | `RFOrganizationFeatures/OGRN` | `326028000094791` (ИП, 15), `1110268000150` (ООО, 13) |
| `INN` | `clt_ru:INNIDType` | 10..12 цифр | `RFOrganizationFeatures/INN` | `026826555088` (ИП, 12), `0268056180` (ООО, 10) |
| `KPP` | `clt_ru:KPPCodeType` | 9 цифр | `RFOrganizationFeatures/KPP` | `026801001` |
| `BIN` | `clt_ru:BINType` | 12 цифр | `RKOrganizationFeatures/BIN` | — |
| `IIN` | `clt_ru:IINType` | 12 цифр | `RKOrganizationFeatures/IIN` | — |
| `ITN` | `cat_ru:ITNKZType` | (не загружен) | `RKOrganizationFeatures/ITN` | — |
| `UNP` | `clt_ru:UNPTtype` | 9 цифр | `RBOrganizationFeatures/UNP` | — |
| `UNN` | `clt_ru:UNNType` | 8 цифр | `RAOrganizationFeatures/UNN` | — |
| `SocialServiceNumber` | `clt_ru:SocialServiceNumberType` | 10 цифр | `RAOrganizationFeatures` | — |
| `SocialServiceCertificate` | `clt_ru:SocialServiceCertificateType` | 10 симв. | `RAOrganizationFeatures` | — |
| `KGINN` | `clt_ru:KGINNIDType` | 14 цифр | `KGOrganizationFeatures/KGINN` | — |
| `KGOKPO` | `clt_ru:KGOKPOIDType` | 8 цифр | `KGOrganizationFeatures/KGOKPO` | — |
| `OKPO` | `clt_ru:OKPOIDType` | до 10 | `OrganizationType/OKPOID` | — |
| `OKATO` | `clt_ru:OKATOCodeType` | 5..11 цифр | `OrganizationType/OKATOCode` | `63216000275` |
| `UITN` | `catESAD_cu:UITN40Type` | 1..40 | `SubjectBaseDetailsType/UITN` | — |
| `PersonId` | `RUSclt_ru:PersonIdType` | 1..20 | `SubjectDetailsType/PersonId` | — |
| `SNILS` | `clt_ru:Text40Type` | до 40 | `SignCertifPersonType/SNILS` | — |
| `IdentityCardCode` (РФ) | `RUSclt_ru:RUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` | `RUIdentityCardType/IdentityCardCode` | `RU01001` |
| `IdentityCardCode` (ЕАЭС) | `cltESAD_cu:CUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` | `CUIdentityCardType/IdentityCardCode` | `RU01001` |


## 2. Карта «граф ДТ → XPath»

| Гр. | XPath (относительно `ESADout_CU`) | Тип | Прим. |
|---|---|---|---|
| 1 (ИМ/ЭК) | `CustomsProcedure` | `CUCustomsProcedureType` | ИМ/ЭК |
| 1 (код проц.) | `CustomsModeCode` | `CustomsModeCodeType` | 2 симв. |
| 1 (ЭД) | `ElectronicDocumentSign` | `Code2Type` | ЭД |
| 1 (СД) | `DocUsageCode` | `CodeVariable3Type` | СД |
| 7 | `DeclarationKind` | `CustomsDeclarationKindType` | 3 симв. |
| 11 | `ESADout_CUGoodsShipment/ESADout_CUMainContractTerms/TradeCountryCode` | `CountryA2CodeType` | — |
| 14 | `ESADout_CUGoodsShipment/ESADout_CUDeclarant` | `AEODeclarantDetailsType` | — |
| 15 | `.../ESADout_CUConsigment/DispatchCountryCode` | `CountryA2CodeType` | — |
| 15a | `.../ESADout_CUConsigment/DispatchCountryName` | `CountryNameType` | — |
| 17 | `.../ESADout_CUConsigment/DestinationCountryCode` | `CountryA2CodeType` | — |
| 17a | `.../ESADout_CUConsigment/DestinationCountryName` | `CountryNameType` | — |
| 18 | `.../ESADout_CUConsigment/ESADout_CUDepartureArrivalTransport` | `ESADout_CUDepartureArrivalTransportType` | — |
| 19 | `.../ESADout_CUConsigment/ContainerIndicator` | `IndicatorType` | 0/1 |
| 20 | `.../ESADout_CUMainContractTerms/CUESADDeliveryTerms` | `DeliveryTermsType` | — |
| 21 | `.../ESADout_CUConsigment/ESADout_CUBorderTransport` | `ESADout_CUBorderTransportType` | — |
| 22 | `.../ESADout_CUMainContractTerms/ContractCurrencyCode`, `ContractCurrencyRate`, `TotalInvoiceAmount` | — | — |
| 23 | `.../ESADout_CUMainContractTerms/ContractCurrencyRate` | `CurrencyRateType` | — |
| 24 | `.../ESADout_CUMainContractTerms/DealFeatureCode`, `DealNatureCode` | — | — |
| 25 | `.../ESADout_CUConsigment/ESADout_CUBorderTransport` | — | — |
| 26 | `.../ESADout_CUConsigment/ESADout_CUDepartureArrivalTransport` | — | — |
| 29 | `.../ESADout_CUConsigment/BorderCustomsOffice` | `CUCustomsType` | — |
| 30 | `ESADout_CUGoodsShipment/ESADout_CUGoodsLocation` | `ESADout_CUGoodsLocationType` | — |
| 31 | `.../ESADout_CUGoods/catESAD_cu:GoodsDescription` + `GoodsGroupDescription` | — | — |
| 32 | `.../ESADout_CUGoods/catESAD_cu:GoodsNumeric` | `Count3Type` | — |
| 33 | `.../ESADout_CUGoods/catESAD_cu:GoodsTNVEDCode` | `CUGoodsNomenclatuerCodeType` | 4/6/8/10 цифр |
| 34 | `.../ESADout_CUGoods/catESAD_cu:OriginCountryCode` | `CountryA2CodeType` | — |
| 35 | `.../ESADout_CUGoods/catESAD_cu:GrossWeightQuantity` | `QuantityBasisType` | — |
| 36 | `.../ESADout_CUGoods/catESAD_cu:Preferencii` | `CUPreferenciiType` | — |
| 37 | `.../ESADout_CUGoods/ESADCustomsProcedure` | `ESADCustomsProcedureType` | — |
| 38 | `.../ESADout_CUGoods/catESAD_cu:NetWeightQuantity` | `QuantityBasisType` | — |
| 39 | `.../ESADout_CUGoods/ESADGoodsQuota` | `ESADGoodsQuotaType` | — |
| 40 | `.../ESADout_CUGoods/ESADout_CUPrecedingDocument` | `CUPrecedingDocumentType` | — |
| 41 | `.../ESADout_CUGoods/SupplementaryGoodsQuantity` | `SupplementaryQuantityType` | — |
| 42 | `.../ESADout_CUGoods/catESAD_cu:InvoicedCost` | `AmountType` | — |
| 43 | `.../ESADout_CUGoods/catESAD_cu:CustomsCostCorrectMethod` | `CustomsCostAppraiseMethodType` | 1 симв. |
| 44 | `.../ESADout_CUGoods/ESADout_CUPresentedDocument` | `CUPresentedDocumentsType` | — |
| 45 | `.../ESADout_CUGoods/catESAD_cu:CustomsCost` | `AmountType` | — |
| 46 | `.../ESADout_CUGoods/catESAD_cu:StatisticalCost` | `AmountType` | — |
| 47 | `.../ESADout_CUGoods/ESADout_CUCustomsPaymentCalculation` | `CUCustomsPaymentCalculationType` | — |
| 48 | `ESADout_CUGoodsShipment/ESADout_CUPayments/CUDelayPayments` | `CUDelayPaymentsType` | — |
| 52 | `ESADout_CUGoodsShipment/Guarantee` | `CUGuaranteeType` | — |
| B | `ESADout_CUGoodsShipment/ESADout_CUPayments/ESADout_CUCustomsPayment` | `CustomsPaymentType` | — |

## 3. Карта leaf-типов (валидаторы для CRM)

### 3.1. Строки/коды

| Тип | Ограничение | Где используется |
|---|---|---|
| `Code2Type` | ровно 2 | `ElectronicDocumentSign`, `DealFeatureCode`, `PaymentWayCode` |
| `Code3Type` | ровно 3 | `GoodFeatures`, `RBCountryCode`, `DealNatureCode` |
| `Code4Type` | ровно 4 | `LicenseGoodsKindCode` |
| `CodeVariable2Type` | 1–2 | `PrecedingDocumentOrdinalId`, `AddNumberPart` |
| `CodeVariable3Type` | 1–3 | `DocUsageCode`, `ReregistrationCode` |
| `CodeVariable4Type` | 1–4 | `cat_ru:SupplementaryQuantityType/MeasureUnitQualifierCode`, `GoodsAddTNVEDCode` (в DTS) |
| `CodeVariable6Type` | 1–6 | `PreferenciiDocID`, `QualificationCertificate` |
| `CodeVariable7Type` | 1–7 | `IssuerCode` (в `CUIdentityCardType`, `RUIdentityCardType`) |
| `CodeVariable10Type` | 1–10 | `ContainerCharacteristicCode`, `EDocCode` (в `BasePresentedDocDetailsType`) |
| `CodeVariable20Type` | 1–20 | `AuthorityId`, `TransportRegNumber`, `AddressKindCode`, `KLADR` |
| `CountryA2CodeType` | `[A-Z]{2}\|00\|99` | `OriginCountryCode`, `TradeCountryCode`, `DestinationCountryCode`, `DispatchCountryCode`, `TransportMeansNationalityCode` |
| `CountryA3CodeType` | `[A-Z]{3}` | — (в ДТ не используется) |
| `CountryN3CodeType` | `\d{3}` | `CustomsCountryCode` (в `CUCustomsType`) |
| `CurrencyA3CodeType` | ровно 3 | `ContractCurrencyCode`, `InvoicedCurrencyCode`, `CustCostCurrencyCode`, `CurrencyCode` (в `DTSout`) |
| `CurrencyN3CodeType` | `\d{3}` | `PaymentCurrencyCode`, `TaxBaseCurrencyCode` (в `DTS`/`KTS`) |
| `CustomsCodeType` | 2/5/8 цифр | `CustomsOffice`, `CustomsCode` |
| `CustomsDocumentCodeType` | ровно 5 | `PresentedDocumentModeCode`, `DocKindCode`, `DocumentModeCode` |
| `CUCustomsPaymentCodeType` | ровно 4 | `PaymentModeCode` (в `CUCustomsPaymentCalculationType`, `ESADout_CUCustomsPaymentType`) |
| `CustomsPaymentCodeType` | 1–4 | `PaymentModeCode` (в `CUDelayPaymentsType`, `CUCustomsPaymentType` в `ESADoutP`) |
| `LanguageCodeType` | `[A-Z]{2}` | `LanguageGoods`, `OrganizationLanguage`, `EECEDocHeaderAddInfo/LanguageCode` |
| `MeasureUnitQualifierCodeType` | `[0-9A-Z]{2,3}\|\d{3,4}` | `RUScat_ru:SupplementaryQuantityType/MeasureUnitQualifierCode`, `UnifiedPhysicalMeasureType` |
| `DocumentModeIDType` | 1–30 | `DocumentModeID` (fixed на каждом корне) |
| `DocumentIDType` | 1–36 | `DocumentID`, `RecordID`, `RefDocumentID`, `MCD_ID`, `ExecutiveBodyID` |
| `DocumentNameType` | 1–250 | `PrDocumentName` |
| `DocumentNumberType` | 1–50 | `PrDocumentNumber`, `DocId`, `RegNumberDocument` |
| `GTDIDType` | 1–7 | `GTDNumber` |
| `INNIDType` | 10–12 | `INN`, `ManufacturerINN` |
| `OGRNIDType` | 13 или 15 | `OGRN` |
| `KPPCodeType` | 9 цифр | `KPP`, `ManufacturerKPP` |
| `BICIDType` | 9 цифр | `BIC` |
| `AccountType` | ровно 20 цифр | банк. счёт РФ |
| `ForeignAccountType` | 1–50 | иностр. счёт |
| `VINIDType` | 1–40 | `VINID`, `VIN` |
| `ContainerIdentityType` | 1–17 | `ContainerIdentificaror`, `ContainerNumber` |
| `TransportMeansIDType` | 1–40 | `TransportIdentifier`, `ActiveTransportIdentifier`, `FirstTrailerRegId`, `SecondTrailerRegId` |
| `TransportStateSignIDType` | 1–13 | `TransportMeansRegIdNumber` |
| `PhoneNumberType` | 1–24 | `Phone`, `Fax`, `Telex` |
| `Text40Type` | 1–40 | `IdentityCardName` (в `CUIdentityCardType`), `House`, `Room`, `SNILS` |
| `Text50Type` | 1–50 | `SerialNumber`, `RegNumberDocument`, `ContainerCharacteristicCode` (в `CUDelayPayments`), `GoodsNumericLic` |
| `Text150Type` | 1–150 | `BusinessEntityTypeName`, `TransportTypeName`, `ExecutiveName` |
| `FreeText250Type` | 1–250 | `GoodsDescription`, `FullIdentityCardName`, `MarkDescription` |
| `FreeText500Type` | 1–500 | `AddressText` (в `RUAddressType`), `OrganizationName` (в `RUOrganizationBaseType`), `InformationSourceName` |
| `NameType` | 1–150 | `OrganizationName`, `Manufacturer`, `PersonSurname`, `PersonName`, `PersonMiddleName`, `GoodsManufacturer` |
| `ShortNameType` | 1–120 | `OrganizationBaseType/ShortName`, `CUBranchDescriptionType/OrganizationName` |
| `PostType` | 1–250 | `PersonBaseType/PersonPost` |
| `IdentityCardNameType` | 1–15 | `cat_ru:IdentityCardType/IdentityCardName` (устар., до АФ 5.14.3). Для актуального `CUIdentityCardType` — `Text40Type` |
| `IdentityCardSeriesType` | 1–11 | `IdentityCardSeries` |
| `IdentityCardNumberType` | 1–25 | `IdentityCardNumber` |
| `IdentityCardCodeType` | `\d{2}` | `cat_ru:IdentityCardType/IdentityCardCode` (устар.) |
| `RUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` | `RUIdentityCardType/IdentityCardCode` (актуальный для РФ) |
| `CUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` | `CUIdentityCardType/IdentityCardCode` (актуальный для ЕАЭС) |
| `OKPOIDType` | 1–10 | `OrganizationType/OKPOID` |
| `OKATOCodeType` | `\d{5,11}` | `OrganizationType/OKATOCode`, `ManufacturerOKATO` |
| `ITNKZType` | не загружен | `RKOrganizationFeatures/ITN` (РК) |
| `UITNCode40Type` | 1–40 | `RUScat_ru:UITN40Type/UITNCode` |
| `BankIdType` | `\d{9}\|[A-Z]{6}[A-Z0-9]{2}\|[A-Z]{6}[A-Z0-9]{5}` | `RUDECLcat:PaymentGuaranteeDetailsType/BankId` |

> Примечание: `UITNCode` в `catESAD_cu:UITN40Type` имеет тип `clt_ru:Text40Type` (1–40), в `RUScat_ru:UITN40Type` — `RUSclt_ru:UITNCode40Type` (1–40). Разные пространства имён, одинаковое ограничение.

### 3.2. Числа/количества

| Тип | Ограничение | Прим. |
|---|---|---|
| `AmountType` | 20 цифр, 2 знака, может быть < 0 | деньги: `InvoicedCost`, `CustomsCost`, `StatisticalCost`, `TotalInvoiceAmount`, `PaymentAmount`, `TotalCustCost` |
| `QuantityBasisType` | 24 цифры, 6 знаков, ≥ 0 | `cat_ru:SupplementaryQuantityType/GoodsQuantity`, `GoodsItemBaseType/GrossWeightQuantity`, `NetWeightQuantity`, `NetWeightQuantity2`, `CUPrecedingDocumentType/NetWeightQuantity`, `NetWeight`, `GoodsQuantity` (в `GoodsGroupQuantity` — через `RUScat_ru:Quantity24point8Type`, см. ниже) |
| `QuantityBasis0Type` | 24 цифры, 6 знаков, ≥ 0.000001 | строго > 0: `GoodsQuantity` в `SupplementaryQuantityType` из `RUScat_ru`? — нет, там `Quantity24point8Type`. В `cat_ru` — `QuantityBasis0Type` для `QuantityFact`? — нет, там `QuantityBasisType`. См. таблицу ниже. |
| `Quantity24point8Type` (RUSclt_ru) | 24 цифры, 8 знаков, ≥ 0 | `RUScat_ru:SupplementaryQuantityType/GoodsQuantity`, `catESAD_cu:SupplementaryQuantityType/GoodsQuantity`, `DTSSupplementaryQuantityType/GoodsQuantity` |
| `CurrencyRateType` | 11 цифр, 4 знака, ≥ 0 | курс: `ContractCurrencyRate`, `InvoicedCurrencyRate`, `DealCurrencyRate` (в `DTS`), `DealCurrencyRate` (в `DTS3Method1`) |
| `Quantity14point2Type` | 14 цифр, 2 знака, ≥ 0 | — |
| `Quantity18point3Type` | 18 цифр, 3 знака, ≥ 0 | — |
| `Quantity4point2Type` | 4 цифры, 2 знака, ≥ 0 | `TariffRate` (в `CUCustomsPaymentCalculationType`) |
| `Count3Type` | 1–3 цифр, ≥ 0 | `GoodsNumeric` (в `GoodsItemBaseType`), `TotalGoodsNumber`, `ObjectOrdinal`, `GoodsNumeric` (в `CUESADGoodsItemType`), `GoodsNumeric` (в `CUESADGoodsShipmentType`) |
| `Count5Type` | 1–5 цифр, ≥ 1 | `TransportMeansQuantity`, `RecNumber`, `LineNum` |
| `Count6Type` | 1–6 цифр, ≥ 1 | `CurrencyQuantity`, `InvoicedCurrencyQuantity` |
| `Count2Type` | 1–2 цифр, ≥ 1 | `KTSNumber`, `TIRPageNumber` |
| `Count4Type` | 1–4 цифр, ≥ 1 | `NumberDays` (в `CUCustomsPaymentCalculationType`, `CalculationType`) |
| `Count8Type` | 1–8 цифр, ≥ 1 | — |
| `Count10Type` | 1–10 цифр, ≥ 1 | — |
| `Count19Type` | 1–19 цифр, ≥ 1 | `ComponentId` |
| `PakageNumberType` | до 8 цифр, 0 знаков, ≥ 0 | `TotalPackageNumber`, `PakageQuantity`, `PakagePartQuantity`, `TotalGoodsNumber` (в `ESADGoodsShipmentPType`) |
| `PackagesQuantityType` | до 8 цифр, ≥ 0 | `PalleteQuantity` |
| `Quantity2Type` | до 2 цифр, ≥ 0 | `DeadlineMonth`, `ScaleNumber` (в `ExchangeRateWithCurrencyA3Type`) |
| `Quantity8Type` | до 8 цифр, ≥ 0 | `ContainerQuantity` |
| `Quantity11Type` | до 11 цифр, ≥ 0 | — (в `WarehouseDetailsType` — `TotalAreaMeasure`) |
| `ProcentNumericType` | 0–100, 2 знака | `PostponementProcent` (в `ESADCommonOfficialMarkType`) |
| `RateType` | 12 цифр, 6 знаков | `Rate` в платежах (`CUCustomsPaymentCalculationType`, `CalculationType`) |
| `WeightingFactorType` | 9 цифр, 3 знака, ≥ 0 | `WeightingFactor`, `WeightingFactor2`, `WeightingFactor3` |
| `EngineVolumeType` | 6 цифр, 0 знаков, ≥ 0 | `EngineVolumeQuanity` (в `AutomobileBaseType` из `catESAD_cu`) |
| `EnginePowerQuanityType` | 9 цифр, 2 знака, ≥ 0 | — (в `AutomobileBaseType` из `cat_ru` — `EngineVolumeQuanity` типа `EngineVolumeType`) |
| `Numeric1Type` | 0–9, 0 знаков | `MethodTransport`, `TemporaryImportCode`, `PrecedingDocumentID`, `ComparisonOperationsSign` |
| `DigitalIndicatorType` | -9..9, 0 знаков | `FormDTS` (1/2/3), `SheetPartNumeric`, `CountryCodeIndicator` |
| `PIRegNumberType` | (composite) | `PrecedingDocumentType/PIDocumentNumber` |
| `Amount20point4Type` | 20 цифр, 4 знака, ≥ 0 | (в `RUSCommonLeafTypes.xsd`) |
| `RUCurrencyRateType` | 20 цифр, 4 знака, ≥ 0 | `ExchangeRateWithCurrencyA3Type/CurrencyRate` |
| `Quantity19point2Type` | 19 цифр, 2 знака, ≥ 0 | — (в `RUSCommonLeafTypes.xsd`) |


### 3.3. Дата/время

| Тип | Формат |
|---|---|
| `DateCustType` | `YYYY-MM-DD` |
| `DateTimeCustType` | `YYYY-MM-DDThh:mm:ss` |
| `DateYearCustType` | `YYYY` |
| `TimeCustType` | `hh:mm:ss` |
| `MonthYearType` | `YYYY-MM` |

### 3.4. Индикаторы

| Тип | Значения |
|---|---|
| `IndicatorType` | `true` / `false` |
| `LetterIndicatorType` | 1 символ |
| `DigitalIndicatorType` | -9..9, 0 знаков |

### 3.5. Специальные

| Тип | Ограничение |
|---|---|
| `CUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` |
| `RUIdentityCardCodeType` | `\d{2}\|[A-Z]{2}\d{5}` |
| `IPORegistryNumberType` | `(\d{1,4})\|(\d{5}/[А-Я]{2}-\d{6})\|(\d{5}/\d{6}/\d{2}-[А-Я]{2}-\d{6})\|(\d{5}/\d{5}-\d{3}/[А-Я]{2}-\d{6})\|(\d{5}/[А-Я]{2}-\d{4}-\d{6})` |
| `VisualIdentifierCIMType` | `[A-Z]{2}-[A-Z0-9]{6}-[A-Z0-9]{10}` |
| `VehicleEPassportIdType` | `[1-3][0-9]{3}0[1-4][0-9]{9}` |
| `BankIdType` | `\d{9}\|[A-Z]{6}[A-Z0-9]{2}\|[A-Z]{6}[A-Z0-9]{5}` |
| `EDocCodeType` | `R(\.[A-Z]{2}\.[A-Z]{2}\.[0-9]{2})?\.[0-9]{3}` |
| `InfEnvelopeCodeType` | `P\.[A-Z]{2}\.[0-9]{2}\.MSG\.[0-9]{3}` |
| `LocationCodeType` | `[A-Z]{3}\|[А-Я]{3}\|[0-9A-Z]{5}` |
| `UITNCode40Type` | 1–40 симв. |
| `TNVEDContractType` | `[0-9]{9}\|[0-9]{10}` |
| `SeriesCodeType` | `[А-Я]{2}` |

## 4. Классификаторы (справочники CRM)

| Классификатор | Код типа | Длина | Где | Примеры из XML |
|---|---|---|---|---|
| Виды таможенных процедур | `CustomsModeCodeType` | 2 | `CustomsModeCode` | `10`, `00` |
| Особенности декларирования | `CustomsDeclarationKindType` | 3 | `DeclarationKind` | — |
| Характер сделки | `DealNatureCodeType` | 3 | `DealNatureCode` | `010` |
| Особенность сделки | `Code2Type` | 2 | `DealFeatureCode` | `00`, `06` |
| Виды платежей | `CUCustomsPaymentCodeType` | 4 | `PaymentModeCode` | `1010`, `3050` |
| Виды документов | `CustomsDocumentCodeType` | 5 | `PresentedDocumentModeCode` | `01207`, `02015`, `03011`, `04011`, `04021`, `04131`, `03031`, `09023`, `06011`, `11003` |
| Страны (alpha-2) | `CountryA2CodeType` | 2 | `CountryCode` | `RU`, `PL`, `AZ` |
| Валюты (alpha-3) | `CurrencyA3CodeType` | 3 | `ContractCurrencyCode` | `EUR`, `RUB`, `USD` |
| Валюты (numeric) | `CurrencyN3CodeType` | 3 | `PaymentCurrencyCode` | `643` (RUB) |
| ТН ВЭД | `CUGoodsNomenclatuerCodeType` | 4/6/8/10 | `GoodsTNVEDCode` | `1204009000`, `1103139000` |
| Ед. измерения | `MeasureUnitQualifierCodeType` | 2–3 или 3–4 | `MeasureUnitQualifierCode` | `168` (Т), `166` (КГ) |
| Виды транспорта | `TransportModeCodeType` | 2 | `TransportModeCode` | `31` (авто) |
| Упаковка | `PackageCodeType` | 2 | `PalleteCode` | `FX`, `5H` |
| Виды документов, удостоверяющих личность | `CUIdentityCardCodeType` | 7 | `IdentityCardCode` | `RU01001` |
| Методы таможенной стоимости | `CustomsCostAppraiseMethodType` | 1 | `CustomsCostCorrectMethod` | `1` |
| Вид ставки | `LetterIndicatorType` | 1 | `RateTypeCode` | `*`, `%`, `S` |
| Особенность уплаты | `Code2Type` | 2 | `PaymentCode` | `ИУ` |

## 5. Ловушки при генерации

| # | Ловушка | Где |
|---|---|---|
| 1 | `xs:choice` — только один из `RF/RK/RB/RA/KGOrganizationFeatures` | `CustomsPaymentType`, `CUESADCustomsRepresentativeType`, `KTSPaymentDocumentType`, `CUBranchDescriptionType`, `RUOrganizationBaseType` |
| 2 | `xs:choice` — ровно один из `DTSMethod1/DTSMethod236/DTSMethod46/DTSMethod56` | `DTS_CUCustomsCostCalculationType` |
| 3 | `xs:choice` — ровно один из `RF/RK/RB` | `KTSPaymentDocumentType` |
| 4 | Опечатка `CounryName` (не `CountryName`) | `RUAddressType`, `ManufacturerAddressType` |
| 5 | `DocumentModeID` fixed: `1006107E` (ДТ), `1006112E` (ДТС), `1006113E` (КТС), `1006808E` (ПИ), `1006044E` (DTSout), `1006058E` (ED_Container) | корни |
| 6 | `ESADout_CUGoods` — `minOccurs=1`, `maxOccurs=unbounded` | `ESADout_CUGoodsShipmentType` |
| 7 | `SupplementaryGoodsQuantity1` — `maxOccurs=3` | `ESADout_CUGoodsType` |
| 8 | `GoodsDescription` в `GoodsItemBaseType` — `maxOccurs=4` | товар |
| 9 | `GoodsDescription` в `GoodsGroupDescriptionType` — `maxOccurs=unbounded` | группа |
| 10 | `GoodsDescription` в `GoodsGroupInformationType` — `maxOccurs=4` | группа |
| 11 | `ESADExcise` — `maxOccurs=unbounded` | товар |
| 12 | `CUPrecedingDocumentType/SupplementaryGoodsQuantity` — `maxOccurs=2` | товар |
| 13 | `DTIdentificationMeansDetailsType/IdentificationMeansDetails` — `maxOccurs=6` | товар |
| 14 | `IdentificationMeansDataUnitDetails` — `maxOccurs=unbounded` | `IdentificationMeansItemDetailsType` |
| 15 | `ESADout_CUGoodsLocationType/CustomsCountryCode` — обяз., но `CustomsOffice` опционален | гр. 30 |
| 16 | Порядок элементов `xs:sequence` строгий | везде — использовать JAXB/xsd2code |
| 17 | `ESAD0010.XML`/`ESAD0004.XML`/`ESAD0002.XML` — реальные ДТ, использовать как эталоны | — |
| 18 | `DTSout` внутри `ED_Container` имеет `DocumentModeID="1006044E"`, а `DTSout_CU.xsd` — `1006112E`. Это **разные** документы! | — |
| 19 | `FormDTS` в `DTSout_CU.xsd` — 1 (ДТС-1), 2 (ДТС-2). В примерах `FormDTS=3` — вероятно, ДТС-3 (новая форма с 2025?) | — |
| 20 | В примерах `DTSout` — `DTS3Method1`, `DTS3Method1AdditionalSum` (префикс `DTS3`), а в схеме — `DTSMethod1`/`Method1AdditionalSum`. Разные пространства имён: `cat_EDTS_ru` (RUESADDTS) vs `cat_EDTS_cu` | — |
| 21 | В примерах `ESADout_CUPresentedDocument/DocumentPresentingDetails` использует `RUDECLcat:DocPresentKindCode`, `RUDECLcat:PresentedDocumentModeCode`, `RUDECLcat:CustomsDocIdDetails` | — |
| 22 | В примерах `FilledPerson/PowerOfAttorneyDetails` — `RUDECLcat:PowerOfAttorneyDetails` с `DocStartDate`/`DocValidityDate`/`DocKindCode` | — |
| 23 | В примерах `ESADout_CUCustomsPaymentCalculation` использует `catESAD_cu:PaymentModeCode`, `PaymentAmount`, `TaxBase`, `Rate`, `RateTypeCode`, `RateCurrencyCode`, `RateUseDate`, `PaymentCode` | — |
| 24 | В примерах `ESADout_CUPayments/ESADout_CUCustomsPayment` — упрощённая структура (без `PaymentDocument`, `PaymentWayCode`) + `RFOrganizationFeatures/INN` | — |
| 25 | `xs:choice` в `OrganizationBaseType` — только ОДИН из `RF/RK/RB/RA/KGOrganizationFeatures` | `cat_ru:OrganizationBaseType` |
| 26 | `xs:choice` в `CUBranchDescriptionType` — только ОДИН из `RF/RK/RB/RA/KG` | `cat_ru:CUBranchDescriptionType` |
| 27 | `SupplementaryQuantityType` в `cat_ru` — 6 знаков (`QuantityBasisType`), а в `RUScat_ru` — 8 знаков (`Quantity24point8Type`). Разные ограничения! | `ESADout_CUGoods/SupplementaryGoodsQuantity` (6) vs `GoodsGroupQuantity` (8) |
| 28 | `MeasureUnitQualifierCode` в `cat_ru:SupplementaryQuantityType` — `CodeVariable4Type` (1..4), а в `RUScat_ru:SupplementaryQuantityType` — `MeasureUnitQualifierCodeType` (`[0-9A-Z]{2,3}\|\d{3,4}`). Разные ограничения! | — |
| 29 | `cat_ru:IdentityCardType` (устар., до 5.14.3) vs `catESAD_cu:CUIdentityCardType` (актуальный) vs `RUScat_ru:RUIdentityCardType` (актуальный для РФ). В ДТ использовать `CUIdentityCardType` и `RUIdentityCardType`, не `cat_ru:IdentityCardType` | `FilledPerson/SignatoryPersonIdentityDetails`, `DTSoutFilledPerson/IdentityCard` |
| 30 | `cat_ru:DriverInformationType` (устар., до 5.14.3) vs `catESAD_cu:CUDriverInformationType` (актуальный). В ДТ использовать `CUDriverInformationType` | — |
| 31 | `cat_ru:CUOrganizationType` (устар., до 5.14.3) vs `RUScat_ru:SubjectDetailsType` / `RUScat_ru:OrganizationType` (актуальные). В ДТ использовать `RUScat_ru:*` | — |

## 6. Карта «реальные примеры → что видно»

### 6.1. `ESAD0010.XML` (ЭК, семена льна)

| Поле | Значение |
|---|---|
| Тип | ЭК (экспорт) |
| Товар | СЕМЕНА ЛЬНА МАСЛИЧНОГО, ТН ВЭД `1204009000` |
| Получатель | ООО "ELPOL LUZNIAK", ПОЛЬША |
| Декларант | ИП ТИМОФЕЕВА ЯНА АРТУРОВНА, ОГРН `326028000094791`, ИНН `026826555088` |
| Транспорт | `31` (авто), RU, `С329ОА67` + прицеп `2TR9846` |
| Условия поставки | FCA, САРАТОВСКАЯ ОБЛАСТЬ, П. ЮБИЛЕЙНЫЙ |
| Валюта контракта | EUR, курс `89.6457` |
| Инвойс | 4400 EUR |
| Таможенная стоимость | `394441.08` RUB |
| Статистическая стоимость | `4731.76` USD |
| Платежи | `1010` = `2134` RUB, `3050` = `39444.11` RUB |
| Упаковка | 20 мест, `FX` |
| Документы | 10 шт. (фитосанитарный, CMR, контракт, выписка ЕГРИП, инвойс, отгрузочный лист, УНК, спецификация, контракт, фитосанитарный) |
| Вложенный документ | `DTSout` с `DocumentModeID=1006044E` |
| `FilledPerson` | ТИМОФЕЕВА ЯНА АРТУРОВНА, ИП, тел. `+79281317598` |

### 6.2. `ESAD0004.XML` (ЭК, кукурузная крупа)

| Поле | Значение |
|---|---|
| Товар | КРУПА КУКУРУЗНАЯ ШЛИФОВАННАЯ, ТН ВЭД `1103139000` |
| Получатель | ИП АТАКИШИЕВ ЭЛЬШАН МУГАН ОГЛЫ, АЗЕРБАЙДЖАН |
| Декларант | ООО "РИСОПТТОРГ", ОГРН `1110268000150`, ИНН `0268056180`, КПП `026801001` |
| Транспорт | `31` (авто), AZ, `99ED429` + прицеп `99ZC429` |
| Условия поставки | FCA, СТАНИЦА СЕВЕРСКАЯ |
| Валюта контракта | RUB, курс `0` |
| Инвойс | 546000 RUB |
| Таможенная стоимость | не указана (нет `TotalCustCost`) |
| Статистическая стоимость | `6591.18` USD |
| Платежи | не указаны |
| Упаковка | 420 мест, `5H` |
| Документы | 10 шт. |
| `FilledPerson` | БУЛАТОВ ДАМИР РИФОВИЧ, ДИРЕКТОР, тел. `+79610478888`, email `VOROBEV-DV-@MAIL.RU` |
| Вложенный документ | нет |

### 6.3. `ESAD0002.XML` (ЭК, семена льна)

| Поле | Значение |
|---|---|
| Товар | СЕМЕНА ЛЬНА МАСЛИЧНОГО, ТН ВЭД `1204009000` |
| Получатель | ООО "ELPOL LUZNIAK", ПОЛЬША |
| Декларант | ИП ТИМОФЕЕВА ЯНА АРТУРОВНА |
| Транспорт | `31` (авто), RU, `A143ЕС67` + прицеп `АМ710467` |
| Условия поставки | FCA, САРАТОВСКАЯ ОБЛАСТЬ, П. ЮБИЛЕЙНЫЙ |
| Валюта контракта | EUR, курс `90.2519` |
| Инвойс | 4400 EUR |
| Таможенная стоимость | `397108.36` RUB |
| Статистическая стоимость | `4821.08` USD |
| Платежи | `1010` = `2134` RUB, `3050` = `39710.84` RUB |
| Упаковка | 20 мест, `FX` |
| Вложенный документ | `DTSout` с `DocumentModeID=1006044E` |

## 7. Что в CRM уже есть и куда мапить

| Модель CRM | Поле | Куда в XSD |
|---|---|---|
| `declarations.Declaration` | `number` | `ESADout_CU/cat_ru:DocumentID` (UUID) + `GTDNumber` (рег. номер) |
| `declarations.Declaration` | `date` | `EECEDocHeaderAddInfo/EDocDateTime` |
| `declarations.Declaration` | `procedure` | `CustomsProcedure` (ИМ/ЭК) |
| `declarations.Declaration` | `customs_mode_code` (TODO) | `CustomsModeCode` |
| `declarations.Declaration` | `declaration_kind` (TODO) | `DeclarationKind` |
| `declarations.Declaration` | `deal` → `crm.Deal` | `ESADout_CUGoodsShipment/ESADout_CUMainContractTerms` |
| `declarations.Declaration` | `company` → `crm.Company` | `ESADout_CUDeclarant` / `ESADout_CUConsignee` |
| `declarations.Declaration` | `broker` → `crm.Broker` | `CUESADCustomsRepresentative` |
| `declarations.DeclarationItem` | `tnved_code` | `GoodsTNVEDCode` |
| `declarations.DeclarationItem` | `description` | `GoodsDescription` (0..4) |
| `declarations.DeclarationItem` | `gross_weight` | `GrossWeightQuantity` |
| `declarations.DeclarationItem` | `net_weight` | `NetWeightQuantity` |
| `declarations.DeclarationItem` | `invoice_cost` | `InvoicedCost` |
| `declarations.DeclarationItem` | `customs_cost` | `CustomsCost` |
| `declarations.DeclarationItem` | `statistical_cost` | `StatisticalCost` |
| `declarations.DeclarationItem` | `origin_country` | `OriginCountryCode` |
| `declarations.DeclarationItem` | `quantity` / `unit` | `SupplementaryGoodsQuantity` |
| `crm.Document` | `name`/`number`/`date` | `PrDocumentName`/`PrDocumentNumber`/`PrDocumentDate` |
| `crm.Document` | `doc_type_code` (TODO) | `PresentedDocumentModeCode` |
| `crm.Company` | `name` | `OrganizationName` |
| `crm.Company` | `inn`/`ogrn`/`kpp` | `RFOrganizationFeatures/INN`, `OGRN`, `KPP` |
| `crm.Company` | `address` | `SubjectAddressDetails` |
| `crm.Broker` | `name`/`inn`/`ogrn` | `CUESADCustomsRepresentative/RFOrganizationFeatures` |
| `crm.Company` | `short_name` | `OrganizationBaseType/ShortName` |
| `crm.Company` | `language` | `OrganizationBaseType/OrganizationLanguage` |
| `crm.Company` | `okpo` | `OrganizationType/OKPOID` |
| `crm.Company` | `okato` | `OrganizationType/OKATOCode` |
| `crm.Company` | `bin` (РК) | `RKOrganizationFeatures/BIN` |
| `crm.Company` | `iin` (РК) | `RKOrganizationFeatures/IIN` |
| `crm.Company` | `unp` (РБ) | `RBOrganizationFeatures/UNP` |
| `crm.Company` | `unn` (РА) | `RAOrganizationFeatures/UNN` |
| `crm.Company` | `kginn` (КГ) | `KGOrganizationFeatures/KGINN` |
| `crm.Company` | `kgokpo` (КГ) | `KGOrganizationFeatures/KGOKPO` |
| `crm.Company` | `uitn` | `SubjectBaseDetailsType/UITN` |
| `crm.Company` | `person_id` | `SubjectDetailsType/PersonId` |
| `crm.Company` | `branch` (обособленное подразделение) | `SubjectBranchDetailsType/SubjectBranch` |
| `crm.Company` | `identity_card_code` | `RUIdentityCardType/IdentityCardCode` |
| `crm.Company` | `identity_card_name` | `RUIdentityCardType/IdentityCardName` |
| `crm.Company` | `identity_card_series` | `RUIdentityCardType/IdentityCardSeries` |
| `crm.Company` | `identity_card_number` | `RUIdentityCardType/IdentityCardNumber` |
| `crm.Company` | `identity_card_date` | `RUIdentityCardType/IdentityCardDate` |
| `crm.Company` | `identity_card_issuer` | `RUIdentityCardType/OrganizationName` |
| `crm.Broker` | `name`/`short_name`/`inn`/`ogrn`/`kpp` | `CUESADCustomsRepresentative/RFOrganizationFeatures` |
| `crm.Broker` | `contract_number`/`date` | `CUESADCustomsRepresentative/ContractRepresDecl` |
| `crm.Broker` | `certificate_number`/`date` | `CUESADCustomsRepresentative/CustomsRepresCertificate` |

## 8. TODO (чего не хватает в CRM для полной ДТ)

- [ ] `Declaration`: `currency_code`, `currency_rate`, `total_invoice_amount`, `total_customs_cost`, `total_statistical_cost`, `total_goods_number`, `total_package_number`
- [ ] `Declaration`: `delivery_place`, `delivery_terms_code` (Incoterms), `trade_country_code`, `deal_feature_code`, `deal_nature_code`
- [ ] `Declaration`: `dispatch_country`, `destination_country`, `container_indicator`
- [ ] `Declaration`: `transport_mode_code`, `transport_nationality`, `transport_identifier`, `active_transport_identifier`, `trailer_identifier`
- [ ] `Declaration`: `customs_office` (гр. 29), `goods_location_customs_office`, `goods_location_country`, `goods_location_address`
- [ ] `DeclarationItem`: `customs_cost_correct_method` (гр. 43), `preferencii` (гр. 36), `procedure` (гр. 37)
- [ ] `DeclarationItem`: `packaging_type_code`, `packaging_quantity`
- [ ] `DeclarationItem`: `manufacturer`, `manufacturer_inn`, `manufacturer_kpp`, `manufacturer_okato`
- [ ] `DeclarationItem`: `goods_group_description` (гр. 31)
- [ ] `DeclarationPayment`: `payment_mode_code`, `payment_amount`, `payment_currency_code`, `tax_base`, `rate`, `rate_type_code`, `rate_currency_code`, `payment_code`
- [ ] `DeclarationPayment`: `payment_way_code`, `payment_document` (гр. B)
- [ ] `Declaration`: `fio`, `position`, `phone`, `email`, `signing_date`, `identity_card_*`, `power_of_attorney_*` (FilledPerson)
- [ ] `Deal`: `kts_limit` (уже есть, но не завязано на автосоздание КТС)
- [ ] Отдельная модель `DeclarationDocument` для гр. 44 (сейчас, вероятно, `crm.Document` не хватает полей `presented_document_mode_code`, `record_id`, `customs_doc_id_details`)
- [ ] `crm.Company`: `short_name`, `language`, `okpo`, `okato`, `bin`, `iin`, `unp`, `unn`, `kginn`, `kgokpo`, `uitn`, `person_id`, `branch_*` (если планируется поддержка РБ/РА/КГ/РК)
- [ ] `crm.Company`: `identity_card_code`, `identity_card_name`, `identity_card_series`, `identity_card_number`, `identity_card_date`, `identity_card_issuer` (для физлиц-декларантов)
- [ ] `crm.Broker`: `contract_number`, `contract_date`, `certificate_number`, `certificate_date`, `certificate_type` (2/3), `registry_number`
- [ ] `Declaration`: `person_id`, `uitn`
- [ ] `Declaration`: `driver_*` (для транзита — если планируется)

## 9. План дальнейших шагов

1. **Закрыть `CommonAggregateTypesCust.xsd`** — прислать 9 недостающих типов (см. сообщение выше): `GoodsBaseType`, `OrganizationBaseType`, `PersonBaseType`, `IdentityCardType`, `RFOrganizationFeaturesType`, `RK/RB/RA/KGOrganizationFeaturesType`, `SubjectBranchDetailsType`, `SupplementaryQuantityType`, `TransportMeansBaseType`. (Часть уже пришла: `GoodsItemBaseType`, `GoodsGroupDescriptionType`, `GoodsGroupInformationType`, `CUESADPresentedDocumentsType`, `CUIdentityCardType`, `CUESADCustomsRepresentativeType`, `CUDriverInformationType`, `TransportMeansRegistrationIdDetailsType`, `UITN40Type`, `SubjectBaseDetailsType` в `RUScat_ru`.)
2. **Сгенерировать JAXB/xsd2code-классы** по полному комплекту XSD — один раз, положить в репозиторий.
3. **Написать smoke-тест**: сгенерировать XML из эталонных данных (`ESAD0010`, `ESAD0004`, `ESAD0002`) и валидировать по XSD.
4. **Реализовать маппинг** `Declaration` → `ESADout_CU` (шапка + 1 товар + платежи) — MVP.
5. **Расширять** по мере добавления полей в CRM.