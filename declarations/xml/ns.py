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
}

DOC_MODE_ID = {
    "dt":  "1006107E",   # ESADout_CU
    "dts": "1006112E",   # DTSout_CU
    "kts": "1006113E",   # KTSout_CU
    "pi":  "1006808E",   # ESADoutP
}

def q(prefix: str, tag: str) -> str:
    return f"{{{NS[prefix]}}}{tag}"