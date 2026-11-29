from django.http import JsonResponse


def healthz(request):
    """Health-check для оркестрации и мониторинга."""
    return JsonResponse({"status": "ok"})
