# TUI Calendar

A terminal calendar app built with [Textual](https://textual.textualize.io/) for browsing and editing local `.ics` calendars. It is designed to work with vdirsyncer-managed calendars, including Google Calendar sync setups.

## Features

- Weekly and daily calendar views
- Full mouse support for navigation and event editing
- Create, edit, and delete events
- All-day and timed events
- Reads and writes standard `.ics` files
- Optional `vdirsyncer sync` integration

## Installation

```bash
pip install -e .
```

Then run:

```bash
tui-calendar
```

Python 3.10 or newer is required.

## Calendar Storage

By default, TUI Calendar looks for calendars in:

```text
~/.local/share/calendars
```

Each calendar should be a directory containing `.ics` files, for example:

```text
~/.local/share/calendars/
  personal/
    event-1.ics
  work/
    event-2.ics
```

To use a different directory, create `~/.config/tui-calendar/config.json`:

```json
{
  "calendars_dir": "/absolute/path/to/calendars"
}
```

Calendar directories are discovered when they contain at least one `.ics` file.

## Google Calendar Sync

This app does not talk to Google Calendar directly. Use `vdirsyncer` to sync Google Calendar to local `.ics` files, then run TUI Calendar against that local directory.

The in-app sync action runs:

```bash
vdirsyncer sync
```

Install and configure `vdirsyncer` separately if you want sync support.

## Controls

| Key | Action |
| --- | --- |
| `a` | Add event |
| `Left` | Previous day or week |
| `Right` | Next day or week |
| `t` | Jump to today |
| `v` | Toggle day/week view |
| `s` | Run `vdirsyncer sync` |
| `r` | Refresh from disk |
| `q` | Quit |

In the event form:

| Key | Action |
| --- | --- |
| `Ctrl+S` | Save |
| `Escape` | Cancel |
| `Enter` | Submit the current input |

## Development

Install the package in editable mode:

```bash
pip install -e .
```

Run the app locally:

```bash
tui-calendar
```
