from ._imports import *
from .helpers import *

@login_required
@require_POST
def create_razorpay_order(request):
    app_id = request.POST.get('app_id')
    if not app_id:
        return JsonResponse({'error': 'Application ID missing'}, status=400)

    application = get_object_or_404(Application, id=app_id, user=request.user)
    if getattr(settings, 'PAYMENT_GATEWAY', 'manual') != 'razorpay' or not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        return JsonResponse({'error': 'Online gateway is not configured. Please use manual UPI or cash.'}, status=503)
    if application.payment_status == 'paid':
        return JsonResponse({'error': 'Payment already completed'}, status=400)

    charge = get_service_charge(application.service)
    if not charge:
        return JsonResponse({'error': 'No charge defined for this service'}, status=400)

    # Compute breakdown
    breakdown = compute_payment_breakdown(
        charge.charge,
        gst_rate=getattr(settings, 'GST_RATE', 0.18),
        fee_percent=getattr(settings, 'RAZORPAY_FEE_PERCENT', 2.0),
        fee_fixed=getattr(settings, 'RAZORPAY_FEE_FIXED', 0.0)
    )
    total_amount = breakdown['total']
    amount_in_paise = int(total_amount * 100)

    # Create Razorpay order
    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    order_data = {
        'amount': amount_in_paise,
        'currency': 'INR',
        'receipt': f'app_{application.id}',
        'payment_capture': 1,
        'notes': {
            'application_id': application.id,
            'user_id': application.user.id,
            'service_amount': str(breakdown['service_amount']),
            'fee': str(breakdown['fee']),
            'gst_on_fee': str(breakdown['gst_on_fee']),
            'total': str(breakdown['total']),
        }
    }
    try:
        order = client.order.create(data=order_data)
    except Exception as e:
        logger.error(f"Razorpay order creation failed: {e}")
        return JsonResponse({'error': 'Failed to create order. Please try again.'}, status=500)

    application.razorpay_order_id = order['id']
    application.service_amount = breakdown['service_amount']
    application.razorpay_fee = breakdown['fee']
    application.gst_on_fee = breakdown['gst_on_fee']
    application.total_paid = breakdown['total']
    application.save(update_fields=['razorpay_order_id', 'service_amount', 'razorpay_fee', 'gst_on_fee', 'total_paid'])

    return JsonResponse({
        'order_id': order['id'],
        'amount': amount_in_paise,
        'currency': 'INR',
        'key': settings.RAZORPAY_KEY_ID,
        'app_id': application.id,
        'breakdown': {
            'service_amount': str(breakdown['service_amount']),
            'fee': str(breakdown['fee']),
            'gst_on_fee': str(breakdown['gst_on_fee']),
            'total': str(breakdown['total']),
        }
    })


@login_required
@require_POST
def payment_success(request):
    app_id = request.GET.get('app_id')
    if not app_id:
        messages.error(request, "Application ID missing.")
        return redirect('services')

    application = get_object_or_404(Application, id=app_id, user=request.user)

    # Get Razorpay response from POST (Razorpay sends as POST)
    razorpay_payment_id = request.POST.get('razorpay_payment_id')
    razorpay_order_id = request.POST.get('razorpay_order_id')
    razorpay_signature = request.POST.get('razorpay_signature')

    if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature]):
        messages.error(request, "Incomplete payment verification data.")
        return redirect('application_detail', app_id=application.id)
    if not application.razorpay_order_id or not hmac.compare_digest(
        str(application.razorpay_order_id), str(razorpay_order_id)
    ):
        audit(request, 'razorpay_payment_order_mismatch', application, {'order_id': str(razorpay_order_id)[:100]})
        messages.error(request, "Payment verification failed. Please contact support.")
        return redirect('application_detail', app_id=application.id)
    if application.payment_status == 'paid':
        if application.razorpay_payment_id == razorpay_payment_id:
            messages.success(request, "This payment has already been confirmed.")
        else:
            messages.error(request, "This application is already marked as paid.")
        return redirect('application_detail', app_id=application.id)

    # Verify signature
    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    params_dict = {
        'razorpay_order_id': razorpay_order_id,
        'razorpay_payment_id': razorpay_payment_id,
        'razorpay_signature': razorpay_signature
    }
    try:
        client.utility.verify_payment_signature(params_dict)
    except razorpay.errors.SignatureVerificationError:
        logger.warning(f"Payment signature verification failed for app {app_id}")
        messages.error(request, "Payment verification failed. Please contact support.")
        return redirect('application_detail', app_id=application.id)

    # Preserve the expected amount saved when the order was created. This avoids
    # changes to tax/fee settings between order creation and payment completion
    # changing the amount used for the receipt.
    if application.total_paid is None or application.service_amount is None:
        charge = get_service_charge(application.service)
        if charge:
            breakdown = compute_payment_breakdown(
                charge.charge,
                gst_rate=getattr(settings, 'GST_RATE', 0.18),
                fee_percent=getattr(settings, 'RAZORPAY_FEE_PERCENT', 2.0),
                fee_fixed=getattr(settings, 'RAZORPAY_FEE_FIXED', 0.0)
            )
            application.service_amount = breakdown['service_amount']
            application.razorpay_fee = breakdown['fee']
            application.gst_on_fee = breakdown['gst_on_fee']
            application.total_paid = breakdown['total']
        else:
            application.service_amount = Decimal('0.00')
            application.razorpay_fee = Decimal('0.00')
            application.gst_on_fee = Decimal('0.00')
            application.total_paid = Decimal('0.00')

    # Update application
    application.razorpay_payment_id = razorpay_payment_id
    application.razorpay_signature = razorpay_signature
    application.payment_status = 'paid'
    application.payment_date = timezone.now()
    application.payment_method = 'razorpay'
    application.receipt_number = application.generate_receipt_number()
    application.save()

    # Create payment log
    PaymentLog.objects.create(
        application=application,
        event_type='captured',
        amount=application.total_paid or 0,
    )
    notify_user(application.user, f"Payment received for {application.application_number}", f"Your payment for {application.service.name} has been received.", application)
    audit(request, 'razorpay_payment_captured', application, {'payment_id': razorpay_payment_id})

    # Send confirmation email
    send_payment_confirmation(application)

    messages.success(request, "Payment successful! Your application is now confirmed.")
    return redirect('application_detail', app_id=application.id)


@login_required
def payment_failure(request):
    app_id = request.GET.get('app_id')
    if not app_id:
        messages.error(request, "Application ID missing.")
        return redirect('services')

    application = get_object_or_404(Application, id=app_id, user=request.user)
    PaymentLog.objects.create(
        application=application,
        event_type='failed',
        amount=0,
    )
    messages.error(request, "Payment was unsuccessful. You can try again from your applications.")
    return redirect('application_detail', app_id=application.id)


@login_required
def payment_checkout(request, app_id):
    application = get_object_or_404(Application, id=app_id, user=request.user)
    if application.payment_status == 'paid':
        messages.warning(request, "This application has already been paid.")
        return redirect('application_detail', app_id=app_id)

    charge = get_service_charge(application.service)
    if not charge:
        messages.error(request, "No charge defined for this service.")
        return redirect('application_detail', app_id=app_id)

    razorpay_enabled = bool(getattr(settings, 'PAYMENT_GATEWAY', 'manual') == 'razorpay' and settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)
    breakdown = compute_payment_breakdown(
        charge.charge,
        gst_rate=getattr(settings, 'GST_RATE', 0.18),
        fee_percent=getattr(settings, 'RAZORPAY_FEE_PERCENT', 2.0) if razorpay_enabled else 0,
        fee_fixed=getattr(settings, 'RAZORPAY_FEE_FIXED', 0.0) if razorpay_enabled else 0,
    )

    context = {
        'application': application,
        'business': get_business(),
        'payment_settings': get_payment_settings(),
        'razorpay_key': settings.RAZORPAY_KEY_ID,
        'breakdown': breakdown,
        'razorpay_enabled': razorpay_enabled,
    }
    return render(request, 'payment_checkout.html', context)


@csrf_exempt
@require_POST
def razorpay_webhook(request):
    """Process only signed, captured Razorpay events and make them idempotent."""
    import hashlib
    import hmac

    if settings.PAYMENT_GATEWAY != 'razorpay' or not settings.RAZORPAY_WEBHOOK_SECRET:
        return JsonResponse({'error': 'Webhook is not configured.'}, status=503)

    supplied_signature = request.headers.get('X-Razorpay-Signature', '')
    expected_signature = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode('utf-8'), request.body, hashlib.sha256
    ).hexdigest()
    if not supplied_signature or not hmac.compare_digest(supplied_signature, expected_signature):
        logger.warning('Rejected Razorpay webhook with an invalid signature')
        audit(request, 'razorpay_webhook_signature_rejected', details={'provider': 'razorpay'})
        return JsonResponse({'error': 'Invalid signature.'}, status=401)

    try:
        event_payload = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    if not isinstance(event_payload, dict):
        return JsonResponse({'error': 'Webhook payload must be a JSON object.'}, status=400)

    event_name = event_payload.get('event', '')
    if event_name != 'payment.captured':
        audit(request, 'razorpay_webhook_ignored', details={'event': str(event_name)[:80]})
        return JsonResponse({'status': 'ignored'})

    payload_wrapper = event_payload.get('payload') or {}
    payment_wrapper = payload_wrapper.get('payment', {}) if isinstance(payload_wrapper, dict) else {}
    payment = (payment_wrapper.get('entity') or {}) if isinstance(payment_wrapper, dict) else {}
    if not isinstance(payment, dict):
        return JsonResponse({'error': 'Payment payload is invalid.'}, status=400)
    order_id = payment.get('order_id')
    payment_id = payment.get('id')
    if not order_id or not payment_id or payment.get('status') != 'captured':
        return JsonResponse({'error': 'Captured payment details are missing.'}, status=400)

    try:
        application = Application.objects.select_related('user', 'service').get(razorpay_order_id=order_id)
    except Application.DoesNotExist:
        audit(request, 'razorpay_webhook_unknown_order', details={'order_id': str(order_id)[:100]})
        return JsonResponse({'error': 'Unknown order.'}, status=404)

    # Verify amount and currency against the server-stored order total. Never
    # trust the webhook's amount alone to choose the amount recorded as paid.
    try:
        incoming_amount = int(payment.get('amount'))
        expected_amount = int(Decimal(str(application.total_paid)) * 100)
    except (TypeError, ValueError, ArithmeticError):
        return JsonResponse({'error': 'Payment amount is invalid.'}, status=400)
    if payment.get('currency') != 'INR' or incoming_amount != expected_amount:
        audit(request, 'razorpay_webhook_amount_mismatch', application, {
            'order_id': str(order_id)[:100], 'currency': str(payment.get('currency', ''))[:8]
        })
        return JsonResponse({'error': 'Payment amount did not match the order.'}, status=400)

    with transaction.atomic():
        application = Application.objects.select_for_update().select_related('user', 'service').get(pk=application.pk)
        if application.payment_status == 'paid':
            if application.razorpay_payment_id == payment_id:
                return JsonResponse({'status': 'already_processed'})
            audit(request, 'razorpay_webhook_duplicate_payment_rejected', application, {'order_id': str(order_id)[:100]})
            return JsonResponse({'error': 'Order has already been paid.'}, status=409)
        application.razorpay_payment_id = payment_id
        application.payment_status = 'paid'
        application.payment_date = timezone.now()
        application.payment_method = 'razorpay'
        if not application.receipt_number:
            application.receipt_number = application.generate_receipt_number()
        application.save(update_fields=[
            'razorpay_payment_id', 'payment_status', 'payment_date', 'payment_method', 'receipt_number'
        ])
        PaymentLog.objects.create(application=application, event_type='captured', amount=application.total_paid or 0)

    audit(request, 'razorpay_payment_captured_webhook', application, {'payment_id': str(payment_id)[:100]})
    notify_user(application.user, f'Payment received for {application.application_number}',
                f'Your payment for {application.service.name} has been received.', application)
    send_payment_confirmation(application)
    return JsonResponse({'status': 'processed'})


@login_required
@require_POST
def mark_payment_done(request, app_id):
    """Manual payment confirmation (UPI or Cash) – kept for admin override."""
    # Helper to validate UPI details
    def validate_upi_details(method, payment_app, utr):
        if method != 'upi':
            return True, None
        if not payment_app:
            return False, "Please select a payment app."
        if not utr:
            return False, "UTR number is required for UPI payments."
        if not re.match(r'^[A-Za-z0-9]{12,16}$', utr):
            return False, "Invalid UTR format. It must be 12-16 alphanumeric characters."
        return True, None

    # Check if this is a pending application (app_id == 0)
    if app_id == 0:
        pending_data = request.session.get('pending_application', None)
        if not pending_data:
            messages.error(request, "No pending application found.")
            return redirect('services')

        service = get_object_or_404(Service, id=pending_data['service_id'])
        payment_settings = get_payment_settings()
        method = request.POST.get('payment_method', 'upi')
        if method == 'upi' and not payment_settings.upi_enabled:
            messages.error(request, "UPI payments are not enabled.")
            return redirect('payment_checkout', service_id=service.id)
        if method == 'cash' and not payment_settings.cash_enabled:
            messages.error(request, "Cash payments are not enabled.")
            return redirect('payment_checkout', service_id=service.id)

        utr = request.POST.get('utr_number', '').strip()
        payment_app = request.POST.get('payment_app', '').strip()

        valid, error_msg = validate_upi_details(method, payment_app, utr)
        if not valid:
            messages.error(request, error_msg)
            return redirect('payment_checkout', service_id=service.id)

        pending_data['payment_method'] = method
        pending_data['utr_number'] = utr
        pending_data['payment_app'] = payment_app
        request.session['pending_application'] = pending_data

        try:
            application = _create_application_from_session_data(pending_data, request)
        except Exception as e:
            logger.error(f"Application creation failed: {e}")
            request.session.pop('pending_application', None)
            messages.error(request, str(e) or "Failed to create application.")
            return redirect('services')

        request.session.pop('pending_application', None)
        messages.success(request, "Your application has been submitted and payment confirmed.")
        return redirect('application_detail', app_id=application.id)

    # --- Existing application (app_id > 0) ---
    application = get_object_or_404(Application, id=app_id, user=request.user)

    if application.payment_status == 'paid':
        messages.warning(request, "Payment already processed.")
        return redirect('application_detail', app_id=app_id)

    payment_settings = get_payment_settings()
    method = request.POST.get('payment_method', 'upi')
    if method == 'upi' and not payment_settings.upi_enabled:
        messages.error(request, "UPI payments are not enabled.")
        return redirect('application_detail', app_id=app_id)
    if method == 'cash' and not payment_settings.cash_enabled:
        messages.error(request, "Cash payments are not enabled.")
        return redirect('application_detail', app_id=app_id)

    time_limit = timezone.now() - timedelta(hours=24)
    if application.created_at < time_limit:
        messages.error(request, "Payment window expired. Please contact admin.")
        return redirect('application_detail', app_id=app_id)

    utr = request.POST.get('utr_number', '').strip()
    payment_app = request.POST.get('payment_app', '').strip()

    valid, error_msg = validate_upi_details(method, payment_app, utr)
    if not valid:
        messages.error(request, error_msg)
        return redirect('application_detail', app_id=app_id)

    application.payment_status = 'pending'
    application.payment_method = method
    application.utr_number = utr
    application.payment_app = payment_app
    application.payment_transaction_id = utr or ''
    application.save()

    charge = get_service_charge(application.service)
    PaymentLog.objects.create(
        application=application,
        event_type='manual_submitted',
        amount=charge.charge if charge else 0,
    )
    notify_user(application.user, f"Payment submitted for {application.application_number}", "Your payment details were submitted and are awaiting admin verification.", application)
    audit(request, 'manual_payment_submitted', application, {'method': method, 'utr': utr})
    send_admin_notification(
        subject=f"Payment verification required - {application.application_number}",
        message=f"{application.full_name} submitted {method} payment for {application.service.name}. UTR: {utr or 'Not provided'}."
    )
    messages.success(request, "Payment details submitted. The center will verify your payment.")
    cache.delete('reports_data')
    return redirect('application_detail', app_id=app_id)


@login_required
def download_receipt(request, app_id):
    application = get_object_or_404(Application, id=app_id, user=request.user)
    if application.payment_status != 'paid':
        messages.error(request, "No payment record found.")
        return redirect('application_detail', app_id=app_id)

    # ---- Data ----
    charge = get_service_charge(application.service)
    if not charge:
        messages.error(request, "Service charge missing.")
        return redirect('application_detail', app_id=app_id)

    # Use the amount actually recorded at payment time; manual UPI/cash has no gateway fee.
    service_amount = application.service_amount or charge.charge
    fee = application.razorpay_fee or Decimal('0.00')
    gst_on_fee = application.gst_on_fee or Decimal('0.00')
    total_amount = application.total_paid or (service_amount + fee + gst_on_fee)

    business = get_business()

    # ---- QR code with signed public verification URL ----
    qr_img = None
    try:
        import qrcode
        from django.core import signing
        verification_token = signing.dumps(
            {"application_id": application.pk, "receipt_number": application.receipt_number},
            salt="matoshree-receipt-verification", compress=True,
        )
        verification_url = request.build_absolute_uri(
            reverse("verify_receipt", kwargs={"token": verification_token})
        )
        qr_buffer = BytesIO()
        qrcode.make(verification_url).save(qr_buffer, format="PNG")
        qr_buffer.seek(0)
        qr_img = Image(qr_buffer, width=1.0*inch, height=1.0*inch)
    except Exception:
        logger.exception("Could not create the receipt verification QR code")

    # ---- Find and register the font ----
    possible_font_paths = [
        os.path.join(settings.BASE_DIR, 'static', 'fonts', 'dejavu-fonts-ttf-2.37', 'ttf', 'DejaVuSans.ttf'),
        os.path.join(settings.BASE_DIR, 'static', 'fonts', 'dejavu-fonts-ttf-2.37', 'DejaVuSans.ttf'),
        os.path.join(settings.BASE_DIR, 'static', 'fonts', 'DejaVuSans.ttf'),
        os.path.join(settings.BASE_DIR, 'corematoshree', 'static', 'fonts', 'DejaVuSans.ttf'),
    ]
    font_name = 'Helvetica'
    for font_path in possible_font_paths:
        if os.path.exists(font_path):
            try:
                pdfmetrics.registerFont(TTFont('DejaVuSans', font_path))
                font_name = 'DejaVuSans'
                logger.info(f"Loaded font from {font_path}")
                break
            except Exception as e:
                logger.warning(f"Failed to load font from {font_path}: {e}")
    if font_name == 'Helvetica':
        logger.warning("DejaVuSans not found, using Helvetica. Rs. sign may not display correctly.")

    # ---- PDF setup ----
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=0.6*inch,
        leftMargin=0.6*inch,
        topMargin=0.6*inch,
        bottomMargin=0.6*inch,
    )

    styles = getSampleStyleSheet()

    def create_style(name, parent, **kwargs):
        return ParagraphStyle(name, parent=styles[parent], fontName=font_name, **kwargs)

    brand_style = create_style('BrandStyle', 'Heading1', fontSize=22, textColor=colors.HexColor('#1a1a2e'), alignment=TA_LEFT, spaceAfter=2)
    sub_style = create_style('SubStyle', 'Normal', fontSize=9, textColor=colors.HexColor('#64748b'), alignment=TA_LEFT, spaceAfter=1)
    receipt_title_style = create_style('ReceiptTitle', 'Heading2', fontSize=16, textColor=colors.HexColor('#0f172a'), alignment=TA_CENTER, spaceAfter=4)
    success_style = create_style('SuccessStyle', 'Heading2', fontSize=14, textColor=colors.HexColor('#16a34a'), alignment=TA_CENTER, spaceAfter=6)
    amount_style = create_style('AmountStyle', 'Heading1', fontSize=32, textColor=colors.HexColor('#2563eb'), alignment=TA_CENTER, spaceAfter=8)
    section_title = create_style('SectionTitle', 'Heading4', fontSize=11, textColor=colors.HexColor('#334155'), alignment=TA_LEFT, spaceAfter=4, spaceBefore=8)
    label_style = create_style('LabelStyle', 'Normal', fontSize=9, textColor=colors.HexColor('#94a3b8'), alignment=TA_LEFT, spaceAfter=2)
    value_style = create_style('ValueStyle', 'Normal', fontSize=9, textColor=colors.HexColor('#0f172a'), alignment=TA_LEFT, spaceAfter=2)
    total_style = create_style('TotalStyle', 'Normal', fontSize=12, textColor=colors.HexColor('#0f172a'), alignment=TA_RIGHT, spaceAfter=2)
    footer_style = create_style('FooterStyle', 'Normal', fontSize=8, textColor=colors.HexColor('#94a3b8'), alignment=TA_CENTER, spaceAfter=2)
    normal_style = create_style('NormalStyle', 'Normal', fontSize=9, textColor=colors.HexColor('#0f172a'), alignment=TA_LEFT)

    story = []

    # ---- Header ----
    logo_img = None
    if business and business.logo:
        try:
            if default_storage.exists(business.logo.name):
                with default_storage.open(business.logo.name, 'rb') as f:
                    logo_img = Image(f, width=1.2*inch, height=1.2*inch)
        except Exception as e:
            logger.warning(f"Could not load logo: {e}")
            logo_img = None

    if logo_img:
        header_data = [[logo_img, Paragraph(f"<b>{business.business_name}</b>", brand_style)]]
        header_table = Table(header_data, colWidths=[1.5*inch, 4.5*inch])
    else:
        header_data = [[Paragraph(f"<b>{business.business_name}</b>", brand_style)]]
        header_table = Table(header_data, colWidths=[6*inch])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('LEFTPADDING', (0,0), (-1,-1), 0),
        ('RIGHTPADDING', (0,0), (-1,-1), 0),
    ]))
    story.append(header_table)

    # Business details
    details = []
    if business and business.address:
        details.append(f"Address: {business.address}")
    if business and business.phone:
        details.append(f"Phone: {business.phone}")
    if business and business.email:
        details.append(f"Email: {business.email}")
    if business and business.gstin:
        details.append(f"GSTIN: {business.gstin}")
    elif business and business.registration_number:
        details.append(f"Reg. No.: {business.registration_number}")

    if details:
        story.append(Paragraph("  |  ".join(details), sub_style))

    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#e2e8f0'), spaceBefore=2, spaceAfter=2))

    # ---- Title ----
    story.append(Paragraph("PAYMENT RECEIPT", receipt_title_style))
    story.append(Spacer(1, 0.1*inch))
    story.append(HRFlowable(width="60%", thickness=1, color=colors.HexColor('#3b82f6'), spaceBefore=2, spaceAfter=4))

    # ---- Status & Amount ----
    story.append(Paragraph("Payment Successful", success_style))
    story.append(Paragraph(f"₹ {total_amount:,.2f}", amount_style))
    story.append(HRFlowable(width="40%", thickness=1, color=colors.HexColor('#22c55e'), spaceBefore=2, spaceAfter=6))

    # ---- Transaction Details (Razorpay specific) ----
    trans_data = [
        ["Receipt No.", application.receipt_number or 'N/A'],
        ["Date & Time", application.payment_date.strftime('%d %b %Y, %I:%M %p') if application.payment_date else 'N/A'],
        ["Razorpay Payment ID", application.razorpay_payment_id or 'N/A'],
        ["Payment Method", application.get_payment_method_display() or 'N/A'],
    ]
    trans_table = Table([[Paragraph(f"<b>{label}</b>", label_style), Paragraph(value, value_style)] for label, value in trans_data],
                        colWidths=[2.2*inch, 3.8*inch])
    trans_table.setStyle(TableStyle([
        ('FONTNAME', (0,0), (-1,-1), font_name),
        ('FONTSIZE', (0,0), (-1,-1), 9),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f8fafc')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(trans_table)
    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#e2e8f0'), spaceBefore=2, spaceAfter=2))

    # ---- Breakdown Table (replaces old GST tax logic) ----
    breakdown_rows = [
        ['Service Charge', f'₹{service_amount:,.2f}'],
        ['Razorpay Fee', f'₹{fee:,.2f}'],
        ['GST on Fee (18%)', f'₹{gst_on_fee:,.2f}'],
        ['Total', f'₹{total_amount:,.2f}'],
    ]
    breakdown_table = Table(breakdown_rows, colWidths=[4*inch, 2*inch])
    breakdown_table.setStyle(TableStyle([
        ('FONTNAME', (0,0), (-1,-1), font_name),
        ('FONTSIZE', (0,0), (-1,-1), 10),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f8fafc')),
        ('ALIGN', (1,0), (1,-1), 'RIGHT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 5),
        ('LINEABOVE', (0,-1), (-1,-1), 1, colors.HexColor('#0f172a')),
        ('FONTNAME', (0,-1), (-1,-1), font_name),
        ('TEXTCOLOR', (0,-1), (-1,-1), colors.HexColor('#0f172a')),
        ('FONTSIZE', (0,-1), (-1,-1), 12),
    ]))
    story.append(breakdown_table)
    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#e2e8f0'), spaceBefore=2, spaceAfter=2))

    # ---- Customer & Service Details ----
    customer_data = [
        [Paragraph("<b>Customer Details</b>", section_title)],
        [Paragraph(f"Name: {application.full_name}", value_style)],
        [Paragraph(f"Phone: {application.phone}", value_style)],
        [Paragraph(f"Email: {application.email}", value_style)],
        [Paragraph(f"Address: {application.address}", value_style)],
    ]
    cust_table = Table(customer_data, colWidths=[3*inch])
    cust_table.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 3),
        ('FONTNAME', (0,0), (-1,-1), font_name),
    ]))

    service_data = [
        [Paragraph("<b>Service Details</b>", section_title)],
        [Paragraph(f"Service: {application.service.name}", value_style)],
        [Paragraph(f"Service Charge: ₹{service_amount:,.2f}", value_style)],
        [Paragraph(f"Total Paid: ₹{total_amount:,.2f}", value_style)],
        [Paragraph("Status: Paid", value_style)],
    ]
    serv_table = Table(service_data, colWidths=[3*inch])
    serv_table.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 3),
        ('FONTNAME', (0,0), (-1,-1), font_name),
    ]))

    combined = Table([[cust_table, serv_table]], colWidths=[3*inch, 3*inch])
    combined.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('LEFTPADDING', (0,0), (-1,-1), 0),
        ('RIGHTPADDING', (0,0), (-1,-1), 0),
    ]))
    story.append(combined)
    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#e2e8f0'), spaceBefore=2, spaceAfter=2))

    # ---- QR Code (public verification link) ----
    if qr_img:
        qr_table = Table([[qr_img]], colWidths=[1.5*inch])
        qr_table.setStyle(TableStyle([
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(qr_table)
        story.append(Paragraph("Scan to verify", normal_style))
        story.append(Spacer(1, 0.1*inch))

    # ---- Footer ----
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#e2e8f0'), spaceBefore=4, spaceAfter=4))
    story.append(Paragraph("Thank you for your payment. This is a system-generated receipt.", footer_style))
    story.append(Paragraph(f"Verified on: {timezone.now().strftime('%d %b %Y %I:%M %p')}", footer_style))
    support_email = business.email if business and business.email else 'the center'
    story.append(Paragraph(f"For support, contact us at {support_email}", footer_style))
    story.append(Paragraph(f"© {timezone.now().year} {business.business_name if business else 'Matoshree Cyber Center'}. All rights reserved.", footer_style))

    doc.build(story)
    buffer.seek(0)
    return FileResponse(
        buffer,
        as_attachment=True,
        filename=f"receipt_{application.receipt_number}.pdf"
    )

