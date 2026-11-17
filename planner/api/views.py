from rest_framework.decorators import api_view
from rest_framework.response import Response


# HEAD too: uptime monitors (UptimeRobot's free plan) probe with HEAD requests.
@api_view(["GET", "HEAD"])
def health(request):
    return Response({"status": "ok"})
