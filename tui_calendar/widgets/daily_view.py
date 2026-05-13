"""Daily calendar view widget with time grid and clickable event blocks."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.events import Click
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Static

from ..models import CalendarEvent
from .weekly_view import (
    HOUR_HEIGHT,
    HOURS_START,
    HOURS_END,
    EventBlock,
    TimeSlot,
    event_color,
)


class DailyDayColumn(Vertical):
    """Single wide day column for the daily view."""

    DEFAULT_CSS = """
    DailyDayColumn {
        width: 1fr;
        height: auto;
    }
    """

    def __init__(self, day: date, events: list[CalendarEvent], **kwargs) -> None:
        super().__init__(**kwargs)
        self.day = day
        self._events = events

    def compose(self) -> ComposeResult:
        for hour in range(HOURS_START, HOURS_END):
            yield TimeSlot(self.day, hour)

        for evt in self._events:
            if evt.all_day:
                continue
            start_hour = evt.start_dt.hour
            start_minute = evt.start_dt.minute
            actual_slot_height = HOUR_HEIGHT + 1
            top_offset = (start_hour - HOURS_START) * actual_slot_height + int(
                start_minute / 60 * actual_slot_height
            )
            duration_lines = max(1, int(evt.duration_minutes / 60 * actual_slot_height))
            block = EventBlock(evt, height=duration_lines)
            block.styles.offset = (0, top_offset)
            block.styles.height = duration_lines
            yield block


class DailyTimeLabels(Vertical):
    """Time labels for the daily view."""

    DEFAULT_CSS = """
    DailyTimeLabels {
        width: 8;
        height: auto;
    }
    .daily-time-label {
        height: 3;
        content-align: right middle;
        padding-right: 1;
        color: $text-muted;
        border-bottom: dashed $primary-background-darken-2;
    }
    """

    def compose(self) -> ComposeResult:
        for hour in range(HOURS_START, HOURS_END):
            h = hour % 12 or 12
            ampm = "AM" if hour < 12 else "PM"
            yield Static(f"[dim]{h} {ampm}[/]", classes="daily-time-label")


class DailyAllDayRow(Horizontal):
    """All-day events row for daily view."""

    DEFAULT_CSS = """
    DailyAllDayRow {
        height: auto;
        min-height: 2;
        max-height: 6;
        border-bottom: solid $primary-background;
        padding: 0 1;
    }
    .daily-allday-label {
        width: 8;
        height: auto;
        content-align: right middle;
        padding-right: 1;
        color: $text-muted;
    }
    .daily-allday-events {
        width: 1fr;
        height: auto;
    }
    """

    def __init__(self, day: date, events: list[CalendarEvent], **kwargs) -> None:
        super().__init__(**kwargs)
        self._day = day
        self._events = [e for e in events if e.all_day]

    def compose(self) -> ComposeResult:
        yield Static("[dim]all day[/]", classes="daily-allday-label")
        with Vertical(classes="daily-allday-events"):
            for e in self._events:
                yield EventBlock(e, height=1)


class DailyView(Container):
    """Full daily calendar view with time grid."""

    DEFAULT_CSS = """
    DailyView {
        height: 1fr;
        width: 1fr;
    }
    #daily-header {
        height: 3;
        width: 1fr;
        content-align: center middle;
        text-style: bold;
        border-bottom: solid $primary-background;
    }
    #daily-body {
        height: 1fr;
        width: 1fr;
        scrollbar-size: 0 0;
    }
    #daily-grid {
        height: auto;
        width: 1fr;
    }
    """

    class EventClicked(Message):
        def __init__(self, event: CalendarEvent) -> None:
            super().__init__()
            self.event = event

    class SlotClicked(Message):
        def __init__(self, day: date, hour: int) -> None:
            super().__init__()
            self.day = day
            self.hour = hour

    def __init__(
        self, day: date, events: list[CalendarEvent] | None = None, **kwargs
    ) -> None:
        super().__init__(**kwargs)
        self._day = day
        self._events = events or []

    def compose(self) -> ComposeResult:
        d = self._day
        today = date.today()
        day_name = d.strftime("%A")
        day_str = d.strftime("%B %d, %Y")
        if d == today:
            header_text = f"[bold reverse] Today [/] {day_name}, {day_str}"
        else:
            header_text = f"{day_name}, {day_str}"
        yield Static(header_text, id="daily-header")

        # All-day events
        all_day = [e for e in self._events if e.all_day]
        if all_day:
            yield DailyAllDayRow(d, self._events)

        # Scrollable time grid
        with VerticalScroll(id="daily-body"):
            with Horizontal(id="daily-grid"):
                yield DailyTimeLabels()
                yield DailyDayColumn(d, self._events)

    def on_mount(self) -> None:
        """Scroll to current hour on mount."""
        now = datetime.now()
        scroll_lines = max(0, (now.hour - HOURS_START - 2)) * HOUR_HEIGHT
        try:
            body = self.query_one("#daily-body", VerticalScroll)
            body.scroll_to(y=scroll_lines, animate=False)
        except Exception:
            pass

    def on_event_block_clicked(self, event: EventBlock.Clicked) -> None:
        self.post_message(self.EventClicked(event.event))

    def on_time_slot_clicked(self, event: TimeSlot.Clicked) -> None:
        self.post_message(self.SlotClicked(event.day, event.hour))
