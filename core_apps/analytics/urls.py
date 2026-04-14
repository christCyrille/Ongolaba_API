# core_apps/analytics/urls.py
from django.urls import path
from core_apps.analytics.views import (
    TrackPageViewAPI, TrackEventAPI, TrackMapSessionAPI, TrackRoomActivityAPI,
    AnalyticsOverviewAPI, TrafficChartAPI, EventsBreakdownAPI,
    RoomsActivityAPI, MapStatsAPI, DevicesAPI,
)

urlpatterns = [
    # ── Tracking (public, anonyme) ──────────────────────
    path('pageview/',      TrackPageViewAPI.as_view()),
    path('event/',         TrackEventAPI.as_view()),
    path('map-session/',   TrackMapSessionAPI.as_view()),
    path('room-activity/', TrackRoomActivityAPI.as_view()),

    # ── Dashboard (staff only) ──────────────────────────
    path('overview/',       AnalyticsOverviewAPI.as_view()),
    path('traffic-chart/',  TrafficChartAPI.as_view()),
    path('events/',         EventsBreakdownAPI.as_view()),
    path('rooms/',          RoomsActivityAPI.as_view()),
    path('map-stats/',      MapStatsAPI.as_view()),
    path('devices/',        DevicesAPI.as_view()),
]