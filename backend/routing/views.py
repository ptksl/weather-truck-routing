import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import TripSerializer
from .services import planner
from .services.geocoding import GeocodeError
from .services.http import UpstreamError
from .services.routes import NoRouteError

log = logging.getLogger(__name__)


def _run(request, fn):
    serializer = TripSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        return Response(fn(serializer.to_trip()))
    except (GeocodeError, NoRouteError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except UpstreamError as exc:
        log.warning("upstream failure: %s", exc)
        return Response({"detail": f"A data provider is unavailable: {exc}. Please retry."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
def plan(request):
    """Three route options with weather checkpoints, risk levels and a recommendation."""
    return _run(request, planner.plan_trip)


@api_view(["POST"])
def heatmap(request):
    """Hourly (0-48 h) risk scores on a grid around the trip corridor."""
    return _run(request, planner.heatmap)


@api_view(["GET"])
def health(request):
    return Response({"ok": True})
