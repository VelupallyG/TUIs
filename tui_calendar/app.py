"""Main Textual application for tui-calendar."""

from __future__ import annotations

import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    Static,
    Switch,
)

from .calendar_store import CalendarStore
from .config import get_calendar_paths
from .models import CalendarEvent
from .widgets.daily_view import DailyView
from .widgets.weekly_view import WeeklyView


# ── Add/Edit Event Modal ──


class EventFormScreen(ModalScreen[dict | None]):
    """Modal for adding or editing a calendar event."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+s", "save", "Save"),
    ]

    CSS = """
    EventFormScreen {
        align: center middle;
    }
    #event-dialog {
        width: 65;
        height: auto;
        max-height: 80%;
        border: thick $accent;
        background: $surface;
        padding: 1 2;
        overflow-y: auto;
    }
    #event-dialog Label {
        margin-top: 1;
    }
    #event-dialog Input {
        margin-bottom: 0;
    }
    .form-row {
        height: 3;
        align: left middle;
    }
    .time-row {
        height: 3;
        align: left middle;
    }
    .time-row Input {
        width: 1fr;
    }
    .time-row .ampm-btn {
        min-width: 5;
        margin-left: 1;
    }
    .ampm-btn.-active {
        background: $accent;
        color: $text;
        text-style: bold;
    }
    #event-buttons {
        margin-top: 1;
        height: 3;
        align: right middle;
    }
    #event-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(
        self,
        title: str = "New Event",
        event: CalendarEvent | None = None,
        default_date: date | None = None,
        default_hour: int | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._title = title
        self._event = event
        self._default_date = default_date or date.today()
        self._default_hour = default_hour if default_hour is not None else 9

    def compose(self) -> ComposeResult:
        e = self._event
        with Vertical(id="event-dialog"):
            yield Label(f"[bold]{self._title}[/]")

            yield Label("Title")
            yield Input(
                value=e.summary if e else "",
                placeholder="Event title...",
                id="evt-summary",
            )

            yield Label("Date (YYYY-MM-DD)")
            default_date = ""
            if e:
                d = (
                    e.dtstart
                    if isinstance(e.dtstart, date)
                    and not isinstance(e.dtstart, datetime)
                    else e.start_dt.date()
                )
                default_date = d.isoformat()
            else:
                default_date = self._default_date.isoformat()
            yield Input(value=default_date, id="evt-date")

            yield Label("Start time (leave empty for all-day)")
            default_start = ""
            default_start_ampm = "AM"
            if e and not e.all_day:
                h = e.start_dt.hour
                default_start_ampm = "PM" if h >= 12 else "AM"
                h12 = h % 12 or 12
                default_start = f"{h12}:{e.start_dt.strftime('%M')}"
            elif not e and self._default_hour is not None:
                default_start_ampm = "PM" if self._default_hour >= 12 else "AM"
                h12 = self._default_hour % 12 or 12
                default_start = f"{h12}:00"
            with Horizontal(classes="time-row"):
                yield Input(value=default_start, placeholder="9:00", id="evt-start")
                yield Button(
                    "AM",
                    id="btn-start-am",
                    classes="ampm-btn"
                    + (" -active" if default_start_ampm == "AM" else ""),
                )
                yield Button(
                    "PM",
                    id="btn-start-pm",
                    classes="ampm-btn"
                    + (" -active" if default_start_ampm == "PM" else ""),
                )

            yield Label("End time")
            default_end = ""
            default_end_ampm = "AM"
            if e and not e.all_day:
                h = e.end_dt.hour
                default_end_ampm = "PM" if h >= 12 else "AM"
                h12 = h % 12 or 12
                default_end = f"{h12}:{e.end_dt.strftime('%M')}"
            elif not e and self._default_hour is not None:
                end_h = self._default_hour + 1
                default_end_ampm = "PM" if end_h >= 12 else "AM"
                h12 = end_h % 12 or 12
                default_end = f"{h12}:00"
            with Horizontal(classes="time-row"):
                yield Input(value=default_end, placeholder="10:00", id="evt-end")
                yield Button(
                    "AM",
                    id="btn-end-am",
                    classes="ampm-btn"
                    + (" -active" if default_end_ampm == "AM" else ""),
                )
                yield Button(
                    "PM",
                    id="btn-end-pm",
                    classes="ampm-btn"
                    + (" -active" if default_end_ampm == "PM" else ""),
                )

            yield Label("Description (optional)")
            yield Input(
                value=e.description if e else "",
                placeholder="",
                id="evt-desc",
            )

            yield Label("Location (optional)")
            yield Input(
                value=e.location if e else "",
                placeholder="",
                id="evt-location",
            )

            with Horizontal(id="event-buttons"):
                yield Button(
                    "Save" if e else "Add",
                    variant="primary",
                    id="btn-save",
                )
                if e:
                    yield Button("Delete", variant="error", id="btn-delete")
                yield Button("Cancel", id="btn-cancel")
            yield Label("[dim]Ctrl+S to save · Escape to cancel · Enter to submit[/]")

    def on_mount(self) -> None:
        self.query_one("#evt-summary", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "btn-save":
            self._submit()
        elif bid == "btn-delete":
            self.dismiss({"action": "delete"})
        elif bid == "btn-cancel":
            self.dismiss(None)
        elif bid in ("btn-start-am", "btn-start-pm"):
            self.query_one("#btn-start-am", Button).set_class(
                bid == "btn-start-am", "-active"
            )
            self.query_one("#btn-start-pm", Button).set_class(
                bid == "btn-start-pm", "-active"
            )
        elif bid in ("btn-end-am", "btn-end-pm"):
            self.query_one("#btn-end-am", Button).set_class(
                bid == "btn-end-am", "-active"
            )
            self.query_one("#btn-end-pm", Button).set_class(
                bid == "btn-end-pm", "-active"
            )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._submit()

    def action_save(self) -> None:
        self._submit()

    def _submit(self) -> None:
        summary = self.query_one("#evt-summary", Input).value.strip()
        if not summary:
            return

        date_str = self.query_one("#evt-date", Input).value.strip()
        try:
            evt_date = date.fromisoformat(date_str)
        except ValueError:
            return

        start_str = self.query_one("#evt-start", Input).value.strip()
        end_str = self.query_one("#evt-end", Input).value.strip()
        description = self.query_one("#evt-desc", Input).value.strip()
        location = self.query_one("#evt-location", Input).value.strip()

        if start_str:
            try:
                start_ampm = (
                    "PM"
                    if self.query_one("#btn-start-pm", Button).has_class("-active")
                    else "AM"
                )
                end_ampm = (
                    "PM"
                    if self.query_one("#btn-end-pm", Button).has_class("-active")
                    else "AM"
                )
                start_time = datetime.strptime(
                    f"{start_str} {start_ampm}", "%I:%M %p"
                ).time()
                if end_str:
                    end_time = datetime.strptime(
                        f"{end_str} {end_ampm}", "%I:%M %p"
                    ).time()
                else:
                    end_time = (
                        datetime.combine(evt_date, start_time) + timedelta(hours=1)
                    ).time()
            except ValueError:
                return

            dtstart = datetime.combine(evt_date, start_time)
            dtend = datetime.combine(evt_date, end_time)
            all_day = False
        else:
            dtstart = evt_date
            dtend = evt_date + timedelta(days=1)
            all_day = True

        self.dismiss(
            {
                "action": "save",
                "summary": summary,
                "dtstart": dtstart,
                "dtend": dtend,
                "all_day": all_day,
                "description": description,
                "location": location,
            }
        )

    def action_cancel(self) -> None:
        self.dismiss(None)


# ── Confirm Dialog ──


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    CSS = """
    ConfirmScreen { align: center middle; }
    #confirm-dialog {
        width: 45; height: auto;
        border: thick $error; background: $surface; padding: 1 2;
    }
    #confirm-buttons { margin-top: 1; height: 3; align: center middle; }
    #confirm-buttons Button { margin-left: 1; }
    """

    def __init__(self, message: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-dialog"):
            yield Label(self._message)
            with Horizontal(id="confirm-buttons"):
                yield Button("Yes", variant="error", id="btn-yes")
                yield Button("No", variant="primary", id="btn-no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "btn-yes")

    def action_cancel(self) -> None:
        self.dismiss(False)


# ── Navigation Bar ──


class NavBar(Horizontal):
    """Top navigation bar with week navigation and add button."""

    DEFAULT_CSS = """
    NavBar {
        dock: top;
        height: 3;
        align: center middle;
        background: $primary-background;
        padding: 0 2;
    }
    NavBar Button {
        min-width: 3;
        margin: 0 1;
    }
    #nav-title-input {
        width: auto;
        min-width: 20;
        max-width: 30;
        content-align: center middle;
        text-style: bold;
        padding: 0 1;
        border: none;
        background: transparent;
    }
    #nav-title-input:focus {
        border: tall $accent;
        background: $surface;
    }
    #nav-spacer {
        width: 1fr;
    }
    #btn-add-event {
        min-width: 12;
    }
    """

    class Navigate(Message):
        def __init__(self, direction: int) -> None:
            super().__init__()
            self.direction = direction

    class TodayPressed(Message):
        pass

    class AddPressed(Message):
        pass

    class SyncPressed(Message):
        pass

    class ViewToggled(Message):
        pass

    class MonthJump(Message):
        def __init__(self, target_date: date) -> None:
            super().__init__()
            self.target_date = target_date

    def __init__(self, week_start: date, view_mode: str = "week", **kwargs) -> None:
        super().__init__(**kwargs)
        self._week_start = week_start
        self._view_mode = view_mode

    def compose(self) -> ComposeResult:
        yield Button("◀", id="btn-prev", variant="default")
        yield Button("Today", id="btn-today", variant="primary")
        yield Button("▶", id="btn-next", variant="default")
        yield Input(
            value=self._format_title(),
            id="nav-title-input",
        )
        yield Static("", id="nav-spacer")
        view_label = "Week" if self._view_mode == "day" else "Day"
        yield Button(view_label, id="btn-view-toggle", variant="default")
        yield Button("↻ Sync", id="btn-sync", variant="default")
        yield Button("+ Event", id="btn-add-event", variant="success")

    def update_title(self, week_start: date, view_mode: str = "week") -> None:
        self._week_start = week_start
        self._view_mode = view_mode
        try:
            self.query_one("#nav-title-input", Input).value = self._format_title()
        except Exception:
            pass

    def _format_title(self) -> str:
        ws = self._week_start
        return ws.strftime("%B, %Y")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-prev":
            self.post_message(self.Navigate(-1))
        elif event.button.id == "btn-next":
            self.post_message(self.Navigate(1))
        elif event.button.id == "btn-today":
            self.post_message(self.TodayPressed())
        elif event.button.id == "btn-add-event":
            self.post_message(self.AddPressed())
        elif event.button.id == "btn-sync":
            self.post_message(self.SyncPressed())
        elif event.button.id == "btn-view-toggle":
            self.post_message(self.ViewToggled())

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "nav-title-input":
            text = event.value.strip()
            target = self._parse_month_year(text)
            if target:
                self.post_message(self.MonthJump(target))
            else:
                # Reset to current title on bad input
                event.input.value = self._format_title()

    def _parse_month_year(self, text: str) -> date | None:
        """Parse 'Month, Year' or 'Month Year' into first day of that month."""
        text = text.replace(",", " ").strip()
        for fmt in ("%B %Y", "%b %Y"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None


# ── Main App ──


class TUICalendarApp(App):
    """A Textual-based Google Calendar TUI with full mouse support."""

    TITLE = "TUI Calendar"

    CSS = """
    Screen {
        background: $surface;
    }
    .time-label-spacer {
        width: 6;
        height: 3;
    }
    """

    BINDINGS = [
        Binding("a", "add_event", "Add Event", show=True),
        Binding("left", "prev", "Prev", show=False),
        Binding("right", "next", "Next", show=False),
        Binding("t", "today", "Today", show=True),
        Binding("v", "toggle_view", "Toggle View", show=True),
        Binding("s", "sync", "Sync", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("q", "quit", "Quit", show=True),
    ]

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.store = CalendarStore()
        today = date.today()
        self._week_start = today - timedelta(days=(today.weekday() + 1) % 7)
        self._current_day = today
        self._view_mode = "week"  # "week" or "day"

    def compose(self) -> ComposeResult:
        yield Header()
        yield NavBar(self._week_start, view_mode=self._view_mode, id="navbar")
        if self._view_mode == "week":
            events_by_day = self.store.events_for_week(self._week_start)
            view = WeeklyView(events_by_day=events_by_day, id="weekly-view")
            view.week_start = self._week_start
            yield view
        else:
            events = self.store.events_for_date(self._current_day)
            yield DailyView(self._current_day, events, id="daily-view")
        yield Footer()

    async def _reload(self, from_disk: bool = False) -> None:
        """Update the view. Only re-reads .ics files when from_disk=True."""
        if from_disk:
            self.store.reload()
        await self.recompose()

    # ── Navigation ──

    async def action_prev(self) -> None:
        if self._view_mode == "week":
            self._week_start -= timedelta(weeks=1)
        else:
            self._current_day -= timedelta(days=1)
        await self._reload()

    async def action_next(self) -> None:
        if self._view_mode == "week":
            self._week_start += timedelta(weeks=1)
        else:
            self._current_day += timedelta(days=1)
        await self._reload()

    async def action_today(self) -> None:
        today = date.today()
        self._week_start = today - timedelta(days=(today.weekday() + 1) % 7)
        self._current_day = today
        await self._reload()

    async def action_toggle_view(self) -> None:
        if self._view_mode == "week":
            self._view_mode = "day"
            self._current_day = date.today()
        else:
            self._view_mode = "week"
            self._week_start = self._current_day - timedelta(
                days=(self._current_day.weekday() + 1) % 7
            )
        await self._reload()

    async def on_nav_bar_navigate(self, event: NavBar.Navigate) -> None:
        if self._view_mode == "week":
            self._week_start += timedelta(weeks=event.direction)
        else:
            self._current_day += timedelta(days=event.direction)
        await self._reload()

    async def on_nav_bar_today_pressed(self, event: NavBar.TodayPressed) -> None:
        await self.action_today()

    async def on_nav_bar_view_toggled(self, event: NavBar.ViewToggled) -> None:
        await self.action_toggle_view()

    async def on_nav_bar_month_jump(self, event: NavBar.MonthJump) -> None:
        first_of_month = event.target_date
        self._week_start = first_of_month - timedelta(
            days=(first_of_month.weekday() + 1) % 7
        )
        self._current_day = first_of_month
        await self._reload()

    def on_nav_bar_add_pressed(self, event: NavBar.AddPressed) -> None:
        self.action_add_event()

    def on_nav_bar_sync_pressed(self, event: NavBar.SyncPressed) -> None:
        self.action_sync()

    # ── Event CRUD ──

    def action_add_event(self) -> None:
        self._show_event_form()

    def _show_event_form(
        self,
        event: CalendarEvent | None = None,
        default_date: date | None = None,
        default_hour: int | None = None,
    ) -> None:
        title = "Edit Event" if event else "New Event"

        async def on_result(result: dict | None) -> None:
            if not result:
                return
            if result.get("action") == "delete" and event:
                self._confirm_delete(event)
                return
            if result.get("action") == "save":
                if event:
                    event.summary = result["summary"]
                    event.dtstart = result["dtstart"]
                    event.dtend = result["dtend"]
                    event.all_day = result["all_day"]
                    event.description = result["description"]
                    event.location = result["location"]
                    self.store.update_event(event)
                else:
                    self.store.add_event(
                        summary=result["summary"],
                        dtstart=result["dtstart"],
                        dtend=result["dtend"],
                        all_day=result["all_day"],
                        description=result["description"],
                        location=result["location"],
                    )
                await self._reload(from_disk=True)

        self.push_screen(
            EventFormScreen(
                title=title,
                event=event,
                default_date=default_date,
                default_hour=default_hour,
            ),
            callback=on_result,
        )

    def _confirm_delete(self, event: CalendarEvent) -> None:
        async def on_confirm(confirmed: bool) -> None:
            if confirmed:
                self.store.delete_event(event)
                await self._reload(from_disk=True)

        self.push_screen(
            ConfirmScreen(f"Delete '{event.summary}'?"),
            callback=on_confirm,
        )

    # ── Weekly View Messages ──

    def on_weekly_view_event_clicked(self, event: WeeklyView.EventClicked) -> None:
        self._show_event_form(event=event.event)

    def on_weekly_view_slot_clicked(self, event: WeeklyView.SlotClicked) -> None:
        self._show_event_form(default_date=event.day, default_hour=event.hour)

    def on_weekly_view_day_clicked(self, event: WeeklyView.DayClicked) -> None:
        self._show_event_form(default_date=event.day)

    # ── Daily View Messages ──

    def on_daily_view_event_clicked(self, event: DailyView.EventClicked) -> None:
        self._show_event_form(event=event.event)

    def on_daily_view_slot_clicked(self, event: DailyView.SlotClicked) -> None:
        self._show_event_form(default_date=event.day, default_hour=event.hour)

    # ── Sync ──

    async def action_sync(self) -> None:
        """Run vdirsyncer sync in the background."""
        self.notify("Syncing with Google Calendar...")
        try:
            result = subprocess.run(
                ["vdirsyncer", "sync"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                await self._reload(from_disk=True)
                self.notify("Sync complete!", severity="information")
            else:
                self.notify(f"Sync error: {result.stderr[:100]}", severity="error")
        except FileNotFoundError:
            self.notify(
                "vdirsyncer not found. Install with: pip install vdirsyncer",
                severity="error",
            )
        except subprocess.TimeoutExpired:
            self.notify("Sync timed out", severity="warning")

    async def action_refresh(self) -> None:
        await self._reload(from_disk=True)


def main() -> None:
    app = TUICalendarApp()
    app.run()


if __name__ == "__main__":
    main()
