from ._imports import *
from .helpers import *
from ..services.notifications import notify_application_status, send_customer_message

@login_required
@user_passes_test(is_admin)
def reports_dashboard(request):
    cache_key = 'reports_data'
    data = cache.get(cache_key)

    if not data:
        app_status_counts = list(Application.objects.values('status').annotate(count=Count('id')))
        if not app_status_counts:
            app_status_counts = [{'status': 'No Data', 'count': 0}]

        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=30)
        daily_apps = list(
            Application.objects.filter(created_at__date__gte=start_date)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(count=Count('id'))
            .order_by('day')
        )
        if not daily_apps:
            daily_apps = [{'day': start_date, 'count': 0}]

        appt_status_counts = list(Appointment.objects.values('status').annotate(count=Count('id')))
        if not appt_status_counts:
            appt_status_counts = [{'status': 'No Data', 'count': 0}]

        weekly_users = list(
            User.objects.filter(date_joined__gte=timezone.now() - timedelta(days=90))
            .annotate(week=TruncWeek('date_joined'))
            .values('week')
            .annotate(count=Count('id'))
            .order_by('week')
        )
        if not weekly_users:
            weekly_users = [{'week': timezone.now().date() - timedelta(days=7), 'count': 0}]

        payment_status_counts = list(Application.objects.values('payment_status').annotate(count=Count('id')))
        if not payment_status_counts:
            payment_status_counts = [{'payment_status': 'No Data', 'count': 0}]

        data = {
            'app_status': app_status_counts,
            'daily_apps': daily_apps,
            'appt_status': appt_status_counts,
            'weekly_users': weekly_users,
            'payment_status': payment_status_counts,
        }
        cache.set(cache_key, data, 300)

    data_json = json.dumps(data, default=str)

    context = {
        'data_json': data_json,
        'business': get_business(),
    }
    return render(request, 'reports_dashboard.html', context)



@login_required
@user_passes_test(is_admin)
def export_applications_csv(request):
    import csv
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="applications.csv"'
    writer = csv.writer(response)
    writer.writerow(['Application Number', 'Customer', 'Phone', 'Email', 'Service', 'Status', 'Payment Status', 'Created At'])
    for app in Application.objects.select_related('service').order_by('-created_at'):
        writer.writerow([app.application_number, app.full_name, app.phone, app.email, app.service.name, app.get_status_display(), app.get_payment_status_display(), app.created_at.strftime('%Y-%m-%d %H:%M')])
    audit(request, 'applications_csv_exported')
    return response



def terms(request):
    return render(request, 'terms.html', {
        'business': get_business(),
    })



def privacy(request):
    return render(request, 'privacy.html', {
        'business': get_business(),
    })

