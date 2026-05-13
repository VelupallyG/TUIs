"""Weekly calendar view widget with time grid and clickable event blocks."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Optional

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.events import Click, MouseMove
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Static

from ..models import CalendarEvent

# ── Constants ──

HOUR_HEIGHT = 3  # lines per hour
HOURS_START = 0  # midnight
HOURS_END = 24  # midnight (full 24h)
TIME_COL_WIDTH = 6  # width of time labels column
DAY_HEADER_HEIGHT = 3  # height of day header row


# ── Color helpers ──

COLORS = [
    "darkcyan",
    "darkgreen",
    "dodgerblue",
    "darkred",
    "yellow",
    "blue",
    "magenta",
]


import hashlib


def _stable_hash(s: str) -> int:
    """Deterministic hash that doesn't change between launches."""
    return int(hashlib.md5(s.encode()).hexdigest(), 16)


def event_color(event: CalendarEvent, idx: int = 0) -> str:
    h = _stable_hash(event.calendar_name or event.uid)
    return COLORS[h % len(COLORS)]


# ── Day Header ──


class DayHeader(Static):
    """Header cell for a single day column."""

    DEFAULT_CSS = """
    DayHeader {
        width: 1fr;
        height: 3;
        content-align: center middle;
        border-bottom: solid $primary-background;
    }
    DayHeader:hover {
        background: $primary-background-lighten-1;
    }
    DayHeader.-today {
        background: $accent 30%;
        text-style: bold;
    }
    """

    class Clicked(Message):
        def __init__(self, day: date) -> None:
            super().__init__()
            self.day = day

    def __init__(self, day: date, **kwargs) -> None:
        self.day = day
        today = date.today()
        is_today = day == today
        day_name = day.strftime("%a")
        day_num = day.strftime("%d")
        month = day.strftime("%b")

        if is_today:
            label = (
                f"[bold]{day_name}[/]\n[bold reverse] {day_num} [/]\n[dim]{month}[/]"
            )
        else:
            label = f"[dim]{day_name}[/]\n{day_num}\n[dim]{month}[/]"

        super().__init__(label, **kwargs)
        if is_today:
            self.add_class("-today")

    def on_click(self, event: Click) -> None:
        self.post_message(self.Clicked(self.day))


# ── Event Block ──


class EventBlock(Static):
    """A clickable event block rendered over the time grid."""

    DEFAULT_CSS = """
    EventBlock {
        width: 1fr;
        padding: 0 1;
        margin: 0;
        overflow: hidden;
        position: absolute;
    }
    EventBlock:hover {
        text-style: bold reverse;
    }
    """

    class Clicked(Message):
        def __init__(self, event: CalendarEvent) -> None:
            super().__init__()
            self.event = event

    def __init__(self, event: CalendarEvent, height: int = 2, **kwargs) -> None:
        self.event = event
        color = event_color(event)

        if event.all_day:
            label = f"[{color} reverse] {event.summary} [/]"
        else:
            start_str = event.start_dt.strftime("%H:%M")
            label = f"[{color}]▎[/][{color} reverse] {start_str} {event.summary} [/]"

        super().__init__(label, **kwargs)
        self.styles.height = max(1, height)
        self.styles.background = f"{color} 15%"

    def on_click(self, event: Click) -> None:
        self.post_message(self.Clicked(self.event))


# ── Time Slot (one hour cell in one day column) ──


class TimeSlot(Static):
    """A single hour cell in the grid. Clickable to create events."""

    DEFAULT_CSS = """
    TimeSlot {
        width: 1fr;
        height: 3;
        border-bottom: dashed $primary-background-darken-2;
    }
    TimeSlot:hover {
        background: $primary-background 30%;
        border-bottom: dashed $primary-background 30%;
    }
    TimeSlot.-current-hour {
        border-left: tall $accent;
    }
    """

    class Clicked(Message):
        def __init__(self, day: date, hour: int) -> None:
            super().__init__()
            self.day = day
            self.hour = hour

    def __init__(self, day: date, hour: int, **kwargs) -> None:
        super().__init__("", **kwargs)
        self.day = day
        self.hour = hour
        now = datetime.now()
        if day == now.date() and hour == now.hour:
            self.add_class("-current-hour")

    def on_click(self, event: Click) -> None:
        self.post_message(self.Clicked(self.day, self.hour))


# ── Day Column ──


class DayColumn(Vertical):
    """A single day column with hour slots and event overlays."""

    DEFAULT_CSS = """
    DayColumn {
        width: 1fr;
        height: auto;
        border-right: solid $primary-background-darken-2;
    }
    """

    def __init__(self, day: date, events: list[CalendarEvent], **kwargs) -> None:
        super().__init__(**kwargs)
        self.day = day
        self._events = events

    def compose(self) -> ComposeResult:
        # Always render the full time grid
        for hour in range(HOURS_START, HOURS_END):
            yield TimeSlot(self.day, hour)

        # Overlay events with absolute positioning
        for evt in self._events:
            if evt.all_day:
                continue
            start_hour = evt.start_dt.hour
            start_minute = evt.start_dt.minute
            # Each TimeSlot is HOUR_HEIGHT content + 1 border = actual_slot_height
            actual_slot_height = HOUR_HEIGHT + 1  # border-bottom adds 1 row
            top_offset = (start_hour - HOURS_START) * actual_slot_height + int(
                start_minute / 60 * actual_slot_height
            )
            duration_lines = max(1, int(evt.duration_minutes / 60 * actual_slot_height))
            block = EventBlock(evt, height=duration_lines)
            block.styles.offset = (0, top_offset)
            block.styles.height = duration_lines
            yield block


# ── All-Day Row ──


class AllDayRow(Horizontal):
    """Row for all-day events spanning the top of the week."""

    DEFAULT_CSS = """
    AllDayRow {
        height: auto;
        min-height: 1;
        max-height: 4;
        border-bottom: solid $primary-background;
        padding: 0;
    }
    .all-day-cell {
        width: 1fr;
        height: auto;
        min-height: 1;
        padding: 0;
    }
    """

    def __init__(
        self, week_start: date, events_by_day: dict[date, list[CalendarEvent]], **kwargs
    ) -> None:
        super().__init__(**kwargs)
        self._week_start = week_start
        self._events = events_by_day

    def compose(self) -> ComposeResult:
        # Time column spacer
        yield Static("", classes="time-label-spacer")
        for offset in range(7):
            d = self._week_start + timedelta(days=offset)
            all_day = [e for e in self._events.get(d, []) if e.all_day]
            with Vertical(classes="all-day-cell"):
                for e in all_day:
                    yield EventBlock(e, height=1)


# ── Time Labels Column ──


class TimeLabels(Vertical):
    """The left column showing hour labels."""

    DEFAULT_CSS = """
    TimeLabels {
        width: 6;
        height: auto;
    }
    .time-label {
        height: 3;
        content-align: right middle;
        padding-right: 1;
        color: $text-muted;
    }
    .time-label-spacer {
        width: 6;
        height: 3;
    }
    """

    def compose(self) -> ComposeResult:
        for hour in range(HOURS_START, HOURS_END):
            h = hour % 12 or 12
            ampm = "AM" if hour < 12 else "PM"
            yield Static(f"[dim]{h}{ampm}[/]", classes="time-label")


# ── Now Line ──


class NowIndicator(Static):
    """A horizontal line showing the current time."""

    DEFAULT_CSS = """
    NowIndicator {
        height: 1;
        dock: top;
        background: transparent;
        color: $error;
    }
    """

    def __init__(self, **kwargs) -> None:
        now = datetime.now()
        super().__init__(f"[red]{'─' * 120}[/]", **kwargs)


# ── Main Weekly View ──


class WeeklyView(Container):
    """Full weekly calendar view with time grid."""

    DEFAULT_CSS = """
    WeeklyView {
        height: 1fr;
        width: 1fr;
    }
    #week-header-row {
        height: 3;
        width: 1fr;
    }
    #week-body {
        height: 1fr;
        width: 1fr;
        scrollbar-size: 0 0;
    }
    #week-grid {
        height: auto;
        width: 1fr;
    }
    """

    week_start = reactive(date.today)

    class EventClicked(Message):
        def __init__(self, event: CalendarEvent) -> None:
            super().__init__()
            self.event = event

    class SlotClicked(Message):
        def __init__(self, day: date, hour: int) -> None:
            super().__init__()
            self.day = day
            self.hour = hour

    class DayClicked(Message):
        def __init__(self, day: date) -> None:
            super().__init__()
            self.day = day

    def __init__(
        self, events_by_day: dict[date, list[CalendarEvent]] | None = None, **kwargs
    ) -> None:
        super().__init__(**kwargs)
        self._events_by_day = events_by_day or {}

    def set_events(
        self, events_by_day: dict[date, list[CalendarEvent]], week_start: date
    ) -> None:
        self._events_by_day = events_by_day
        self.week_start = week_start
        self.recompose()

    def compose(self) -> ComposeResult:
        ws = self.week_start
        if callable(ws):
            ws = ws()

        # Header row with day names
        with Horizontal(id="week-header-row"):
            yield Static("", classes="time-label-spacer")
            for offset in range(7):
                d = ws + timedelta(days=offset)
                yield DayHeader(d)

        # All-day events row
        has_all_day = any(
            any(e.all_day for e in evts) for evts in self._events_by_day.values()
        )
        if has_all_day:
            yield AllDayRow(ws, self._events_by_day)

        # Scrollable time grid
        with VerticalScroll(id="week-body"):
            with Horizontal(id="week-grid"):
                yield TimeLabels()
                for offset in range(7):
                    d = ws + timedelta(days=offset)
                    day_events = self._events_by_day.get(d, [])
                    yield DayColumn(d, day_events)

    def on_mount(self) -> None:
        """Scroll to current hour on mount."""
        now = datetime.now()
        scroll_lines = max(0, (now.hour - HOURS_START - 2)) * HOUR_HEIGHT
        try:
            body = self.query_one("#week-body", VerticalScroll)
            body.scroll_to(y=scroll_lines, animate=False)
        except Exception:
            pass

    # Bubble up child messages
    def on_event_block_clicked(self, event: EventBlock.Clicked) -> None:
        self.post_message(self.EventClicked(event.event))

    def on_time_slot_clicked(self, event: TimeSlot.Clicked) -> None:
        self.post_message(self.SlotClicked(event.day, event.hour))

    def on_day_header_clicked(self, event: DayHeader.Clicked) -> None:
        self.post_message(self.DayClicked(event.day))
