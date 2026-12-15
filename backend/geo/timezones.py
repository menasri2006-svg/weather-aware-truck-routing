"""Offline coordinate -> IANA time zone lookup (timezonefinder)."""
from __future__ import annotations

import logging
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _finder():
    from timezonefinder import TimezoneFinder

    return TimezoneFinder()


@lru_cache(maxsize=4096)
def _tz_name(lat_r: float, lon_r: float) -> str:
    try:
        name = _finder().timezone_at(lng=lon_r, lat=lat_r)
    except Exception:  # pragma: no cover - defensive
        logger.exception("timezone lookup failed")
        name = None
    return name or "UTC"


def tz_at(lat: float, lon: float) -> ZoneInfo:
    return ZoneInfo(_tz_name(round(lat, 2), round(lon, 2)))


def localize(naive: datetime, tz: ZoneInfo) -> datetime:
    """Attach a zone to a wall-clock time. DST gaps resolve forward (fold=0)."""
    return naive.replace(tzinfo=tz, fold=0)
