# =============================================================================
# IMPORTS
# =============================================================================

# ---- Standard Library ----
import os
import json
import hmac
import logging
import tempfile
from decimal import Decimal
from datetime import timedelta
from io import BytesIO
from datetime import datetime
import re
from ..scraper import fetch_all_external_jobs
from urllib.parse import quote
from ..scraper import fetch_all_external_schemes

# ---- Third-Party Libraries ----
import razorpay
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, Image
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from pypdf import PdfReader, PdfWriter

# ---- Django Core ----
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import (
    PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView,
    PasswordResetCompleteView, PasswordChangeView, PasswordChangeDoneView
)
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.core.files.storage import default_storage
from django.core.files import File
from django.db import models, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate, TruncWeek
from django.forms import formset_factory
from django.http import FileResponse, Http404, JsonResponse, HttpResponse
from django.utils.text import slugify
from django.shortcuts import get_object_or_404, render, redirect
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.cache import cache_page
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_safe

# ---- Local Application ----
from ..models import (
    User, Appointment, Review, Service, Announcement, JobNotification,
    GovernmentScheme, DownloadForm, ServiceCharge, Gallery, BusinessInfo,
    RequiredDocument, FAQ, Application, DocumentUpload, Contact, TeamMember,
    PaymentSettings, PaymentLog, ApplicationStatusHistory, Notification, AuditLog,
)
from ..forms import (
    TeamMemberForm, CustomUserCreationForm, ProfileUpdateForm, ContactForm,
    AppointmentForm, ReviewForm, ServiceForm, AnnouncementForm,
    JobNotificationForm, GovernmentSchemeForm, AppointmentFormDashboard,
    ContactFormDashboard, DownloadFormForm, ServiceChargeForm, GalleryForm,
    BusinessInfoForm, RequiredDocumentForm, ApplicationForm, DocumentUploadForm,
    PaymentSettingsForm,
)
from ..utils import (
    get_business, get_payment_settings, is_admin, is_superadmin,
    fetch_external_jobs, compute_payment_breakdown
)

# ---- Logger ----
logger = logging.getLogger(__name__)
