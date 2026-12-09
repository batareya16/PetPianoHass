"""Feeding counter — turns the device's 8-bit portion counter into reliable totals.

The device reports a small counter that resets by itself (daily and on wrap
around at 255).  We keep our own monotonic total and a per-local-day count by
summing positive deltas between readings; a drop means "counter was reset", so
the new reading itself is what was dispensed since the reset.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any


class FeedingTracker:
    def __init__(self, stored: dict[str, Any] | None = None) -> None:
        stored = stored or {}
        self.last_raw: int | None = stored.get("last_raw")
        self.total: int = int(stored.get("total", 0))
        self.today: int = int(stored.get("today", 0))
        self.day: date | None = (
            date.fromisoformat(stored["day"]) if stored.get("day") else None
        )
        self.last_fed: datetime | None = (
            datetime.fromisoformat(stored["last_fed"]) if stored.get("last_fed") else None
        )

    def update(self, raw: int, now: datetime) -> int:
        """Feed a new device counter reading; returns portions dispensed since the last one."""
        today = now.date()
        if self.day != today:
            self.day = today
            self.today = 0
        if self.last_raw is None:
            # first ever reading: adopt the device counter as today's baseline
            self.last_raw = raw
            self.today = raw
            self.total = raw
            return 0
        delta = raw - self.last_raw if raw >= self.last_raw else raw
        self.last_raw = raw
        if delta > 0:
            self.today += delta
            self.total += delta
            self.last_fed = now
        return delta

    def as_dict(self) -> dict[str, Any]:
        return {
            "last_raw": self.last_raw,
            "total": self.total,
            "today": self.today,
            "day": self.day.isoformat() if self.day else None,
            "last_fed": self.last_fed.isoformat() if self.last_fed else None,
        }
