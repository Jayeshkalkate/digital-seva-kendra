from ._imports import *
from .helpers import *
from ..services.notifications import notify_application_status, send_customer_message

def custom_404(request, exception):
    """Custom 404 error page."""
    return render(request, '404.html', {
        'business': get_business(),
    }, status=404)



def custom_403(request, exception=None):
    return render(request, '403.html', {'business': get_business()}, status=403)



def custom_500(request):
    """Custom 500 error page."""
    return render(request, '500.html', {
        'business': get_business(),
    }, status=500)



@require_safe  # GET and HEAD: uptime monitors often probe with HEAD
def healthz(request):
    """Lightweight health endpoint used by Render and the wake-up loader page.

    Plain GET /healthz/ is DB-free (what Render's healthCheckPath uses).
    GET /healthz/?deep=1 additionally pings the database so a sleeping/auto-suspended
    database is already awake by the time the loader redirects the visitor. A failed
    ping never turns the response into an error: the website itself reports DB problems.

    The CORS header lets the static loader page (a different origin) read the response;
    while the service is asleep Render answers without it, so the loader keeps waiting.
    """
    if request.GET.get("deep") == "1":
        try:
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception as exc:  # noqa: BLE001 - warm-up only, never fail the probe
            logger.warning("healthz deep DB ping failed: %s", exc)
    response = JsonResponse({"status": "ok"})
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "no-store"
    return response



def robots_txt(request):
    """Allow public pages, keep private/transactional/admin areas out of search."""
    private = [
        "/admin/", "/admin-dashboard/", "/superadmin-dashboard/", "/dashboard-section/",
        "/reports/", "/profile/", "/my-applications/", "/application/", "/application-admin/",
        "/application-ajax/", "/notifications/", "/payment-checkout/", "/payment-success/",
        "/payment-failure/", "/create-razorpay-order/", "/razorpay-webhook/", "/download-receipt/",
        "/document/", "/split-pdf/", "/mark-payment-done/", "/login/", "/register/", "/logout/",
        "/auth/", "/password-", "/track-application/", "/apply/", "/healthz/",
    ]
    lines = ["User-agent: *"] + [f"Disallow: {p}" for p in private] + [
        "Allow: /",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")

