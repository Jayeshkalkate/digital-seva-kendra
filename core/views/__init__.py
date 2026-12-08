"""Views split by responsibility. Imports are re-exported for URLConf compatibility."""
from .helpers import *
from .system import *
from .auth import *
from .dashboard import *
from .public import *
from .applications import *
from .payments import *
from .reports import *
from ..feature_views import (
    document_checklist, document_locker, document_locker_download, document_locker_delete,
    ocr_prefill, appointment_available_slots, verify_receipt, form_efficiency_report,
)
