"""Event model and ICS file read/write."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional

import pytz
from dateutil.rrule import rrulestr
from icalendar import Calendar, Event as IcsEvent


@dataclass
class CalendarEvent:
    """A single calendar event."""

    uid: str
    summary: str
    dtstart: datetime | date
    dtend: datetime | date
    description: str = ""
    location: str = ""
    all_day: bool = False
    rrule: Optional[dict] = None
    status: str = "CONFIRMED"
    sequence: int = 0
    calendar_name: str = ""
    filepath: Optional[Path] = None

    @property
    def start_dt(self) -> datetime:
        """Always return a naive local datetime, even for all-day events."""
        if isinstance(self.dtstart, datetime):
            if self.dtstart.tzinfo is not None:
                return self.dtstart.astimezone().replace(tzinfo=None)
            return self.dtstart
        return datetime.combine(self.dtstart, time.min)

    @property
    def end_dt(self) -> datetime:
        if isinstance(self.dtend, datetime):
            if self.dtend.tzinfo is not None:
                return self.dtend.astimezone().replace(tzinfo=None)
            return self.dtend
        return datetime.combine(self.dtend, time.min)

    @property
    def duration_minutes(self) -> int:
        return int((self.end_dt - self.start_dt).total_seconds() / 60)

    def overlaps_date(self, d: date) -> bool:
        """Check if this event occurs on a given date."""
        start_date = (
            self.dtstart
            if isinstance(self.dtstart, date) and not isinstance(self.dtstart, datetime)
            else self.start_dt.date()
        )
        # For all-day events, dtend is exclusive
        if self.all_day:
            end_date = (
                self.dtend
                if isinstance(self.dtend, date) and not isinstance(self.dtend, datetime)
                else self.end_dt.date()
            )
            return start_date <= d < end_date
        end_date = self.end_dt.date()
        return start_date <= d <= end_date

    def overlaps_timerange(self, d: date, hour_start: int, hour_end: int) -> bool:
        """Check if event overlaps with a time range on a given date."""
        if self.all_day:
            return self.overlaps_date(d)
        if not self.overlaps_date(d):
            return False
        range_start = datetime.combine(d, time(hour_start, 0))
        range_end = datetime.combine(d, time(hour_end, 0))
        # Make timezone-naive for comparison
        evt_start = (
            self.start_dt.replace(tzinfo=None)
            if self.start_dt.tzinfo
            else self.start_dt
        )
        evt_end = (
            self.end_dt.replace(tzinfo=None) if self.end_dt.tzinfo else self.end_dt
        )
        return evt_start < range_end and evt_end > range_start

    @classmethod
    def from_ics_file(
        cls, path: Path, calendar_name: str = ""
    ) -> list["CalendarEvent"]:
        """Parse events from an .ics file."""
        events = []
        try:
            with open(path, "rb") as f:
                cal = Calendar.from_ical(f.read())
        except Exception:
            return []

        for component in cal.walk():
            if component.name != "VEVENT":
                continue

            uid = str(component.get("UID", uuid.uuid4()))
            summary = str(component.get("SUMMARY", "(No title)"))
            description = str(component.get("DESCRIPTION", ""))
            location = str(component.get("LOCATION", ""))
            status = str(component.get("STATUS", "CONFIRMED"))
            sequence = int(component.get("SEQUENCE", 0))

            dtstart_prop = component.get("DTSTART")
            dtend_prop = component.get("DTEND")

            if not dtstart_prop:
                continue

            dtstart = dtstart_prop.dt
            all_day = not isinstance(dtstart, datetime)

            if dtend_prop:
                dtend = dtend_prop.dt
            elif all_day:
                dtend = dtstart + timedelta(days=1)
            else:
                dtend = dtstart + timedelta(hours=1)

            rrule = None
            rrule_prop = component.get("RRULE")
            if rrule_prop:
                rrule = dict(rrule_prop)

            events.append(
                cls(
                    uid=uid,
                    summary=summary,
                    dtstart=dtstart,
                    dtend=dtend,
                    description=description,
                    location=location,
                    all_day=all_day,
                    rrule=rrule,
                    status=status,
                    sequence=sequence,
                    calendar_name=calendar_name,
                    filepath=path,
                )
            )
        return events

    def to_ics(self) -> bytes:
        """Serialize to ICS format."""
        cal = Calendar()
        cal.add("prodid", "-//TUI Calendar//EN")
        cal.add("version", "2.0")

        event = IcsEvent()
        event.add("uid", self.uid)
        event.add("dtstamp", datetime.now(timezone.utc))
        event.add("summary", self.summary)
        event.add("dtstart", self.dtstart)
        event.add("dtend", self.dtend)
        event.add("sequence", self.sequence)
        event.add("status", self.status)

        if self.description:
            event.add("description", self.description)
        if self.location:
            event.add("location", self.location)
        if self.rrule:
            event.add("rrule", self.rrule)

        cal.add_component(event)
        return cal.to_ical()

    def save(self, calendar_dir: Path) -> Path:
        """Save event to an .ics file, vdirsyncer-compatible."""
        safe = re.match(r"^[a-zA-Z0-9_.+@-]+$", self.uid)
        fname = self.uid if safe else hashlib.sha1(self.uid.encode()).hexdigest()
        target = calendar_dir / (fname + ".ics")

        # Atomic write
        fd, tmp_path = tempfile.mkstemp(dir=str(calendar_dir), suffix=".ics")
        try:
            os.write(fd, self.to_ics())
            os.close(fd)
            os.rename(tmp_path, str(target))
        except Exception:
            os.close(fd)
            os.unlink(tmp_path)
            raise

        self.filepath = target
        return target

    def delete(self) -> None:
        """Delete the .ics file."""
        if self.filepath and self.filepath.exists():
            self.filepath.unlink()
