from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .services.planner import CHECKPOINT_INTERVALS, TripRequest

MAX_DAYS_AHEAD = 7  # forecasts get unreliable (and Open-Meteo stops) beyond this


class TripSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, trim_whitespace=True)
    destination = serializers.CharField(max_length=200, trim_whitespace=True)
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=200_000)
    interval_miles = serializers.ChoiceField(choices=CHECKPOINT_INTERVALS, default=25)

    def validate_departure(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure can't be in the past.")
        if value > now + timedelta(days=MAX_DAYS_AHEAD):
            raise serializers.ValidationError(f"Departure must be within {MAX_DAYS_AHEAD} days (forecast range).")
        return value

    def validate(self, attrs):
        if attrs["origin"].lower() == attrs["destination"].lower():
            raise serializers.ValidationError("Origin and destination must be different.")
        return attrs

    def to_trip(self) -> TripRequest:
        d = self.validated_data
        return TripRequest(d["origin"], d["destination"], d["departure"], d["load_lb"], int(d["interval_miles"]))
