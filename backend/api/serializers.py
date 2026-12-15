from __future__ import annotations

from rest_framework import serializers

from geo.geometry import METERS_PER_MILE, haversine_m

MAX_LOAD_LB = 80_000  # US federal gross vehicle weight limit; no cargo load can exceed it
SAMPLING_INTERVALS = (10, 25, 50)


class LocationSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300, trim_whitespace=True)
    lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    lon = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)

    def validate(self, attrs):
        has_lat = attrs.get("lat") is not None
        has_lon = attrs.get("lon") is not None
        if has_lat != has_lon:
            raise serializers.ValidationError("Provide both lat and lon, or neither (the label will be geocoded).")
        return attrs


class AnalyzeRequestSerializer(serializers.Serializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_date = serializers.DateField(input_formats=["%Y-%m-%d"])
    departure_time = serializers.TimeField(input_formats=["%H:%M", "%H:%M:%S"])
    load_lb = serializers.FloatField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "min_value": "Load weight cannot be negative.",
            "max_value": f"Load weight cannot exceed {MAX_LOAD_LB:,} lb.",
            "invalid": "Load weight must be a number of pounds.",
        },
    )
    interval_mi = serializers.ChoiceField(choices=SAMPLING_INTERVALS, default=25)

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if o.get("lat") is not None and d.get("lat") is not None:
            miles = haversine_m([o["lon"], o["lat"]], [d["lon"], d["lat"]]) / METERS_PER_MILE
            if miles < 1:
                raise serializers.ValidationError({"destination": "Destination must be at least 1 mile from the origin."})
        elif o["label"].strip().lower() == d["label"].strip().lower():
            raise serializers.ValidationError({"destination": "Origin and destination must be different."})
        return attrs


class GeocodeQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=3, max_length=200, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=10, default=6)


class ForecastQuerySerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    start = serializers.DateTimeField(required=False)
    hours = serializers.IntegerField(min_value=1, max_value=48, default=48)
