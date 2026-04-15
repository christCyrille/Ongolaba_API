"""
Analytics Views — meettos.com
Dashboard adapté à la plateforme de mobilité anonyme.
"""

from django.db.models import Count, Sum, Avg, Q
from django.db.models.functions import TruncDate, TruncHour, TruncMonth
from django.utils import timezone
from datetime import timedelta
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAdminUser

from core_apps.analytics.models import PageView, Event, RoomActivity, MapSession


def _days(request, default=30):
    try:
        return max(1, min(365, int(request.query_params.get('days', default))))
    except (ValueError, TypeError):
        return default


def _since(days):
    return timezone.now() - timedelta(days=days)


def _delta(cur, prv):
    if not prv: return None
    return round((cur - prv) / prv * 100, 1)


# ─────────────────────────────────────────────────────
# TRACK — endpoints publics
# ─────────────────────────────────────────────────────

class TrackPageViewAPI(APIView):
    # permission_classes = [AllowAny]

    def post(self, request):
        d  = request.data
        ua = request.META.get('HTTP_USER_AGENT', '').lower()
        device  = 'mobile' if 'mobile' in ua else ('tablet' if 'tablet' in ua else 'desktop')
        browser = (
            'Safari'  if 'safari' in ua and 'chrome' not in ua else
            'Firefox' if 'firefox' in ua else
            'Chrome'  if 'chrome' in ua else
            'Edge'    if 'edg' in ua else 'Other'
        )
        PageView.objects.create(
            session_id = d.get('session_id', ''),
            path       = d.get('path', '/')[:300],
            referrer   = d.get('referrer', '')[:500],
            role       = d.get('role', 'unknown'),
            device     = device,
            browser    = browser,
            duration_s = d.get('duration_s'),
        )
        return Response({'ok': True}, status=201)


class TrackEventAPI(APIView):
    # permission_classes = [AllowAny]

    def post(self, request):
        d = request.data
        Event.objects.create(
            session_id = d.get('session_id', ''),
            role       = d.get('role', ''),
            event_type = d.get('event_type', ''),
            label      = str(d.get('label', ''))[:200],
            value      = d.get('value'),
            metadata   = d.get('metadata', {}),
        )
        return Response({'ok': True}, status=201)


class TrackMapSessionAPI(APIView):
    # permission_classes = [AllowAny]

    def post(self, request):
        d = request.data
        MapSession.objects.create(
            session_id      = d.get('session_id', ''),
            role            = d.get('role', ''),
            had_gps         = bool(d.get('had_gps', False)),
            nearby_count    = int(d.get('nearby_count', 0)),
            contacts_viewed = int(d.get('contacts_viewed', 0)),
            actions_taken   = int(d.get('actions_taken', 0)),
        )
        return Response({'ok': True}, status=201)


class TrackRoomActivityAPI(APIView):
    # permission_classes = [AllowAny]

    def post(self, request):
        d = request.data
        RoomActivity.objects.create(
            room_slug  = d.get('room_slug', ''),
            session_id = d.get('session_id', ''),
            role       = d.get('role', ''),
            messages   = int(d.get('messages', 0)),
            duration_s = d.get('duration_s'),
        )
        return Response({'ok': True}, status=201)


# ─────────────────────────────────────────────────────
# OVERVIEW — tableau de bord principal
# ─────────────────────────────────────────────────────

class AnalyticsOverviewAPI(APIView):
   # # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)
        prev  = _since(days * 2)

        ev_cur  = Event.objects.filter(created_at__gte=since)
        ev_prev = Event.objects.filter(created_at__gte=prev, created_at__lt=since)
        pv_cur  = PageView.objects.filter(created_at__gte=since)
        pv_prev = PageView.objects.filter(created_at__gte=prev, created_at__lt=since)

        sessions_cur  = pv_cur.values('session_id').distinct().count()
        sessions_prev = pv_prev.values('session_id').distinct().count()

        drivers_cur  = ev_cur.filter(event_type='role_driver').count()
        drivers_prev = ev_prev.filter(event_type='role_driver').count()

        pass_cur  = ev_cur.filter(event_type='role_passenger').count()
        pass_prev = ev_prev.filter(event_type='role_passenger').count()

        msgs_cur  = ev_cur.filter(event_type='message_sent').count()
        msgs_prev = ev_prev.filter(event_type='message_sent').count()

        map_cur  = ev_cur.filter(event_type='map_opened').count()
        map_prev = ev_prev.filter(event_type='map_opened').count()

        calls_cur = ev_cur.filter(event_type__in=['call_initiated','whatsapp_initiated','sms_initiated']).count()

        geo_ok  = ev_cur.filter(event_type='geo_granted').count()
        geo_no  = ev_cur.filter(event_type='geo_denied').count()
        geo_tot = geo_ok + geo_no
        geo_rate = round(geo_ok / geo_tot * 100, 1) if geo_tot else 0

        map_sessions = MapSession.objects.filter(created_at__gte=since)
        avg_nearby = map_sessions.aggregate(a=Avg('nearby_count'))['a'] or 0

        return Response({
            'period_days': days,
            'sessions':    {'value': sessions_cur,  'delta': _delta(sessions_cur, sessions_prev)},
            'drivers':     {'value': drivers_cur,   'delta': _delta(drivers_cur, drivers_prev)},
            'passengers':  {'value': pass_cur,      'delta': _delta(pass_cur, pass_prev)},
            'messages':    {'value': msgs_cur,       'delta': _delta(msgs_cur, msgs_prev)},
            'map_opens':   {'value': map_cur,        'delta': _delta(map_cur, map_prev)},
            'contacts_initiated': {'value': calls_cur, 'delta': None},
            'geo_rate':    {'value': geo_rate,        'delta': None},
            'avg_nearby':  {'value': round(avg_nearby, 1), 'delta': None},
        })


# ─────────────────────────────────────────────────────
# TRAFIC CHART — sessions jour par jour
# ─────────────────────────────────────────────────────

class TrafficChartAPI(APIView):
  #  # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)

        data = (
            PageView.objects.filter(created_at__gte=since)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(
                sessions = Count('session_id', distinct=True),
                drivers  = Count('session_id', filter=Q(role='driver'), distinct=True),
                passengers = Count('session_id', filter=Q(role='passenger'), distinct=True),
            )
            .order_by('day')
        )

        return Response({'results': [
            {
                'date':       str(r['day']),
                'sessions':   r['sessions'],
                'drivers':    r['drivers'],
                'passengers': r['passengers'],
            }
            for r in data
        ]})


# ─────────────────────────────────────────────────────
# EVENTS BREAKDOWN — tous les événements
# ─────────────────────────────────────────────────────

class EventsBreakdownAPI(APIView):
    # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)

        by_type = list(
            Event.objects.filter(created_at__gte=since)
            .values('event_type')
            .annotate(count=Count('id'))
            .order_by('-count')
        )

        # Courbe chat + map par jour
        daily = list(
            Event.objects.filter(
                created_at__gte=since,
                event_type__in=['message_sent', 'map_opened', 'contact_viewed', 'call_initiated']
            )
            .annotate(day=TruncDate('created_at'))
            .values('day', 'event_type')
            .annotate(count=Count('id'))
            .order_by('day')
        )

        return Response({
            'by_type': [{'type': r['event_type'], 'count': r['count']} for r in by_type],
            'daily':   [{'date': str(r['day']), 'type': r['event_type'], 'count': r['count']} for r in daily],
        })


# ─────────────────────────────────────────────────────
# ROOMS — activité par salon
# ─────────────────────────────────────────────────────

class RoomsActivityAPI(APIView):
    # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)

        rooms = list(
            RoomActivity.objects.filter(created_at__gte=since)
            .values('room_slug')
            .annotate(
                sessions    = Count('session_id', distinct=True),
                total_msgs  = Sum('messages'),
                avg_dur     = Avg('duration_s'),
                drivers     = Count('session_id', filter=Q(role='driver'), distinct=True),
                passengers  = Count('session_id', filter=Q(role='passenger'), distinct=True),
            )
            .order_by('-total_msgs')
        )

        return Response({'rooms': [
            {
                'slug':       r['room_slug'],
                'sessions':   r['sessions'],
                'messages':   r['total_msgs'] or 0,
                'avg_duration': round(r['avg_dur'] or 0),
                'drivers':    r['drivers'],
                'passengers': r['passengers'],
            }
            for r in rooms
        ]})


# ─────────────────────────────────────────────────────
# MAP STATS — usage de la carte
# ─────────────────────────────────────────────────────

class MapStatsAPI(APIView):
    # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)
        qs    = MapSession.objects.filter(created_at__gte=since)

        geo_ok    = Event.objects.filter(created_at__gte=since, event_type='geo_granted').count()
        geo_no    = Event.objects.filter(created_at__gte=since, event_type='geo_denied').count()
        geo_skip  = Event.objects.filter(created_at__gte=since, event_type='geo_skipped').count()

        contact_breakdown = list(
            Event.objects.filter(
                created_at__gte=since,
                event_type__in=['call_initiated', 'whatsapp_initiated', 'sms_initiated', 'route_opened']
            )
            .values('event_type')
            .annotate(count=Count('id'))
        )

        daily = list(
            Event.objects.filter(created_at__gte=since, event_type='map_opened')
            .annotate(day=TruncDate('created_at'))
            .values('day').annotate(count=Count('id'))
            .order_by('day')
        )

        return Response({
            'total_map_sessions':  qs.count(),
            'gps_granted':   geo_ok,
            'gps_denied':    geo_no,
            'gps_skipped':   geo_skip,
            'avg_nearby':    round(qs.aggregate(a=Avg('nearby_count'))['a'] or 0, 1),
            'avg_contacts':  round(qs.aggregate(a=Avg('contacts_viewed'))['a'] or 0, 1),
            'avg_actions':   round(qs.aggregate(a=Avg('actions_taken'))['a'] or 0, 1),
            'contact_breakdown': {r['event_type']: r['count'] for r in contact_breakdown},
            'daily_map_opens': [{'date': str(r['day']), 'count': r['count']} for r in daily],
        })


# ─────────────────────────────────────────────────────
# DEVICES & BROWSERS
# ─────────────────────────────────────────────────────

class DevicesAPI(APIView):
    # permission_classes = [IsAdminUser]

    def get(self, request):
        days  = _days(request)
        since = _since(days)
        qs    = PageView.objects.filter(created_at__gte=since)
        total = max(qs.count(), 1)

        return Response({
            'devices':  [
                {'name': r['device'] or 'unknown', 'count': r['n'], 'pct': round(r['n']/total*100, 1)}
                for r in qs.values('device').annotate(n=Count('id')).order_by('-n')
            ],
            'browsers': [
                {'name': r['browser'] or 'unknown', 'count': r['n'], 'pct': round(r['n']/total*100, 1)}
                for r in qs.values('browser').annotate(n=Count('id')).order_by('-n')
            ],
        })