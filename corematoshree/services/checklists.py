"""Service document checklist matching against the customer's private document locker."""
import re


def normalize_document_name(value):
    value = (value or "").lower().strip()
    value = re.sub(r"\b(copy|scan|document|front|back)\b", " ", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def document_matches(required_name, locker_title, locker_category=""):
    required = normalize_document_name(required_name)
    candidates = [normalize_document_name(locker_title), normalize_document_name(locker_category)]
    aliases = {
        "aadharcard": {"aadhaar", "aadhar", "uidai"},
        "aadhaarcard": {"aadhaar", "aadhar", "uidai"},
        "pancard": {"pan"},
        "passportphoto": {"photo", "photograph", "passportsizephoto"},
        "bankpassbook": {"passbook", "bankstatement"},
    }
    if any(required and candidate and (required in candidate or candidate in required) for candidate in candidates):
        return True
    required_aliases = aliases.get(required, set())
    return any(alias in candidate or candidate in alias for alias in required_aliases for candidate in candidates if candidate)


def build_checklist(required_documents, locker_documents):
    items = []
    for required in required_documents:
        matched = next((doc for doc in locker_documents if document_matches(required.document_name, doc.title, doc.category)), None)
        items.append({"name": required.document_name, "available": bool(matched), "document": matched})
    return {"items": items, "missing": [item["name"] for item in items if not item["available"]], "complete": all(item["available"] for item in items)}
