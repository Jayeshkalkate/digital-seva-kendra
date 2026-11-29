from ._imports import *
from django.db.models import Prefetch
from .helpers import *

def home(request):
    all_gallery = Gallery.objects.all().order_by('-id')
    valid_gallery = [
        img for img in all_gallery
        if img.image and default_storage.exists(img.image.name)
    ]
    context = {
        'business': get_business(),
        'services': Service.objects.filter(active=True)[:8].only('name', 'description', 'icon', 'icon_color'),
        'announcements': Announcement.objects.all()[:5].only('title', 'category', 'description', 'created_at'),
        'reviews': Review.objects.filter(approved=True)[:6].only('customer_name', 'review', 'rating', 'created_at'),
        'gallery': valid_gallery[:8],
        'charges': ServiceCharge.objects.select_related('service').all()[:3].only('service__name', 'charge'),
    }
    return render(request, 'homepage.html', context)



@cache_page(60 * 15)
def about(request):
    business = get_business()
    certifications = []
    if business and business.certifications:
        certifications = business.certifications.splitlines()

    team_members = TeamMember.objects.filter(is_active=True).order_by('order', 'name')

    context = {
        'business': business,
        'services': Service.objects.filter(active=True).only('name', 'icon'),
        'charges': ServiceCharge.objects.select_related('service').all().only('service__name', 'charge'),
        'certifications': certifications,
        'team_members': team_members,
    }
    return render(request, 'aboutus.html', context)



@cache_page(60 * 15)
def team(request):
    members = TeamMember.objects.filter(is_active=True).order_by('order', 'name').only(
        'id', 'name', 'designation', 'bio', 'photo'
    )
    paginator = Paginator(members, 12)
    page = request.GET.get('page')
    try:
        members_page = paginator.page(page)
    except PageNotAnInteger:
        members_page = paginator.page(1)
    except EmptyPage:
        members_page = paginator.page(paginator.num_pages)
    return render(request, 'team.html', {
        'business': get_business(),
        'members': members_page,
    })



def services(request):
    search_query = (request.GET.get("q") or "").strip()
    services_qs = Service.objects.filter(active=True).order_by('name').only('id', 'name', 'category', 'description', 'icon', 'icon_color')
    if search_query:
        services_qs = services_qs.filter(
            Q(name__icontains=search_query) | Q(category__icontains=search_query) | Q(description__icontains=search_query)
        )
    paginator = Paginator(services_qs, 12)
    page = request.GET.get('page')
    try:
        services_page = paginator.page(page)
    except PageNotAnInteger:
        services_page = paginator.page(1)
    except EmptyPage:
        services_page = paginator.page(paginator.num_pages)
    return render(request, 'services.html', {
        'business': get_business(),
        'services': services_page,
        'search_query': search_query,
    })



def service_detail(request, slug):
    # The sitemap/templates build slugs with slugify(name); names containing
    # punctuation (e.g. "PAN & Aadhaar") cannot be recovered via name__iexact, so
    # match on the slugified name instead of 404-ing.
    service = Service.objects.filter(active=True, name__iexact=slug.replace('-', ' ')).first()
    if service is None:
        service = next((s for s in Service.objects.filter(active=True) if slugify(s.name) == slug.lower()), None)
    if service is None:
        raise Http404("Service not found")
    return render(request, 'service_detail.html', {
        'business': get_business(),
        'service': service,
        'charge': get_service_charge(service),
        'required_docs': RequiredDocument.objects.filter(service=service).order_by('document_name'),
    })



def gallery(request):
    all_images = Gallery.objects.all().order_by('-id')
    valid_images = [
        img for img in all_images
        if img.image and default_storage.exists(img.image.name)
    ]
    paginator = Paginator(valid_images, 12)
    page = request.GET.get('page')
    try:
        images_page = paginator.page(page)
    except PageNotAnInteger:
        images_page = paginator.page(1)
    except EmptyPage:
        images_page = paginator.page(paginator.num_pages)
    return render(request, 'gallery.html', {
        'business': get_business(),
        'images': images_page,
    })



def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            contact = form.save()
            send_admin_notification(
                subject=f"New Contact Message from {contact.name}",
                message=(
                    f'Name: {contact.name}\n'
                    f'Email: {contact.email}\n'
                    f'Phone: {contact.phone}\n'
                    f'Message:\n{contact.message}'
                )
            )
            messages.success(request, "Your message has been sent successfully.")
            return redirect('contact')
    else:
        form = ContactForm()
    return render(request, 'contactus.html', {
        'business': get_business(),
        'form': form,
    })



def appointment(request):
    if request.method == 'POST':
        form = AppointmentForm(request.POST)
        if form.is_valid():
            try:
                from django.db import IntegrityError, transaction
                with transaction.atomic():
                    appointment = form.save()
            except IntegrityError:
                form.add_error(None, "That appointment slot was just booked. Please choose another time.")
            else:
                from ..services.notifications import notify_appointment_update
                notify_appointment_update(appointment, event="booked")
                send_admin_notification(
                    subject=f"New Appointment from {appointment.full_name}",
                    message=(
                        f'Name: {appointment.full_name}\n'
                        f'Phone: {appointment.phone}\n'
                        f'Email: {appointment.email}\n'
                        f'Service: {appointment.service.name}\n'
                        f'Date: {appointment.appointment_date} at {appointment.appointment_time}\n'
                        f'Message: {appointment.message}'
                    )
                )
                messages.success(request, "Appointment booked successfully.")
                return redirect('appointment')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = AppointmentForm()
    return render(request, 'appointment.html', {
        'business': get_business(),
        'form': form,
        'services': Service.objects.filter(active=True).only('id', 'name'),
    })



@cache_page(60 * 60)
def faq(request):
    return render(request, 'faq.html', {
        'business': get_business(),
        'faqs': FAQ.objects.all().only('question', 'answer'),
    })



def documents(request):
    search_query = (request.GET.get("q") or "").strip()
    selected_service_id = (request.GET.get("service") or "").strip()
    services_qs = Service.objects.filter(active=True).order_by("name")
    if selected_service_id.isdigit():
        services_qs = services_qs.filter(pk=int(selected_service_id))
    if search_query:
        services_qs = services_qs.filter(
            Q(name__icontains=search_query) | Q(category__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(requireddocument__document_name__icontains=search_query)
        ).distinct()
    services_list = services_qs.prefetch_related(Prefetch(
        "requireddocument_set",
        queryset=RequiredDocument.objects.order_by("document_name"),
        to_attr="document_items",
    ))
    return render(request, 'required_document.html', {
        'business': get_business(),
        'services': services_list,
        'search_query': search_query,
        'selected_service_id': selected_service_id,
    })


def downloads(request):
    search_query = (request.GET.get("q") or "").strip()
    forms_qs = DownloadForm.objects.all().order_by('-uploaded_at').only('id', 'title', 'category', 'pdf')
    if search_query:
        forms_qs = forms_qs.filter(Q(title__icontains=search_query) | Q(category__icontains=search_query))
    paginator = Paginator(forms_qs, 30)
    page = request.GET.get('page')
    try:
        forms_page = paginator.page(page)
    except PageNotAnInteger:
        forms_page = paginator.page(1)
    except EmptyPage:
        forms_page = paginator.page(paginator.num_pages)
    official_forms = [
        {"title": "Aadhaar enrolment & update forms", "category": "UIDAI · Government of India", "description": "Official forms and supporting-document guidance for Aadhaar enrolment and updates.", "url": "https://uidai.gov.in/en/enrolment-documents"},
        {"title": "PAN application and correction", "category": "Income Tax Department / Protean", "description": "Current PAN application types, instructions and online application links.", "url": "https://tinpan.proteantech.in/services/pan/pan-index.html"},
        {"title": "Voter registration forms (Forms 6, 6A, 7 and 8)", "category": "Election Commission of India", "description": "New voter registration, overseas voter registration, deletion and corrections.", "url": "https://voters.eci.gov.in/"},
        {"title": "Passport Seva application", "category": "Ministry of External Affairs", "description": "Official Passport Seva portal for new and re-issue passport applications.", "url": "https://services2.passportindia.gov.in/forms/Home/homeScreen"},
        {"title": "Udyam / MSME registration", "category": "Ministry of MSME", "description": "Government of India Udyam registration portal. Registration is free on the official portal.", "url": "https://udyamregistration.gov.in/"},
        {"title": "DigiLocker", "category": "Digital India", "description": "Access and manage documents issued through participating government departments.", "url": "https://www.digilocker.gov.in/"},
        {"title": "Income Tax e-Filing", "category": "Income Tax Department", "description": "Official income-tax e-filing portal, forms and online services.", "url": "https://www.incometax.gov.in/iec/foportal/"},
    ]
    if search_query:
        term = search_query.casefold()
        official_forms = [item for item in official_forms if term in " ".join(item.values()).casefold()]
    return render(request, 'download_forms.html', {
        'business': get_business(),
        'forms': forms_page,
        'official_forms': official_forms,
        'search_query': search_query,
    })


def charges(request):
    search_query = (request.GET.get("q") or "").strip()
    services_qs = Service.objects.filter(active=True).order_by("name")
    if search_query:
        services_qs = services_qs.filter(Q(name__icontains=search_query) | Q(category__icontains=search_query))
    charge_map = {}
    for item in ServiceCharge.objects.select_related("service").order_by("id"):
        charge_map.setdefault(item.service_id, item)
    service_rows = [{"service": service, "charge": charge_map.get(service.pk), "has_charge": service.pk in charge_map} for service in services_qs]
    return render(request, 'service_charges.html', {
        'business': get_business(),
        'service_rows': service_rows,
        'search_query': search_query,
    })



def reviews(request):
    all_reviews = Review.objects.filter(approved=True).order_by('-created_at').only(
        'id', 'customer_name', 'review', 'rating', 'created_at'
    )
    paginator = Paginator(all_reviews, 10)
    page = request.GET.get('page')
    try:
        reviews_page = paginator.page(page)
    except PageNotAnInteger:
        reviews_page = paginator.page(1)
    except EmptyPage:
        reviews_page = paginator.page(paginator.num_pages)

    total_reviews = all_reviews.count()
    if total_reviews > 0:
        rating_avg = all_reviews.aggregate(avg=models.Avg('rating'))['avg']
        rating_counts = {}
        for i in range(1, 6):
            rating_counts[i] = all_reviews.filter(rating=i).count()
    else:
        rating_avg = 0
        rating_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}

    return render(request, 'customer_reviews.html', {
        'business': get_business(),
        'reviews_page': reviews_page,
        'form': ReviewForm(),
        'rating_avg': rating_avg,
        'total_reviews': total_reviews,
        'rating_counts': rating_counts,
    })



def submit_review(request):
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.approved = False
            review.save()
            messages.success(request, "Thank you! Your review will appear after admin approval.")
        else:
            messages.error(request, "Please correct the errors in the review form.")
    return redirect('reviews')



def announcements(request):
    announcements_qs = Announcement.objects.all().order_by('-created_at').only(
        'id', 'title', 'category', 'description', 'created_at'
    )
    paginator = Paginator(announcements_qs, 10)
    page = request.GET.get('page')
    try:
        announcements_page = paginator.page(page)
    except PageNotAnInteger:
        announcements_page = paginator.page(1)
    except EmptyPage:
        announcements_page = paginator.page(paginator.num_pages)
    return render(request, 'announcements.html', {
        'business': get_business(),
        'announcements': announcements_page,
    })



def get_apply_link(scheme_dict):
    """Return a valid http(s) link, or a Google search fallback."""
    for key in ('apply_link', 'official_link'):
        link = (scheme_dict.get(key) or '').strip()
        if link.lower().startswith(('http://', 'https://')):
            return link
    title = (scheme_dict.get('title') or '').strip()
    query = f"{title} Maharashtra government scheme"
    return f"https://www.google.com/search?q={quote(query)}"



def _scheme_image_url(image):
    """Safe image URL or '' (a missing/removed file must not break the card)."""
    try:
        if image and image.name:
            return image.url
    except Exception:
        pass
    return ''



def government_schemes(request):
    # ----- 1. Fetch external schemes (cached, never raises) -----
    try:
        external_schemes = fetch_all_external_schemes()
    except Exception:
        logger.exception("External scheme fetch failed")
        external_schemes = []

    # ----- 2. Manual schemes from database (shown first) -----
    manual_schemes = GovernmentScheme.objects.filter(verified=True).order_by('-created_at')

    combined, seen = [], set()

    def add(d):
        key = re.sub(r'[^a-z0-9\u0900-\u097f]+', '', (d.get('title') or '').lower())
        if not key or key in seen:
            return
        seen.add(key)
        d['apply_link_display'] = get_apply_link(d)
        d['has_direct_link'] = d['apply_link_display'].startswith(('http://', 'https://')) and 'google.com/search' not in d['apply_link_display']
        d['eligibility'] = (d.get('eligibility') or '').strip() or 'Check the official website for eligibility'
        d['description'] = (d.get('description') or '').strip() or 'Open the official page for full details, required documents and how to apply.'
        combined.append(d)

    for scheme in manual_schemes:
        add({
            'title': scheme.title, 'description': scheme.description, 'eligibility': scheme.eligibility,
            'last_date': scheme.last_date, 'status': scheme.status, 'provider': scheme.provider,
            'department': scheme.department, 'image_url': _scheme_image_url(scheme.image),
            'apply_link': scheme.apply_link, 'official_link': scheme.official_link, 'source': 'manual',
        })
    for scheme in external_schemes:
        add({
            'title': scheme.get('title', ''), 'description': scheme.get('description', ''),
            'eligibility': scheme.get('eligibility', ''), 'last_date': scheme.get('last_date'),
            'status': scheme.get('status', 'active'), 'provider': scheme.get('provider', 'Government'),
            'department': scheme.get('department', ''), 'image_url': '',
            'apply_link': scheme.get('apply_link', ''), 'official_link': scheme.get('official_link', ''),
            'source': scheme.get('source', 'external'),
        })

    # ----- 3. Paginate (9 items per page = 3x3 grid) -----
    paginator = Paginator(combined, 9)
    page = request.GET.get('page')
    try:
        schemes_page = paginator.page(page)
    except PageNotAnInteger:
        schemes_page = paginator.page(1)
    except EmptyPage:
        schemes_page = paginator.page(paginator.num_pages)

    return render(request, 'government_schemes.html', {
        'business': get_business(),
        'schemes': schemes_page,
    })



def jobs(request):
    # ----- 1. Read the shared scheduled feed snapshot; scrape only as a fallback -----
    from ..services.job_feed import get_job_feed
    external_jobs = get_job_feed()

    # ----- 2. Fetch manual jobs from database -----
    manual_jobs = JobNotification.objects.filter(verified=True).order_by('-last_date')

    # ----- 3. Combine into a single list of dicts -----
    combined = []
    for job in manual_jobs:
        combined.append({
            'title': job.title,
            'organization': job.organization,
            'description': job.description,
            'apply_link': job.apply_link,
            'last_date': job.last_date,
            'source': 'manual',
        })

    for job in external_jobs:
        combined.append({
            'title': job.get('title', ''),
            'organization': job.get('organization', 'Various'),
            'description': job.get('description', ''),
            'apply_link': job.get('apply_link', '#'),
            'last_date': job.get('last_date'),
            'source': 'external',
        })

    # ----- 4. Normalize all dates to datetime.date (convert datetime -> date) -----
    for job in combined:
        if job.get('last_date') is not None:
            if isinstance(job['last_date'], datetime):
                job['last_date'] = job['last_date'].date()
            elif isinstance(job['last_date'], str):
                try:
                    job['last_date'] = datetime.fromisoformat(job['last_date']).date()
                except ValueError:
                    job['last_date'] = None

    # ----- 5. Sort by last_date descending (newest first) -----
    combined.sort(
        key=lambda x: x.get('last_date') or datetime.min.date(),
        reverse=True
    )

    # ----- 6. Paginate (10 items per page) -----
    paginator = Paginator(combined, 9)
    page = request.GET.get('page')
    try:
        jobs_page = paginator.page(page)
    except PageNotAnInteger:
        jobs_page = paginator.page(1)
    except EmptyPage:
        jobs_page = paginator.page(paginator.num_pages)

    return render(request, 'jobs.html', {
        'business': get_business(),
        'jobs': jobs_page,
    })

