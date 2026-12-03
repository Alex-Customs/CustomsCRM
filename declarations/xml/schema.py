# declarations/xml/schema.py
from lxml import etree
from pathlib import Path

XSD_DIR = Path(__file__).parent / "xsd"
_cache: dict[str, etree.XMLSchema] = {}

def get_schema(root: str = "ESADout_CU.xsd") -> etree.XMLSchema:
    if root not in _cache:
        _cache[root] = etree.XMLSchema(etree.parse(str(XSD_DIR / root)))
    return _cache[root]

def validate(xml_bytes: bytes, root: str = "ESADout_CU.xsd") -> tuple[bool, list[str]]:
    schema = get_schema(root)
    doc = etree.fromstring(xml_bytes)
    ok = schema.validate(doc)
    return ok, [f"строка {e.line}: {e.message}" for e in schema.error_log]