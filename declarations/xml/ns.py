# declarations/xml/ns.py
NS = {
    "esad":    "urn:customs.ru:Information:CustomsDocuments:ESADout_CU:5.28.0",
    "cat_ru":  "urn:customs.ru:CommonAggregateTypes:5.24.0",
    "clt_ru":  "urn:customs.ru:CommonLeafTypes:5.10.0",
    "catESAD": "urn:customs.ru:CUESADCommonAggregateTypesCust:5.28.0",
    "cltESAD": "urn:customs.ru:CUESADCommonLeafTypes:5.17.0",
    "RUScat":  "urn:customs.ru:RUSCommonAggregateTypes:5.24.0",
    "RUSclt":  "urn:customs.ru:RUSCommonLeafTypes:5.21.0",
    "RUDECL":  "urn:customs.ru:RUDeclCommonAggregateTypesCust:5.28.0",
    # Дополнительные документы таможенного пакета
    "dts":     "urn:customs.ru:Information:CustomsDocuments:DTSout_CU:5.28.0",
    "kts":     "urn:customs.ru:Information:CustomsDocuments:KTSout_CU:5.28.0",
    "kdt":     "urn:customs.ru:Information:CustomsDocuments:KDTout_CU:5.28.0",
    "pi":      "urn:customs.ru:Information:CustomsDocuments:ESADoutP:5.28.0",
    "mark":    "urn:customs.ru:Information:CustomsDocuments:GTDoutCustomsMark:5.28.0",
    "decision": "urn:customs.ru:Information:CustomsDocuments:DeclChangeDecision:5.28.0",
    "permit":  "urn:customs.ru:Information:CustomsDocuments:PermitChangeData:5.28.0",
    "catEDTS": "urn:customs.ru:CUESADDTSCommonAggregateTypes:5.28.0",
    "catEKTS": "urn:customs.ru:CUEKTSCommonAggregateTypes:5.28.0",
    "RUcat":   "urn:customs.ru:RUCommonAggregateTypes:5.28.0",
    "container": "urn:customs.ru:Information:ExchangeDocuments:ED_Container:5.24.0",
}

DOC_MODE_ID = {
    "dt":       "1006107E",  # ESADout_CU
    "dts":      "1006112E",  # DTSout_CU
    "kts":      "1006113E",  # KTSout_CU
    "kdt":      "1006111E",  # KDTout_CU
    "pi":       "1006808E",  # ESADoutP
    "mark":     "1006078E",  # GTDoutCustomsMark
    "decision": "1006210E",  # DeclChangeDecision
    "permit":   "1006012E",  # PermitChangeData
}

# Корневые элементы, которые мы умеем разбирать при импорте
ROOT_KINDS = {
    "ESADout_CU": "dt",
    "DTSout_CU": "dts",
    "KTSout_CU": "kts",
    "KDTout_CU": "kdt",
    "ESADoutP": "pi",
    "GTDoutCustomsMark": "mark",
    "DeclChangeDecision": "decision",
    "PermitChangeData": "permit",
    "ED_Container": "container",
}


def q(prefix: str, tag: str) -> str:
    return f"{{{NS[prefix]}}}{tag}"
