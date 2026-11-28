from ._imports import *
def get_service_charge(service):
    """Return the current service charge without relying on arbitrary FK ordering."""
    return service.servicecharge_set.order_by('id').first()



def _client_ip(request):
    from ..security import client_ip
    ip = client_ip(request)
    return None if ip == 'unknown' else ip



def audit(request, action, obj=None, details=None):
    try:
        AuditLog.objects.create(
            actor=request.user if getattr(request, 'user', None) and request.user.is_authenticated else None,
            action=action,
            model_name=obj.__class__.__name__ if obj is not None else '',
            object_id=str(getattr(obj, 'pk', '')) if obj is not None else '',
            details=details or {},
            ip_address=_client_ip(request),
        )
    except Exception:
        logger.exception('Unable to write audit log')



def notify_user(user, title, message, application=None):
    try:
        Notification.objects.create(user=user, application=application, title=title, message=message)
    except Exception:
        logger.exception('Unable to create notification')



def send_platform_email(subject, message, recipient_list):
    """Send email through a free HTTP provider when configured; fall back to Django email."""
    provider = getattr(settings, 'EMAIL_PROVIDER', 'console').lower()
    recipients = [r for r in recipient_list if r]
    if not recipients:
        return False
    try:
        if provider == 'brevo' and getattr(settings, 'BREVO_API_KEY', ''):
            import requests
            response = requests.post(
                'https://api.brevo.com/v3/smtp/email',
                headers={'api-key': settings.BREVO_API_KEY, 'accept': 'application/json', 'content-type': 'application/json'},
                json={'sender': {'email': settings.DEFAULT_FROM_EMAIL}, 'to': [{'email': r} for r in recipients], 'subject': subject, 'textContent': message},
                timeout=15,
            )
            response.raise_for_status()
            return True
        if provider == 'resend' and getattr(settings, 'RESEND_API_KEY', ''):
            import requests
            response = requests.post(
                'https://api.resend.com/emails',
                headers={'Authorization': f'Bearer {settings.RESEND_API_KEY}', 'Content-Type': 'application/json'},
                json={'from': settings.DEFAULT_FROM_EMAIL, 'to': recipients, 'subject': subject, 'text': message},
                timeout=15,
            )
            response.raise_for_status()
            return True
        if provider == 'console':
            logger.info('EMAIL [%s] to %s\n%s', subject, ', '.join(recipients), message)
            return True
        if provider in ('brevo', 'resend'):
            logger.warning('EMAIL_PROVIDER=%s is configured but its API key is missing.', provider)
            return False
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False)
        return True
    except Exception:
        logger.exception('Email delivery failed')
        return False



def send_admin_notification(subject, message, recipient_list=None):
    """Send email to admin(s) with error handling."""
    if recipient_list is None:
        recipient_list = [getattr(settings, 'CONTACT_EMAIL', settings.DEFAULT_FROM_EMAIL)]
    try:
        send_platform_email(subject, message, recipient_list)
    except Exception as e:
        logger.error(f"Failed to send admin notification: {e}")



def send_welcome_email(user):
    """Send welcome email to new user."""
    try:
        send_platform_email("Welcome to our platform", (f"Hi {user.username},\n\n" "Thank you for registering. You can now book appointments and apply for services.\n" "Visit our website to get started."), [user.email])
    except Exception as e:
        logger.error(f"Failed to send welcome email: {e}")



def send_payment_confirmation(application):
    """Send payment confirmation email to user and admin."""
    try:
        charge = get_service_charge(application.service)
        amount = application.total_paid or (charge.charge if charge else 0)
        business_name = get_business().business_name if get_business() else 'Matoshree Cyber Center'

        send_mail(
            subject=f"Payment Confirmed - Application #{application.id}",
            message=(
                f"Dear {application.full_name},\n\n"
                f"Your payment for {application.service.name} has been confirmed.\n"
                f"Receipt No: {application.receipt_number}\n"
                f"Amount Paid: ₹{amount}\n\n"
                f"Thank you for choosing our services.\n\n"
                f"Regards,\n{business_name}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[application.email],
            fail_silently=True,
        )
        # Admin notification
        send_admin_notification(
            subject=f"Payment Received - {application.full_name}",
            message=f"Payment of ₹{amount} received for {application.service.name}.\nReceipt: {application.receipt_number}"
        )
    except Exception as e:
        logger.error(f"Failed to send payment confirmation email: {e}")

