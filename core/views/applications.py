from ._imports import *
from .helpers import *

@login_required
def apply_service(request, service_id):
    service = get_object_or_404(Service, id=service_id, active=True)
    timer_key = f"apply_started_at_{service.pk}"
    if request.method != 'POST':
        request.session[timer_key] = timezone.now().timestamp()

    # Check existing pending application
    existing = Application.objects.filter(
        user=request.user,
        service=service,
        status__in=['pending', 'review']
    ).exists()
    if existing:
        messages.error(request, "You already have a pending application for this service.")
        return redirect('my_applications')

    required_docs = RequiredDocument.objects.filter(service=service)

    initial_data = {
        'full_name': request.user.get_full_name() or request.user.username,
        'phone': request.user.phone or '',
        'email': request.user.email,
        'address': request.user.address or '',
    }

    DocumentFormSet = formset_factory(DocumentUploadForm, extra=len(required_docs), max_num=len(required_docs))

    if request.method == 'POST':
        form = ApplicationForm(request.POST)
        formset = DocumentFormSet(request.POST, request.FILES)
        if form.is_valid() and formset.is_valid():
            # Create application (with payment pending if required)
            application = form.save(commit=False)
            application.user = request.user
            application.service = service
            application.status = 'pending'
            application.payment_status = 'pending'
            application.save()
            started_at = request.session.pop(timer_key, None)
            if started_at:
                try:
                    from ..models import FormCompletionMetric
                    elapsed = max(1, min(86400, int(timezone.now().timestamp() - float(started_at))))
                    FormCompletionMetric.objects.create(
                        user=request.user, service=service, elapsed_seconds=elapsed,
                        used_ocr=bool(request.session.pop(f'ocr_used_for_application_{service.pk}', False) or request.session.pop('ocr_used_for_application_current', False)),
                    )
                except Exception:
                    logger.exception('Unable to record application form completion metric')
            ApplicationStatusHistory.objects.create(application=application, old_status='', new_status='pending', changed_by=request.user, note='Application submitted')
            from ..services.notifications import notify_application_status
            notify_application_status(application, '', 'pending')
            notify_user(request.user, f"Application {application.application_number} submitted", f"Your {service.name} application has been submitted.", application)

            # Save documents
            for i, doc_form in enumerate(formset.cleaned_data):
                if doc_form:
                    doc_name = required_docs[i].document_name if i < len(required_docs) else 'Other'
                    DocumentUpload.objects.create(
                        application=application,
                        document_name=doc_name,
                        file=doc_form['file'],
                        is_mandatory=True,
                    )

            # If payment is required, redirect to checkout
            if service.payment_required:
                request.session['pending_app_id'] = application.id
                return redirect('payment_checkout', app_id=application.id)
            else:
                # No payment required – success
                send_admin_notification(
                    subject=f"New Application for {service.name} from {application.full_name}",
                    message=(
                        f'Name: {application.full_name}\n'
                        f'Phone: {application.phone}\n'
                        f'Email: {application.email}\n'
                        f'Service: {service.name}\n'
                        f'Address: {application.address}'
                    )
                )
                messages.success(request, "Your application has been submitted successfully.")
                return redirect('application_detail', app_id=application.id)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ApplicationForm(initial=initial_data)
        initial_docs = [{'document_name': doc.document_name} for doc in required_docs]
        formset = DocumentFormSet(initial=initial_docs)

    return render(request, 'apply_service.html', {
        'service': service,
        'required_docs': required_docs,
        'form': form,
        'formset': formset,
        'business': get_business(),
        'payment_settings': get_payment_settings(),
        'payment_required': service.payment_required,
    })


def track_application(request):
    application = None
    if request.method == 'POST' or request.GET.get('application_number'):
        number = (request.POST.get('application_number') or request.GET.get('application_number') or '').strip()
        phone = (request.POST.get('phone') or request.GET.get('phone') or '').strip()
        if number and phone:
            application = Application.objects.filter(application_number__iexact=number, phone=phone).select_related('service').first()
            if not application:
                messages.error(request, 'No application matched that application number and phone number.')
    return render(request, 'track_application.html', {'business': get_business(), 'application': application})


@login_required
def notifications(request):
    items = Notification.objects.filter(user=request.user).select_related('application')[:50]
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return render(request, 'notifications.html', {'business': get_business(), 'notifications': items})


@login_required
def document_download(request, doc_id):
    document = get_object_or_404(DocumentUpload.objects.select_related('application__user'), id=doc_id)
    if not (is_admin(request.user) or document.application.user_id == request.user.id):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    if not document.file:
        messages.error(request, 'This document is unavailable.')
        return redirect('application_detail', app_id=document.application_id)
    try:
        stored_basename = os.path.basename(document.file.name)
        if stored_basename.endswith('.enc'):
            stored_basename = stored_basename[:-4]
        extension = os.path.splitext(stored_basename)[1].lower()
        if extension not in {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff', '.doc', '.docx', '.xls', '.xlsx', '.odt', '.ods', '.txt', '.csv'}:
            extension = ''
        # Use the admin-defined document label rather than exposing the original
        # user-supplied filename or the random encrypted storage identifier.
        safe_label = re.sub(r'[^A-Za-z0-9_-]+', '-', document.document_name).strip('-_').lower()[:80]
        download_name = f"{safe_label or f'document-{document.pk}'}{extension}"
        response = FileResponse(document.file.open('rb'), as_attachment=True, filename=download_name)
        return response
    except Exception:
        messages.error(request, 'Unable to open this document.')
        return redirect('application_detail', app_id=document.application_id)


@login_required
def my_applications(request):
    applications = Application.objects.filter(user=request.user).order_by('-created_at').only(
        'id', 'application_number', 'service__name', 'status', 'payment_status', 'created_at'
    ).select_related('service')
    paginator = Paginator(applications, 10)
    page = request.GET.get('page')
    try:
        apps_page = paginator.page(page)
    except PageNotAnInteger:
        apps_page = paginator.page(1)
    except EmptyPage:
        apps_page = paginator.page(paginator.num_pages)
    return render(request, 'my_applications.html', {
        'applications': apps_page,
        'business': get_business(),
    })


@login_required
def application_detail(request, app_id):
    application = get_object_or_404(
        Application.objects.select_related('service', 'user'),
        id=app_id,
        user=request.user
    )
    documents = application.documents.all().only('id', 'document_name', 'file', 'verified', 'verification_status', 'verification_note', 'uploaded_at')
    return render(request, 'application_detail.html', {
        'application': application,
        'documents': documents,
        'status_history': application.status_history.select_related('changed_by').all(),
        'business': get_business(),
        'payment_settings': get_payment_settings(),
        'payment_required': application.service.payment_required,
    })


@login_required
@user_passes_test(is_admin)
def application_detail_ajax(request, app_id):
    app = get_object_or_404(Application, id=app_id)
    documents = app.documents.all().only('id', 'document_name', 'file', 'verified', 'verification_status')
    data = {
        'full_name': app.full_name,
        'phone': app.phone,
        'email': app.email,
        'address': app.address,
        'service': app.service.name,
        'status': app.get_status_display(),
        'created_at': app.created_at.strftime("%d %b %Y, %H:%M"),
        'documents': [
            {
                'name': doc.document_name,
                'url': reverse('document_download', kwargs={'doc_id': doc.id}),
                'verified': doc.verified,
            }
            for doc in documents
        ]
    }
    return JsonResponse(data)


@login_required
@user_passes_test(is_admin)
def application_admin_detail(request, app_id):
    application = get_object_or_404(
        Application.objects.select_related('service', 'user'),
        id=app_id
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_status':
            new_status = request.POST.get('status')
            if new_status in dict(Application.STATUS_CHOICES):
                old_status = application.status
                note = request.POST.get('note', '').strip()
                application.status = new_status
                application.admin_note = note or application.admin_note
                if new_status == 'rejected':
                    application.rejection_reason = note
                application.save()
                if old_status != new_status:
                    ApplicationStatusHistory.objects.create(application=application, old_status=old_status, new_status=new_status, changed_by=request.user, note=note)
                    notify_user(application.user, f"Application {application.application_number} updated", f"Your application status changed from {old_status.title()} to {application.get_status_display()}." + (f" Note: {note}" if note else ''), application)
                    from ..services.notifications import notify_application_status
                    notify_application_status(application, old_status, new_status)
                audit(request, 'application_status_changed', application, {'old_status': old_status, 'new_status': new_status})
                messages.success(request, "Status updated successfully.")
            else:
                messages.error(request, "Invalid status.")
            return redirect('application_admin_detail', app_id=app_id)

        elif action == 'delete_document':
            doc_id = request.POST.get('doc_id')
            doc = get_object_or_404(DocumentUpload, id=doc_id, application=application)
            doc.delete()
            messages.success(request, "Document deleted.")
            return redirect('application_admin_detail', app_id=app_id)

        elif action == 'add_document':
            doc_name = request.POST.get('document_name', '').strip()
            upload_form = DocumentUploadForm({'document_name': doc_name}, request.FILES)
            if doc_name and upload_form.is_valid():
                doc = upload_form.save(commit=False)
                doc.application = application
                doc.is_mandatory = False
                doc.save()
                audit(request, 'admin_document_uploaded', doc)
                messages.success(request, "Document uploaded.")
            else:
                messages.error(request, "Please provide a valid document name and PDF/JPG/PNG file under the size limit.")
            return redirect('application_admin_detail', app_id=app_id)

        elif action == 'verify_document':
            doc_id = request.POST.get('doc_id')
            doc = get_object_or_404(DocumentUpload, id=doc_id, application=application)
            new_doc_status = request.POST.get('verification_status', 'pending')
            if new_doc_status not in ('pending', 'verified', 'rejected'):
                messages.error(request, 'Invalid document status.')
                return redirect('application_admin_detail', app_id=app_id)
            doc.verification_status = new_doc_status
            doc.verified = new_doc_status == 'verified'
            doc.verified_by = request.user if doc.verified else None
            doc.verified_at = timezone.now() if doc.verified else None
            doc.verification_note = request.POST.get('verification_note', '').strip()
            doc.save()
            audit(request, 'document_verification_changed', doc, {'status': new_doc_status})
            messages.success(request, "Document verification updated.")
            return redirect('application_admin_detail', app_id=app_id)

        elif action == 'mark_payment_paid':
            if application.payment_status != 'paid':
                application.payment_status = 'paid'
                application.payment_date = timezone.now()
                application.receipt_number = application.generate_receipt_number()
                application.payment_method = application.payment_method or 'manual'
                charge = get_service_charge(application.service)
                application.service_amount = charge.charge if charge else 0
                application.razorpay_fee = 0
                application.gst_on_fee = 0
                application.total_paid = application.service_amount
                application.save()
                PaymentLog.objects.create(
                    application=application,
                    event_type='manual_confirmed',
                    amount=charge.charge if charge else 0,
                )
                notify_user(application.user, f"Payment received for {application.application_number}", f"Your payment for {application.service.name} was marked as paid.", application)
                audit(request, 'manual_payment_confirmed', application)
                send_payment_confirmation(application)
                messages.success(request, "Payment marked as paid manually.")
            else:
                messages.warning(request, "Payment already paid.")
            return redirect('application_admin_detail', app_id=app_id)

    payment_settings = get_payment_settings()

    context = {
        'application': application,
        'documents': application.documents.all().only(
            'id', 'document_name', 'file', 'is_mandatory', 'verified', 'verification_status', 'verification_note', 'verified_at', 'uploaded_at'
        ),
        'business': get_business(),
        'payment_settings': payment_settings,
    }
    return render(request, 'application_admin_detail.html', context)


@login_required
@user_passes_test(is_admin)
def split_pdf(request, pk):
    document = get_object_or_404(DocumentUpload, pk=pk)
    app = document.application

    if request.method == 'POST':
        pages_input = request.POST.get('pages', '').strip()
        if not pages_input:
            return render(request, 'split_pdf.html', {
                'document': document,
                'app': app,
                'error': "Please enter page numbers.",
            })

        try:
            with default_storage.open(document.file.name, 'rb') as f:
                reader = PdfReader(f)
                writer = PdfWriter()
                total_pages = len(reader.pages)

                selected_pages = []
                parts = pages_input.split(',')
                for part in parts:
                    part = part.strip()
                    if '-' in part:
                        start, end = part.split('-')
                        start = int(start)
                        end = int(end)
                        if start < 1 or end > total_pages or start > end:
                            raise ValueError
                        for p in range(start, end + 1):
                            selected_pages.append(p)
                    else:
                        p = int(part)
                        if p < 1 or p > total_pages:
                            raise ValueError
                        selected_pages.append(p)

                selected_pages = sorted(set(selected_pages))

                for page_num in selected_pages:
                    writer.add_page(reader.pages[page_num - 1])

                with tempfile.NamedTemporaryFile(suffix='.pdf', delete=True) as tmp:
                    writer.write(tmp)
                    tmp.seek(0)
                    response = FileResponse(
                        tmp,
                        as_attachment=True,
                        filename=f"split_{os.path.basename(document.file.name)[:-4] if document.file.name.endswith('.enc') else os.path.basename(document.file.name)}",
                    )
                    response._resource_closers = [lambda: tmp.close()]
                    return response

        except (ValueError, IndexError, Exception) as e:
            logger.warning(f"PDF split error: {e}")
            return render(request, 'split_pdf.html', {
                'document': document,
                'app': app,
                'error': "Invalid page numbers.",
            })

    return render(request, 'split_pdf.html', {
        'document': document,
        'app': app,
        'business': get_business(),
    })


@transaction.atomic
def _create_application_from_session_data(pending_data, request):
    """
    Internal helper to create an Application from session data.
    Returns the created Application object.
    Raises: Exception if duplicate application already exists.
    """
    service = get_object_or_404(Service, id=pending_data['service_id'])
    form_data = pending_data['form_data']
    temp_files = pending_data['temp_files']

    existing = Application.objects.filter(
        user=request.user,
        service=service,
        status__in=['pending', 'review']
    ).first()
    if existing:
        raise Exception("You already have a pending application for this service.")

    payment_method = pending_data.get('payment_method', 'upi')
    payment_app = pending_data.get('payment_app', '')
    utr_number = pending_data.get('utr_number', '')

    application = Application(
        user=request.user,
        service=service,
        full_name=form_data['full_name'],
        phone=form_data['phone'],
        email=form_data['email'],
        address=form_data['address'],
        extra_data=form_data.get('extra_data', {}),
        status='pending',
        payment_status='pending',
        payment_date=None,
        payment_method=payment_method,
        payment_app=payment_app,
        utr_number=utr_number,
        payment_transaction_id='',
    )
    application.save()
    ApplicationStatusHistory.objects.create(application=application, old_status='', new_status='pending', changed_by=request.user, note='Application submitted')
    notify_user(request.user, f"Application {application.application_number} submitted", f"Your {service.name} application and payment have been recorded.", application)
    notify_application_status(application, '', 'pending')

    # Save documents from local temp files
    for temp in temp_files:
        try:
            with open(temp['temp_path'], 'rb') as f:
                doc = DocumentUpload(
                    application=application,
                    document_name=temp['document_name'],
                    is_mandatory=True,
                )
                doc.file.save(temp['original_name'], File(f), save=False)
                doc.save()
            os.unlink(temp['temp_path'])
        except Exception as e:
            logger.error(f"Failed to save document {temp['document_name']}: {e}")
            raise

    send_admin_notification(
        subject=f"New Application for {service.name} from {application.full_name} (Paid)",
        message=(
            f'Name: {application.full_name}\n'
            f'Phone: {application.phone}\n'
            f'Email: {application.email}\n'
            f'Service: {service.name}\n'
            f'Address: {application.address}\n'
            f'Receipt: {application.receipt_number}'
        )
    )

    return application


@login_required
def create_application_from_session(request):
    pending_data = request.session.pop('pending_application', None)
    if not pending_data:
        messages.error(request, "No pending application found.")
        return redirect('services')

    try:
        application = _create_application_from_session_data(pending_data, request)
        messages.success(request, "Your application has been submitted and payment confirmed.")
        return redirect('application_detail', app_id=application.id)
    except Exception as e:
        logger.error(f"Application creation failed: {e}")
        for temp in pending_data.get('temp_files', []):
            try:
                os.unlink(temp['temp_path'])
            except OSError:
                pass
        messages.error(request, str(e) or "Failed to create application. Please contact support.")
        return redirect('services')


def get_pending_application_from_session(request):
    return request.session.get('pending_application', None)

