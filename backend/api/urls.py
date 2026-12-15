from django.urls import path

from .views import AnalyzeView, ForecastView, GeocodeView, HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("geocode/autocomplete/", GeocodeView.as_view(), name="geocode"),
    path("routes/analyze/", AnalyzeView.as_view(), name="analyze"),
    path("weather/forecast/", ForecastView.as_view(), name="forecast"),
]
