"""Local, transient OCR extraction. Text is returned to the signed-in user, never persisted."""
from io import BytesIO
from pathlib import Path
import re

from pypdf import PdfReader

MAX_OCR_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}


def extract_document_text(uploaded_file):
    if uploaded_file.size > MAX_OCR_BYTES:
        raise ValueError("Please upload a document smaller than 5 MB.")
    suffix = Path(uploaded_file.name).suffix.lower()
    raw = uploaded_file.read()
    if not raw:
        raise ValueError("The uploaded document is empty.")
    if suffix == ".pdf":
        try:
            reader = PdfReader(BytesIO(raw))
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:8])
        except Exception as exc:
            raise ValueError("Unable to read this PDF. Please upload a valid PDF.") from exc
        if not text.strip():
            try:
                from pdf2image import convert_from_bytes
                from PIL import Image as PILImage
                import pytesseract
                from django.conf import settings
                configured_cmd = getattr(settings, "TESSERACT_CMD", "")
                if configured_cmd:
                    pytesseract.pytesseract.tesseract_cmd = configured_cmd
                pages = convert_from_bytes(raw, dpi=180, first_page=1, last_page=3)
                text = "\n".join(pytesseract.image_to_string(page, lang=getattr(settings, "TESSERACT_LANG", "eng"), timeout=20) for page in pages)
            except Exception as exc:
                raise ValueError("This looks like a scanned PDF. OCR needs Tesseract and Poppler on the server; upload a JPG/PNG instead if unavailable.") from exc
        if not text.strip():
            raise ValueError("No readable text was found. Upload a sharper scan.")
        return text[:12000]
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise ValueError("Supported formats: PDF, JPG, PNG, WEBP, TIFF and BMP.")
    try:
        from PIL import Image
        import pytesseract
        from django.conf import settings
        configured_cmd = getattr(settings, "TESSERACT_CMD", "")
        if configured_cmd:
            pytesseract.pytesseract.tesseract_cmd = configured_cmd
        image = Image.open(BytesIO(raw)).convert("RGB")
        return pytesseract.image_to_string(image, lang=getattr(settings, "TESSERACT_LANG", "eng"), timeout=20)[:12000]
    except ImportError as exc:
        raise ValueError("OCR dependencies are not installed on this server.") from exc
    except Exception as exc:
        try:
            import pytesseract
            is_missing_engine = isinstance(exc, pytesseract.TesseractNotFoundError)
        except ImportError:
            is_missing_engine = False
        if is_missing_engine:
            raise ValueError("OCR engine is unavailable on this server. Install Tesseract and redeploy.") from exc
        raise ValueError("Could not read this image. Try a sharper JPG or PNG.") from exc
    

def suggest_fields(text):
    """Conservative suggestions; values should always be reviewed by the customer."""
    lines = [re.sub(r"\s+", " ", line).strip(" :-") for line in text.splitlines() if line.strip()]
    joined = "\n".join(lines)
    email = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", joined)
    phone = re.search(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)", joined)
    name = ""
    for line in lines:
        match = re.match(r"(?:name|applicant name|नाम)\s*[:.-]\s*(.{2,80})", line, re.I)
        if match:
            name = match.group(1).strip()
            break
    address = ""
    for line in lines:
        if re.match(r"(?:address|पत्ता)\s*[:.-]", line, re.I):
            address = re.sub(r"^(?:address|पत्ता)\s*[:.-]\s*", "", line, flags=re.I).strip()
            break
    return {
        "full_name": name,
        "phone": re.sub(r"\D", "", phone.group(0))[-10:] if phone else "",
        "email": email.group(0) if email else "",
        "address": address,
    }
