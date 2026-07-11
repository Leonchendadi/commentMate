"""Business-day lifecycle calculations for guest QR codes."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")


def expires_at_for(created_at: datetime) -> datetime:
    if created_at.tzinfo is None:
        raise ValueError("created_at must be timezone-aware")
    local = created_at.astimezone(SHANGHAI)
    business_date = local.date() if local.time() >= time(4) else local.date() - timedelta(days=1)
    expiry_local = datetime.combine(business_date + timedelta(days=1), time(10), tzinfo=SHANGHAI)
    return expiry_local.astimezone(UTC)
