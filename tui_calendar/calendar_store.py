"""Calendar store - manages reading/writing events across multiple calendars."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional
import uuid

from .config import get_calendar_paths
from .models import CalendarEvent


class CalendarStore:
    """Read/write events from vdirsyncer-managed calendar directories."""

    def __init__(self, calendar_paths: list[tuple[str, Path]] | None = None):
        self._calendar_paths = calendar_paths or get_calendar_paths()
        self._cache: list[CalendarEvent] = []
        self._loaded = False

    @property
    def calendar_names(self) -> list[str]:
        return [name for name, _ in self._calendar_paths]

    def default_calendar_dir(self) -> Path | None:
        if self._calendar_paths:
            return self._calendar_paths[0][1]
        return None

    def calendar_dir(self, name: str) -> Path | None:
        for n, p in self._calendar_paths:
            if n == name:
                return p
        return None

    def load_all(self) -> list[CalendarEvent]:
        """Load all events from all calendars."""
        self._cache = []
        for name, path in self._calendar_paths:
            for ics_file in path.glob("*.ics"):
                events = CalendarEvent.from_ics_file(ics_file, calendar_name=name)
                self._cache.extend(events)
        self._loaded = True
        return self._cache

    def events_for_date(self, d: date) -> list[CalendarEvent]:
        """Get all events that occur on a given date."""
        if not self._loaded:
            self.load_all()
        return sorted(
            [e for e in self._cache if e.overlaps_date(d)],
            key=lambda e: (e.all_day, e.start_dt),
        )

    def events_for_week(self, week_start: date) -> dict[date, list[CalendarEvent]]:
        """Get events grouped by day for a 7-day period."""
        if not self._loaded:
            self.load_all()
        result = {}
        for offset in range(7):
            d = week_start + timedelta(days=offset)
            result[d] = self.events_for_date(d)
        return result

    def add_event(
        self,
        summary: str,
        dtstart: datetime | date,
        dtend: datetime | date,
        calendar_name: str | None = None,
        description: str = "",
        location: str = "",
        all_day: bool = False,
    ) -> CalendarEvent:
        """Create and save a new event."""
        cal_dir = None
        if calendar_name:
            cal_dir = self.calendar_dir(calendar_name)
        if not cal_dir:
            cal_dir = self.default_calendar_dir()
        if not cal_dir:
            raise RuntimeError("No calendar directory available")

        event = CalendarEvent(
            uid=str(uuid.uuid4()),
            summary=summary,
            dtstart=dtstart,
            dtend=dtend,
            description=description,
            location=location,
            all_day=all_day,
            calendar_name=calendar_name or self.calendar_names[0],
        )
        event.save(cal_dir)
        self._cache.append(event)
        return event

    def update_event(self, event: CalendarEvent) -> None:
        """Update an existing event on disk, preserving the original file path."""
        event.sequence += 1
        if event.filepath and event.filepath.parent.exists():
            # Write directly to the original file to avoid creating duplicates
            import os
            import tempfile

            cal_dir = event.filepath.parent
            fd, tmp_path = tempfile.mkstemp(dir=str(cal_dir), suffix=".ics")
            try:
                os.write(fd, event.to_ics())
                os.close(fd)
                os.rename(tmp_path, str(event.filepath))
            except Exception:
                os.close(fd)
                os.unlink(tmp_path)
                raise

    def delete_event(self, event: CalendarEvent) -> None:
        """Delete an event."""
        event.delete()
        if event in self._cache:
            self._cache.remove(event)

    def reload(self) -> list[CalendarEvent]:
        """Force reload from disk."""
        self._loaded = False
        return self.load_all()
