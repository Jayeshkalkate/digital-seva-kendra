"""
Django Admin Configuration for the core application.
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.cache import cache
from django.contrib import messages
from django.utils import timezone
from .models import PaymentSettings
from .models import (
    User,
    Service,
    Appointment,
    Contact,
    Review,
    Announcement,
    Gallery,
    TeamMember,
    ServiceCharge,
    RequiredDocument,
    DownloadForm,
    GovernmentScheme,
    JobNotification,
    FAQ,
    BusinessInfo,
    Application,
    DocumentUpload,
    PaymentLog, ApplicationStatusHistory, Notification, AuditLog,
    CustomerDocument, FormCompletionMetric, NotificationDispatchLog, JobFeedSnapshot,
)


# ==========================
# Custom User Admin
# ==========================
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'profile_image', 'is_staff')
    list_filter = ('role', 'is_staff', 'is_superuser', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    ordering = ('username',)
    filter_horizontal = ('groups', 'user_permissions')

    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email', 'phone', 'address', 'profile_image')}),
        ('Permissions', {'fields': ('role', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'password1', 'password2', 'role'),
        }),
    )


# ==========================
# Service Admin
# ==========================
@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'active', 'payment_required')
    list_filter = ('category', 'active', 'payment_required')
    search_fields = ('name', 'category')
    ordering = ('name',)


# ==========================
# Appointment Admin
# ==========================
@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'service', 'appointment_date', 'appointment_time', 'status')
    list_filter = ('status', 'appointment_date', 'service')
    search_fields = ('full_name', 'phone', 'email')
    ordering = ('-appointment_date',)
    list_editable = ('status',)
    actions = ['mark_as_confirmed', 'mark_as_completed', 'mark_as_cancelled']

    def mark_as_confirmed(self, request, queryset):
        updated = queryset.update(status='Confirmed')
        self.message_user(request, f"{updated} appointment(s) marked as Confirmed.", messages.SUCCESS)
    mark_as_confirmed.short_description = "Mark selected as Confirmed"

    def mark_as_completed(self, request, queryset):
        updated = queryset.update(status='Completed')
        self.message_user(request, f"{updated} appointment(s) marked as Completed.", messages.SUCCESS)
    mark_as_completed.short_description = "Mark selected as Completed"

    def mark_as_cancelled(self, request, queryset):
        updated = queryset.update(status='Cancelled')
        self.message_user(request, f"{updated} appointment(s) marked as Cancelled.", messages.SUCCESS)
    mark_as_cancelled.short_description = "Mark selected as Cancelled"


# ==========================
# Contact Admin
# ==========================
@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'email', 'subject', 'replied', 'created_at')
    list_filter = ('replied',)
    search_fields = ('name', 'phone', 'email', 'subject')
    ordering = ('-created_at',)
    actions = ['mark_as_replied']

    def mark_as_replied(self, request, queryset):
        updated = queryset.update(replied=True)
        self.message_user(request, f"{updated} contact(s) marked as replied.", messages.SUCCESS)
    mark_as_replied.short_description = "Mark selected as Replied"


# ==========================
# Review Admin
# ==========================
@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('customer_name', 'rating', 'approved', 'created_at')
    list_filter = ('rating', 'approved')
    search_fields = ('customer_name', 'email')
    ordering = ('-created_at',)
    actions = ['approve_reviews']

    def approve_reviews(self, request, queryset):
        updated = queryset.update(approved=True)
        self.message_user(request, f"{updated} review(s) approved.", messages.SUCCESS)
    approve_reviews.short_description = "Approve selected reviews"


# ==========================
# Announcement Admin
# ==========================
@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'created_at')
    list_filter = ('category',)
    search_fields = ('title',)
    ordering = ('-created_at',)


# ==========================
# Gallery Admin
# ==========================
@admin.register(Gallery)
class GalleryAdmin(admin.ModelAdmin):
    list_display = ('title', 'category')
    list_filter = ('category',)
    search_fields = ('title',)


# ==========================
# Service Charge Admin
# ==========================
@admin.register(ServiceCharge)
class ServiceChargeAdmin(admin.ModelAdmin):
    list_display = ('service', 'charge')
    search_fields = ('service__name',)
    ordering = ('service__name',)


# ==========================
# Required Document Admin
# ==========================
@admin.register(RequiredDocument)
class RequiredDocumentAdmin(admin.ModelAdmin):
    list_display = ('service', 'document_name')
    search_fields = ('service__name', 'document_name')
    ordering = ('service__name', 'document_name')


# ==========================
# Download Form Admin
# ==========================
@admin.register(DownloadForm)
class DownloadFormAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'uploaded_at')
    list_filter = ('category',)
    search_fields = ('title',)
    ordering = ('-uploaded_at',)


# ==========================
# Government Scheme Admin
# ==========================
# @admin.register(GovernmentScheme)
# class GovernmentSchemeAdmin(admin.ModelAdmin):
#     list_display = ('title', 'last_date')
#     search_fields = ('title',)
#     ordering = ('-last_date',)

@admin.register(GovernmentScheme)
class GovernmentSchemeAdmin(admin.ModelAdmin):
    list_display = ("title", "last_date", "status", "provider", "verified", "apply_link")
    search_fields = ("title",)
    list_filter = ("status", "provider", "verified")

    def save_model(self, request, obj, form, change):
        if obj.verified and not obj.verified_at:
            obj.verified_at = timezone.now()
        if not obj.verified:
            obj.verified_at = None
        super().save_model(request, obj, form, change)

# ==========================
# Job Notification Admin
# ==========================
@admin.register(JobNotification)
class JobNotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'organization', 'last_date', 'verified')
    search_fields = ('title', 'organization')
    list_filter = ('verified', 'last_date')
    ordering = ('last_date',)


# ==========================
# FAQ Admin
# ==========================
@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ('question',)
    search_fields = ('question',)


# ==========================
# Business Info Admin (Singleton)
# ==========================
@admin.register(BusinessInfo)
class BusinessInfoAdmin(admin.ModelAdmin):
    list_display = ('business_name', 'phone', 'email', 'registration_number')
    fieldsets = (
        (None, {
            'fields': (
                'business_name', 'welcome_message',
                'address', 'phone', 'whatsapp', 'email',
                'google_map', 'business_hours',
                'registration_number', 'certifications', 'logo', 'gstin'
            )
        }),
    )


# ==========================
# Application & Document Upload (Inline)
# ==========================
class DocumentUploadInline(admin.TabularInline):
    model = DocumentUpload
    extra = 0
    readonly_fields = ('uploaded_at', 'verified_at')
    fields = ('document_name', 'file', 'is_mandatory', 'verified', 'verification_status', 'verification_note', 'verified_by', 'verified_at', 'uploaded_at')


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        'full_name', 'service', 'status', 'payment_status',
        'payment_method', 'created_at'
    )
    list_filter = ('status', 'payment_status', 'service', 'created_at')
    search_fields = ('full_name', 'email', 'phone')
    readonly_fields = ('application_number', 'created_at', 'updated_at')
    inlines = [DocumentUploadInline]
    fieldsets = (
        (None, {'fields': ('user', 'service', 'application_number', 'full_name', 'phone', 'email', 'address', 'extra_data')}),
        ('Status', {'fields': ('status', 'admin_note', 'rejection_reason')}),
        ('Payment', {'fields': ('payment_status', 'payment_method', 'payment_transaction_id',
                                'payment_date', 'receipt_number', 'utr_number', 'payment_app')}),
        ('Timestamps', {'fields': ('created_at', 'updated_at')}),
    )
    ordering = ('-created_at',)
    list_editable = ('status', 'payment_status')
    actions = ['mark_paid', 'generate_receipts']

    @admin.action(description="Mark selected applications as Paid")
    def mark_paid(self, request, queryset):
        updated = 0
        for app in queryset:
            if app.payment_status == 'paid':
                continue
            app.payment_status = 'paid'
            app.payment_date = timezone.now()
            charge = app.service.servicecharge_set.order_by('id').first()
            amount = charge.charge if charge else 0
            app.service_amount = amount
            app.razorpay_fee = 0
            app.gst_on_fee = 0
            app.total_paid = amount
            if not app.receipt_number:
                app.receipt_number = app.generate_receipt_number()
            app.save()
            PaymentLog.objects.create(
                application=app,
                event_type='manual_confirmed',
                amount=amount,
            )
            updated += 1 
        self.message_user(
            request,
            f"{updated} application(s) marked as paid and receipt(s) generated with logs.",
            messages.SUCCESS if updated else messages.WARNING
        )

    @admin.action(description="Generate receipts for selected applications")
    def generate_receipts(self, request, queryset):
        count = 0
        for app in queryset:
            if app.payment_status == 'paid' and not app.receipt_number:
                app.receipt_number = app.generate_receipt_number()
                app.save(update_fields=['receipt_number'])
                count += 1
        self.message_user(
            request,
            f"Receipts generated for {count} application(s).",
            messages.SUCCESS if count else messages.WARNING
        )


# ==========================
# Team Member Admin
# ==========================
@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ('name', 'designation', 'order', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'designation')
    ordering = ('order', 'name')
    list_editable = ('order', 'is_active')


# ==========================
# Payment Settings (UPI + Cash only)
# ==========================
@admin.register(PaymentSettings)
class PaymentSettingsAdmin(admin.ModelAdmin):
    list_display = (
        'upi_id', 'upi_mobile', 'is_active',
        'cash_enabled', 'upi_enabled',
    )
    list_filter = ('is_active', 'cash_enabled', 'upi_enabled')
    search_fields = ('upi_id', 'upi_mobile')

    fieldsets = (
        (None, {
            'fields': (
                'is_active',
                'upi_id', 'upi_mobile', 'qr_code', 'payment_instructions',
                'upi_enabled', 'cash_enabled',
            )
        }),
    )
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete('payment_settings')


# ==========================
# PaymentLog Admin (audit trail)
# ==========================
@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('application', 'old_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('new_status', 'created_at')
    search_fields = ('application__application_number', 'application__full_name', 'note')
    readonly_fields = ('created_at',)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('user__username', 'title', 'message')
    readonly_fields = ('created_at',)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('actor', 'action', 'model_name', 'object_id', 'created_at')
    list_filter = ('action', 'model_name', 'created_at')
    search_fields = ('actor__username', 'action', 'object_id')
    readonly_fields = ('actor', 'action', 'model_name', 'object_id', 'details', 'ip_address', 'created_at')


@admin.register(PaymentLog)
class PaymentLogAdmin(admin.ModelAdmin):
    list_display = ('application', 'event_type', 'amount', 'created_at')
    list_filter = ('event_type', 'created_at')
    search_fields = ('application__full_name', 'application__email')
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)
    fields = (
        'application', 'event_type', 'amount',
        'webhook_data', 'ip_address', 'user_agent', 'created_at'
    )

@admin.register(CustomerDocument)
class CustomerDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "category", "created_at")
    list_filter = ("category", "created_at")
    search_fields = ("title", "user__username", "user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(FormCompletionMetric)
class FormCompletionMetricAdmin(admin.ModelAdmin):
    list_display = ("service", "used_ocr", "elapsed_seconds", "created_at")
    list_filter = ("used_ocr", "service", "created_at")
    readonly_fields = ("user", "service", "used_ocr", "elapsed_seconds", "created_at")


@admin.register(NotificationDispatchLog)
class NotificationDispatchLogAdmin(admin.ModelAdmin):
    list_display = ("key", "channel", "status", "created_at")
    list_filter = ("channel", "status", "created_at")
    search_fields = ("key", "provider_message_id", "error")
    readonly_fields = ("key", "channel", "status", "provider_message_id", "error", "created_at")


@admin.register(JobFeedSnapshot)
class JobFeedSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "fetched_at")
    readonly_fields = ("payload", "fetched_at")
