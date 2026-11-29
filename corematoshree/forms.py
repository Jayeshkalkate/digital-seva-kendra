from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import RegexValidator
from django.utils import timezone
import re

from .models import (
    User, Contact, Appointment, Review, Service, Announcement,
    JobNotification, GovernmentScheme, DownloadForm, ServiceCharge,
    Gallery, BusinessInfo, RequiredDocument, Application, DocumentUpload,
    TeamMember, PaymentSettings,
)

# ==========================
# User Forms (unchanged)
# ==========================
class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(label="Email", required=True)
    phone = forms.CharField(
        label="Phone",
        max_length=15,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    address = forms.CharField(
        label="Address",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        required=False,
    )

    class Meta:
        model = User
        fields = ("username", "email", "phone", "address", "password1", "password2")
        labels = {
            "username": "Username",
            "password1": "Password",
            "password2": "Confirm Password",
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = "user"
        if commit:
            user.save()
        return user


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "address", "profile_image")
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "profile_image": forms.FileInput(attrs={"class": "form-control", "accept": "image/png,image/jpeg,image/webp"}),
        }

    def clean_profile_image(self):
        image = self.cleaned_data.get("profile_image")
        if image and hasattr(image, "size"):
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Profile photos must be 5 MB or smaller.")
            content_type = getattr(image, "content_type", "")
            if content_type and content_type not in {"image/jpeg", "image/png", "image/webp"}:
                raise forms.ValidationError("Upload a JPG, PNG or WebP image.")
        return image


# ==========================
# Public Forms (unchanged)
# ==========================
class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ("name", "email", "phone", "subject", "message")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Your Name"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "Phone Number"}),
            "subject": forms.TextInput(attrs={"class": "form-control", "placeholder": "Subject"}),
            "message": forms.Textarea(
                attrs={"class": "form-control", "rows": 5, "placeholder": "Write your message..."}
            ),
        }


class AppointmentForm(forms.ModelForm):
    notification_consent = forms.BooleanField(
        required=False,
        label="I agree to receive appointment updates and reminders by SMS.",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        appointment_date = cleaned_data.get('appointment_date')
        appointment_time = cleaned_data.get('appointment_time')
        service = cleaned_data.get('service')
        if appointment_date and appointment_date < timezone.localdate():
            raise forms.ValidationError("Appointment date cannot be in the past.")
        if appointment_time:
            minutes = appointment_time.hour * 60 + appointment_time.minute
            if minutes < 9 * 60 or minutes > 17 * 60:
                raise forms.ValidationError("Appointment time must be between 09:00 AM and 05:00 PM.")
            if appointment_time.minute % 15 or appointment_time.second or appointment_time.microsecond:
                raise forms.ValidationError("Please choose a 15-minute appointment slot.")
        if appointment_date == timezone.localdate() and appointment_time and appointment_time <= timezone.localtime().time().replace(second=0, microsecond=0):
            raise forms.ValidationError("Please choose a future time for today's appointment.")
        if appointment_date and appointment_time:
            from .models import Appointment
            conflict = Appointment.objects.filter(
                appointment_date=appointment_date,
                appointment_time=appointment_time,
                status__in=['Pending', 'Confirmed'],
            )
            if self.instance and self.instance.pk:
                conflict = conflict.exclude(pk=self.instance.pk)
            if conflict.exists():
                raise forms.ValidationError("That appointment slot is already booked. Please choose another time.")
        return cleaned_data

    class Meta:
        model = Appointment
        fields = (
            "full_name", "phone", "email", "service",
            "appointment_date", "appointment_time", "message", "notification_consent",
        )
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Full Name"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "Phone Number"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address"}),
            "service": forms.Select(attrs={"class": "form-select"}),
            "appointment_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "appointment_time": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
            "message": forms.Textarea(
                attrs={"class": "form-control", "rows": 4, "placeholder": "Additional Message (Optional)"}
            ),
        }


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ("customer_name", "email", "review", "rating")
        widgets = {
            "customer_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Your Name"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address"}),
            "review": forms.Textarea(
                attrs={"class": "form-control", "rows": 4, "placeholder": "Write your review..."}
            ),
            "rating": forms.HiddenInput(),
        }

    def clean_rating(self):
        rating = self.cleaned_data.get("rating")
        if rating is None or rating < 1 or rating > 5:
            raise forms.ValidationError("Rating must be between 1 and 5.")
        return rating


# ==========================
# Dashboard / Admin Forms
# ==========================
class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = ("name", "category", "description", "active", "icon", "icon_color", "payment_required")
        widgets = {
            "icon_color": forms.TextInput(attrs={"type": "color", "class": "form-control"}),
        }


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ("title", "category", "description", "is_urgent")


class JobNotificationForm(forms.ModelForm):
    class Meta:
        model = JobNotification
        fields = ("title", "organization", "last_date", "apply_link", "description", "source", "verified", "icon")


# class GovernmentSchemeForm(forms.ModelForm):
#     class Meta:
#         model = GovernmentScheme
#         fields = ("title", "description", "eligibility", "last_date", "image")

class GovernmentSchemeForm(forms.ModelForm):
    class Meta:
        model = GovernmentScheme
        fields = (
            "title", "description", "eligibility", "last_date", "start_date",
            "status", "provider", "department", "district",
            "apply_link", "official_link", "image",
            "category", "benefits", "verified", "verified_at"
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "eligibility": forms.Textarea(attrs={"rows": 3}),
            "benefits": forms.Textarea(attrs={"rows": 3}),
        }
        
class AppointmentFormDashboard(AppointmentForm):
    # Staff edits scheduling/status fields only; never toggle customer messaging consent.
    notification_consent = None

    class Meta:
        model = Appointment
        fields = (
            "full_name", "phone", "email", "service",
            "appointment_date", "appointment_time", "message", "status",
        )


class ContactFormDashboard(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ("name", "email", "phone", "subject", "message", "replied", "reply")


class DownloadFormForm(forms.ModelForm):
    class Meta:
        model = DownloadForm
        fields = ("title", "category", "pdf")


class ServiceChargeForm(forms.ModelForm):
    class Meta:
        model = ServiceCharge
        fields = ("service", "charge")
        widgets = {
            "service": forms.Select(attrs={"class": "form-select"}),
            "charge": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
        }


class GalleryForm(forms.ModelForm):
    class Meta:
        model = Gallery
        fields = ("title", "category", "image")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Image Title"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "image": forms.FileInput(attrs={"class": "form-control"}),
        }


class BusinessInfoForm(forms.ModelForm):
    class Meta:
        model = BusinessInfo
        fields = "__all__"
        widgets = {
            "business_name": forms.TextInput(attrs={"class": "form-control"}),
            "welcome_message": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "whatsapp": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "google_map": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "business_hours": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "registration_number": forms.TextInput(attrs={"class": "form-control"}),
            "certifications": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }


# ==========================
# Application & Document Forms
# ==========================
class ApplicationForm(forms.ModelForm):
    notification_consent = forms.BooleanField(
        required=False,
        label="I agree to receive application status updates and reminders by SMS.",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    extra_data = forms.CharField(
        label="Additional Information",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Any extra details (optional)"}),
        help_text="Provide any additional information relevant to your application."
    )

    class Meta:
        model = Application
        fields = ("full_name", "phone", "email", "address", "extra_data", "notification_consent")
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Full Name"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "Phone Number"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Address"}),
        }

    def clean_extra_data(self):
        data = self.cleaned_data.get('extra_data', '').strip()
        return {'details': data} if data else {}


class DocumentUploadForm(forms.ModelForm):
    class Meta:
        model = DocumentUpload
        fields = ("document_name", "file")
        widgets = {
            "document_name": forms.HiddenInput(),
            "file": forms.FileInput(attrs={"class": "form-control"}),
        }

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if file:
            max_size = getattr(settings, 'MAX_UPLOAD_SIZE', 10 * 1024 * 1024)
            if file.size > max_size:
                raise forms.ValidationError(
                    f"File size must be under {max_size // (1024 * 1024)} MB."
                )
            ext = file.name.rsplit(".", 1)[-1].lower() if "." in file.name else ""
            allowed = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
            if ext not in allowed:
                raise forms.ValidationError("Only PDF, JPG, JPEG, and PNG files are allowed.")
            content_type = getattr(file, "content_type", "")
            if content_type and content_type != allowed[ext]:
                raise forms.ValidationError("The uploaded file type does not match its extension.")
        else:
            raise forms.ValidationError("No file selected.")
        return file


class RequiredDocumentForm(forms.ModelForm):
    class Meta:
        model = RequiredDocument
        fields = ("service", "document_name")
        widgets = {
            "service": forms.Select(attrs={"class": "form-select"}),
            "document_name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. PAN Card, Aadhar Card",
                }
            ),
        }
        

class TeamMemberForm(forms.ModelForm):
    class Meta:
        model = TeamMember
        fields = ('name', 'designation', 'bio', 'photo', 'order', 'is_active')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'designation': forms.TextInput(attrs={'class': 'form-control'}),
            'bio': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'photo': forms.FileInput(attrs={'class': 'form-control'}),
            'order': forms.NumberInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


# ==========================
# PAYMENT SETTINGS – UPI + Cash only (Razorpay removed)
# ==========================

class PaymentSettingsForm(forms.ModelForm):
    class Meta:
        model = PaymentSettings
        fields = (
            'upi_id', 'upi_mobile', 'qr_code', 'payment_instructions',
            'is_active', 'upi_enabled', 'cash_enabled',
        )
        widgets = {
            'upi_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'example@upi'}),
            'upi_mobile': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '9876543210'}),
            'qr_code': forms.FileInput(attrs={'class': 'form-control'}),
            'payment_instructions': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'upi_enabled': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'cash_enabled': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_upi_id(self):
        upi_id = self.cleaned_data.get('upi_id', '').strip()
        if upi_id:
            if not re.match(r'^[\w.-]+@[\w.-]+$', upi_id):
                raise forms.ValidationError("Enter a valid UPI ID (e.g., name@bank)")
        return upi_id

    def clean(self):
        cleaned_data = super().clean()
        is_active = cleaned_data.get('is_active')
        upi_enabled = cleaned_data.get('upi_enabled')
        upi_id = cleaned_data.get('upi_id')
        qr_code = cleaned_data.get('qr_code')
        cash_enabled = cleaned_data.get('cash_enabled')

        if is_active:
            has_upi = upi_enabled and (upi_id or qr_code)
            has_cash = cash_enabled
            if not (has_upi or has_cash):
                raise forms.ValidationError(
                    "At least one payment method (UPI or Cash) must be enabled "
                    "when payment settings are active."
                )
            if upi_enabled and not upi_id and not qr_code:
                raise forms.ValidationError(
                    "UPI is enabled but neither UPI ID nor QR Code is provided."
                )
        return cleaned_data
