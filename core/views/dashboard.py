from ._imports import *
from .helpers import *
from ..services.notifications import notify_appointment_update

# Shared cache keys used by both admin and super-admin dashboard views.
DASHBOARD_CACHE_KEY = "digital_seva_admin_dashboard_common_v2"
DASHBOARD_CACHE_TTL = 90
SECTION_CACHE_TTL = 60

def _get_dashboard_common_data():
    cache_key = DASHBOARD_CACHE_KEY
    cached = cache.get(cache_key)
    if cached is not None:
        data = cached
    else:
        # Build serializable data (lists of dicts) - safe for cache
        data = {
            'services': list(Service.objects.values('id', 'name', 'category', 'active', 'icon', 'icon_color')),
            'appointments': list(Appointment.objects.select_related('service').values(
                'id', 'full_name', 'phone', 'email', 'service__name',
                'appointment_date', 'appointment_time', 'status', 'created_at'
            ).order_by('-appointment_date')[:100]),
            'contacts': list(Contact.objects.values('id', 'name', 'email', 'phone', 'subject', 'message', 'reply', 'replied', 'created_at')[:100]),
            'announcements': list(Announcement.objects.values('id', 'title', 'category', 'description', 'created_at')[:100]),
            'jobs': list(JobNotification.objects.values('id', 'title', 'organization', 'last_date', 'apply_link', 'description', 'icon')[:100]),
            'schemes': list(GovernmentScheme.objects.values('id', 'title', 'description', 'eligibility', 'last_date', 'image')[:100]),
            'forms_list': list(DownloadForm.objects.values('id', 'title', 'category', 'pdf', 'uploaded_at')[:100]),
            'servicecharges': list(ServiceCharge.objects.select_related('service').values('id', 'service__name', 'charge')),
            'gallery_images': list(Gallery.objects.values('id', 'title', 'category', 'image')[:100]),
            'business_info': BusinessInfo.objects.first(),
            'applications': list(Application.objects.select_related('user', 'service').values(
                'id', 'application_number', 'user__username', 'service__name', 'full_name', 'phone',
                'email', 'address', 'status', 'payment_status', 'created_at'
            ).order_by('-created_at')[:100]),
            'required_docs': list(RequiredDocument.objects.select_related('service').values(
                'id', 'service__name', 'document_name'
            ).order_by('service__name')),
            'team_members': list(TeamMember.objects.values('id', 'name', 'designation', 'bio', 'photo', 'order', 'is_active')),
        }
        cache.set(cache_key, data, DASHBOARD_CACHE_TTL)

    # Add forms (not cached)
    payment_settings_instance = PaymentSettings.objects.filter(is_active=True).first()
    if not payment_settings_instance:
        payment_settings_instance = PaymentSettings.objects.first()
        if not payment_settings_instance:
            payment_settings_instance = PaymentSettings.objects.create(is_active=False)

    data.update({
        'service_form': ServiceForm(),
        'announcement_form': AnnouncementForm(),
        'job_form': JobNotificationForm(),
        'scheme_form': GovernmentSchemeForm(),
        'appointment_form': AppointmentFormDashboard(),
        'contact_form': ContactFormDashboard(),
        'download_form': DownloadFormForm(),
        'servicecharge_form': ServiceChargeForm(),
        'gallery_form': GalleryForm(),
        'businessinfo_form': BusinessInfoForm(instance=BusinessInfo.objects.first()),
        'required_doc_form': RequiredDocumentForm(),
        'team_member_form': TeamMemberForm(),
        'payment_settings_form': PaymentSettingsForm(instance=payment_settings_instance),
        'payment_settings': payment_settings_instance,
    })
    return data



def _clear_section_cache(section):
    cache.delete(f'dashboard_section_{section}')



def _clear_all_section_caches():
    sections = [
        'services', 'appointments', 'contacts', 'announcements', 'jobs',
        'schemes', 'forms', 'servicecharges', 'gallery', 'requireddocs',
        'applications', 'users'
    ]
    for section in sections:
        cache.delete(f'dashboard_section_{section}')



def _handle_add(model_type, request, is_super):
    if model_type == 'service':
        form = ServiceForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Service added.")
            _clear_section_cache('services')
        else:
            messages.error(request, "Error adding service.")
    elif model_type == 'requireddoc':
        raw_docs = request.POST.get('document_name', '').strip()
        service_id = request.POST.get('service')
        if not service_id:
            messages.error(request, "Please select a service.")
            return
        doc_names = [name.strip() for name in raw_docs.split(',') if name.strip()]
        if not doc_names:
            messages.error(request, "Please enter at least one document name.")
            return
        service = get_object_or_404(Service, id=service_id)
        created = 0
        for doc_name in doc_names:
            doc_obj, created_flag = RequiredDocument.objects.get_or_create(
                service=service, document_name=doc_name
            )
            if created_flag:
                created += 1
        messages.success(request, f"{created} document(s) added for “{service.name}”.")
        _clear_section_cache('requireddocs')
    elif model_type == 'teammember':
        form = TeamMemberForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Team member added.")
            _clear_section_cache('teammembers')
        else:
            messages.error(request, "Error adding team member.")
    elif model_type == 'announcement':
        form = AnnouncementForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Announcement added.")
            _clear_section_cache('announcements')
        else:
            messages.error(request, "Error adding announcement.")
    elif model_type == 'job':
        form = JobNotificationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Job notification added.")
            _clear_section_cache('jobs')
        else:
            messages.error(request, "Error adding job.")
    elif model_type == 'scheme':
        form = GovernmentSchemeForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Scheme added.")
            _clear_section_cache('schemes')
        else:
            messages.error(request, "Error adding scheme.")
    elif model_type == 'appointment':
        form = AppointmentFormDashboard(request.POST)
        if form.is_valid():
            appointment = form.save()
            notify_appointment_update(appointment, event="booked")
            messages.success(request, "Appointment added.")
            _clear_section_cache('appointments')
        else:
            messages.error(request, "Error adding appointment.")
    elif model_type == 'contact':
        form = ContactFormDashboard(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Contact added.")
            _clear_section_cache('contacts')
        else:
            messages.error(request, "Error adding contact.")
    elif model_type == 'form':
        form = DownloadFormForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Download form uploaded.")
            _clear_section_cache('forms')
        else:
            messages.error(request, "Error uploading form.")
    elif model_type == 'servicecharge':
        form = ServiceChargeForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Service charge added.")
            _clear_section_cache('servicecharges')
        else:
            messages.error(request, "Error adding service charge.")
    elif model_type == 'gallery':
        form = GalleryForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Gallery image uploaded.")
            _clear_section_cache('gallery')
        else:
            messages.error(request, "Error uploading gallery image.")
    else:
        messages.error(request, "Unknown model type for add.")



def _handle_edit(model_type, obj_id, request):
    if model_type == 'service':
        instance = get_object_or_404(Service, id=obj_id)
        form = ServiceForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Service updated.")
            _clear_section_cache('services')
        else:
            messages.error(request, "Error updating service.")
    elif model_type == 'requireddoc':
        instance = get_object_or_404(RequiredDocument, id=obj_id)
        form = RequiredDocumentForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Required document updated.")
            _clear_section_cache('requireddocs')
        else:
            messages.error(request, "Error updating required document.")
    elif model_type == 'teammember':
        instance = get_object_or_404(TeamMember, id=obj_id)
        form = TeamMemberForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Team member updated.")
            _clear_section_cache('teammembers')
        else:
            messages.error(request, "Error updating team member.")
    elif model_type == 'announcement':
        instance = get_object_or_404(Announcement, id=obj_id)
        form = AnnouncementForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Announcement updated.")
            _clear_section_cache('announcements')
        else:
            messages.error(request, "Error updating announcement.")
    elif model_type == 'job':
        instance = get_object_or_404(JobNotification, id=obj_id)
        form = JobNotificationForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Job updated.")
            _clear_section_cache('jobs')
        else:
            messages.error(request, "Error updating job.")
    elif model_type == 'scheme':
        instance = get_object_or_404(GovernmentScheme, id=obj_id)
        form = GovernmentSchemeForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Scheme updated.")
            _clear_section_cache('schemes')
        else:
            messages.error(request, "Error updating scheme.")
    elif model_type == 'appointment':
        instance = get_object_or_404(Appointment, id=obj_id)
        previous_state = (instance.status, instance.appointment_date, instance.appointment_time)
        form = AppointmentFormDashboard(request.POST, instance=instance)
        if form.is_valid():
            appointment = form.save()
            current_state = (appointment.status, appointment.appointment_date, appointment.appointment_time)
            if current_state != previous_state:
                notify_appointment_update(appointment, previous_status=previous_state[0])
            messages.success(request, "Appointment updated.")
            _clear_section_cache('appointments')
        else:
            messages.error(request, "Error updating appointment.")
    elif model_type == 'contact':
        instance = get_object_or_404(Contact, id=obj_id)
        form = ContactFormDashboard(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Contact updated.")
            _clear_section_cache('contacts')
        else:
            messages.error(request, "Error updating contact.")
    elif model_type == 'form':
        instance = get_object_or_404(DownloadForm, id=obj_id)
        form = DownloadFormForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Form updated.")
            _clear_section_cache('forms')
        else:
            messages.error(request, "Error updating form.")
    elif model_type == 'servicecharge':
        instance = get_object_or_404(ServiceCharge, id=obj_id)
        form = ServiceChargeForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Service charge updated.")
            _clear_section_cache('servicecharges')
        else:
            messages.error(request, "Error updating service charge.")
    elif model_type == 'gallery':
        instance = get_object_or_404(Gallery, id=obj_id)
        form = GalleryForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Gallery image updated.")
            _clear_section_cache('gallery')
        else:
            messages.error(request, "Error updating gallery image.")
    elif model_type == 'businessinfo':
        if not obj_id:
            instance = BusinessInfo.objects.first()
            if not instance:
                instance = BusinessInfo()
        else:
            instance = get_object_or_404(BusinessInfo, id=obj_id)
        form = BusinessInfoForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Business info updated.")
            cache.delete('business_info')
            _clear_all_section_caches()
        else:
            messages.error(request, "Error updating business info.")



def _handle_delete(model_type, obj_id, request):
    if model_type == 'service':
        get_object_or_404(Service, id=obj_id).delete()
        messages.success(request, "Service deleted.")
        _clear_section_cache('services')
    elif model_type == 'announcement':
        get_object_or_404(Announcement, id=obj_id).delete()
        messages.success(request, "Announcement deleted.")
        _clear_section_cache('announcements')
    elif model_type == 'teammember':
        get_object_or_404(TeamMember, id=obj_id).delete()
        messages.success(request, "Team member deleted.")
        _clear_section_cache('teammembers')
    elif model_type == 'requireddoc':
        get_object_or_404(RequiredDocument, id=obj_id).delete()
        messages.success(request, "Required document deleted.")
        _clear_section_cache('requireddocs')
    elif model_type == 'job':
        get_object_or_404(JobNotification, id=obj_id).delete()
        messages.success(request, "Job deleted.")
        _clear_section_cache('jobs')
    elif model_type == 'scheme':
        get_object_or_404(GovernmentScheme, id=obj_id).delete()
        messages.success(request, "Scheme deleted.")
        _clear_section_cache('schemes')
    elif model_type == 'appointment':
        get_object_or_404(Appointment, id=obj_id).delete()
        messages.success(request, "Appointment deleted.")
        _clear_section_cache('appointments')
    elif model_type == 'contact':
        get_object_or_404(Contact, id=obj_id).delete()
        messages.success(request, "Contact deleted.")
        _clear_section_cache('contacts')
    elif model_type == 'form':
        get_object_or_404(DownloadForm, id=obj_id).delete()
        messages.success(request, "Form deleted.")
        _clear_section_cache('forms')
    elif model_type == 'servicecharge':
        get_object_or_404(ServiceCharge, id=obj_id).delete()
        messages.success(request, "Service charge deleted.")
        _clear_section_cache('servicecharges')
    elif model_type == 'gallery':
        get_object_or_404(Gallery, id=obj_id).delete()
        messages.success(request, "Gallery image deleted.")
        _clear_section_cache('gallery')
    else:
        messages.error(request, "Unknown model type for delete.")



def _handle_payment_settings(request):
    instance = PaymentSettings.objects.first() or PaymentSettings()
    form = PaymentSettingsForm(request.POST, request.FILES, instance=instance)
    if form.is_valid():
        payment_settings = form.save(commit=False)
        payment_settings.save()
        messages.success(request, "Payment settings updated.")
        cache.delete('payment_settings')
    else:
        logger.error(f"PaymentSettings form errors: {form.errors.as_json()}")
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(request, f"{field}: {error}")
        messages.error(request, "Please correct the errors below.")
    cache.delete(DASHBOARD_CACHE_KEY)
    _clear_all_section_caches()



def _handle_user_role_edit(request):
    user_id = request.POST.get('user_id')
    new_role = request.POST.get('new_role')
    if user_id and new_role:
        if new_role not in dict(User.ROLE_CHOICES):
            messages.error(request, 'Invalid role.')
            return
        user = get_object_or_404(User, id=user_id)
        old_role = user.role
        if user == request.user and new_role != 'superadmin':
            messages.error(request, 'You cannot remove your own superadmin role from this screen.')
            return
        user.role = new_role
        user.save(update_fields=['role'])
        audit(request, 'user_role_changed', user, {'old_role': old_role, 'new_role': new_role})
        messages.success(request, "User role updated.")
    cache.delete(DASHBOARD_CACHE_KEY)
    _clear_section_cache('users')



def _handle_dashboard_post(request, is_super=False):
    action = request.POST.get('action')
    model_type = request.POST.get('model_type')
    obj_id = request.POST.get('id')

    if action == 'add':
        _handle_add(model_type, request, is_super)
        cache.delete(DASHBOARD_CACHE_KEY)
        return redirect('superadmin_dashboard' if is_super else 'admin_dashboard')

    elif model_type == 'paymentsettings':
        _handle_payment_settings(request)
        return redirect('superadmin_dashboard' if is_super else 'admin_dashboard')

    elif action == 'edit':
        _handle_edit(model_type, obj_id, request)
        cache.delete(DASHBOARD_CACHE_KEY)
        if model_type == 'businessinfo':
            cache.delete('business_info')
        return redirect('superadmin_dashboard' if is_super else 'admin_dashboard')

    elif action == 'delete':
        _handle_delete(model_type, obj_id, request)
        cache.delete(DASHBOARD_CACHE_KEY)
        return redirect('superadmin_dashboard' if is_super else 'admin_dashboard')

    elif is_super and action == 'edit_user':
        _handle_user_role_edit(request)
        return redirect('superadmin_dashboard')

    return None



@login_required
@user_passes_test(is_admin)
def admin_dashboard(request):
    context = _get_dashboard_common_data()
    if request.method == 'POST':
        response = _handle_dashboard_post(request, is_super=False)
        if response:
            return response
    context['business'] = get_business()
    return render(request, 'dashboard.html', context)



@login_required
@user_passes_test(is_superadmin)
def superadmin_dashboard(request):
    context = _get_dashboard_common_data()
    context['users'] = User.objects.all().order_by('username').only('id', 'username', 'email', 'role', 'is_staff')
    if request.method == 'POST':
        response = _handle_dashboard_post(request, is_super=True)
        if response:
            return response
    context['business'] = get_business()
    return render(request, 'dashboard.html', context)



@login_required
@user_passes_test(is_admin)
def dashboard_section_data(request, section):
    cache_key = f'dashboard_section_{section}'
    data = cache.get(cache_key)
    if data is None:
        if section == 'services':
            data = {'services': list(Service.objects.values('id', 'name', 'category', 'active', 'icon', 'icon_color'))}
        elif section == 'appointments':
            data = {'appointments': list(Appointment.objects.select_related('service').values(
                'id', 'full_name', 'phone', 'email', 'service__name',
                'appointment_date', 'appointment_time', 'status', 'created_at'
            ).order_by('-appointment_date'))}
        elif section == 'contacts':
            data = {'contacts': list(Contact.objects.values('id', 'name', 'email', 'phone', 'subject', 'message', 'reply', 'replied', 'created_at'))}
        elif section == 'announcements':
            data = {'announcements': list(Announcement.objects.values('id', 'title', 'category', 'description', 'created_at'))}
        elif section == 'jobs':
            data = {'jobs': list(JobNotification.objects.values('id', 'title', 'organization', 'last_date', 'apply_link', 'description', 'icon'))}
        elif section == 'schemes':
            data = {'schemes': list(GovernmentScheme.objects.values('id', 'title', 'description', 'eligibility', 'last_date', 'image'))}
        elif section == 'forms':
            data = {'forms': list(DownloadForm.objects.values('id', 'title', 'category', 'pdf', 'uploaded_at'))}
        elif section == 'servicecharges':
            data = {'servicecharges': list(ServiceCharge.objects.select_related('service').values(
                'id', 'service__name', 'charge'))}
        elif section == 'gallery':
            data = {'gallery': list(Gallery.objects.values('id', 'title', 'category', 'image'))}
        elif section == 'requireddocs':
            data = {'requireddocs': list(RequiredDocument.objects.select_related('service').values(
                'id', 'service__name', 'document_name'))}
        elif section == 'applications':
            data = {'applications': list(Application.objects.select_related('user', 'service').values(
                'id', 'application_number', 'user__username', 'service__name', 'full_name', 'phone',
                'email', 'address', 'status', 'payment_status', 'created_at'
            ).order_by('-created_at'))}
        elif section == 'users' and is_superadmin(request.user):
            data = {'users': list(User.objects.values('id', 'username', 'email', 'role', 'is_staff'))}
        else:
            data = {'error': 'Invalid section.'}
        cache.set(cache_key, data, SECTION_CACHE_TTL)
    return JsonResponse(data)

