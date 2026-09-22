# /// script
# requires-python = ">=3.12"
# dependencies = ["textual>=8,<9"]
# ///
"""One pane per container, live, in the terminal.

`make up` ends here, and `make logs` opens it on its own. `docker compose logs`
interleaves every service into a single column where the only thing separating
the API from Postgres is a prefix nobody reads; this gives each service its own
box, so "what is the worker doing" is a glance rather than a grep.

The backend writes JSON logs, which are unreadable raw. Those lines are parsed
and laid out as `time  LEVEL  message  key=value`; anything that is not our
JSON (Postgres, Redis, nginx) is printed exactly as it came.

Run it directly with `uv run tools/stack_logs.py` — the dependency above is
installed into a throwaway environment, so nothing is added to the backend's.
The pure functions here are covered by `tools/test_stack_logs.py`.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from collections import deque
from typing import Any, ClassVar

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid
from textual.widgets import Footer, Header, Input, RichLog

# Enough to scroll back through a boot sequence, bounded so a chatty container
# cannot grow the process without limit over a long afternoon.
MAX_LINES = 4000
TAIL = 200

# Long enough not to hammer Docker, short enough that a container going
# unhealthy shows up while you are still looking at it.
STATUS_SECONDS = 5.0
RECONNECT_SECONDS = 3.0

LEVEL_STYLES = {
    "debug": "dim",
    "info": "#6fd0a0",
    "warning": "#e8c97a",
    "error": "bold #f08a80",
    "critical": "bold white on #b4372e",
}

# Keys that have their own column. Everything else in a log record is an extra
# and is printed as key=value, which is where the interesting things live.
HEADLINE_KEYS = frozenset({"ts", "level", "msg", "service", "logger"})


def format_line(raw: str) -> Text:
    """One log line as it should appear in a pane.

    Our JSON gets columns; anything else is left alone rather than guessed at.
    """
    line = raw.rstrip("\n")
    try:
        record = json.loads(line)
    except ValueError:
        return Text(line)

    if not isinstance(record, dict) or "msg" not in record:
        return Text(line)

    level = str(record.get("level", "info")).lower()
    # Slicing the timestamp rather than parsing it: these are ISO-8601 in UTC
    # from our own logger, and a bad one should still print something.
    stamp = str(record.get("ts", ""))[11:19]

    out = Text()
    out.append(f"{stamp:<8} ", style="dim")
    out.append(f"{level.upper():<8}", style=LEVEL_STYLES.get(level, ""))
    out.append(str(record["msg"]))

    extras = {key: value for key, value in record.items() if key not in HEADLINE_KEYS}
    for key, value in extras.items():
        out.append(f"  {key}=", style="dim")
        out.append(str(value), style="#9fb8ac")
    return out


def parse_ps(output: str) -> list[dict[str, Any]]:
    """`docker compose ps --format json`, which is a JSON array on some
    versions and one object per line on others."""
    output = output.strip()
    if not output:
        return []
    try:
        parsed = json.loads(output)
    except ValueError:
        rows = []
        for line in output.splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
        return rows
    return parsed if isinstance(parsed, list) else [parsed]


def service_state(row: dict[str, Any]) -> tuple[str, str]:
    """The word to show beside a service name, and the colour for its dot."""
    health = str(row.get("Health") or "").lower()
    state = str(row.get("State") or "").lower()
    if health:
        colour = {"healthy": "#6fd0a0", "starting": "#e8c97a"}.get(health, "#f08a80")
        return health, colour
    if state == "running":
        return "running", "#6fd0a0"
    return state or "unknown", "#8a8a85"


class ServicePane(RichLog):
    """A box of one service's output.

    The lines are kept as Rich text alongside the widget's own rendering, which
    is what lets the pane be re-drawn with line numbers, with a filter applied,
    or handed to the clipboard as plain text.
    """

    def __init__(self, service: str) -> None:
        super().__init__(wrap=True, highlight=False, markup=False, max_lines=MAX_LINES)
        self.service = service
        self.records: deque[Text] = deque(maxlen=MAX_LINES)
        self.shown = 0
        self.can_focus = True
        self.border_title = service

    def set_status(self, label: str, colour: str) -> None:
        self.border_title = f"[{colour}]●[/] {self.service}  [dim]{label}[/]"

    def add(self, record: Text, *, numbers: bool, needle: str) -> None:
        self.records.append(record)
        if needle and needle.lower() not in record.plain.lower():
            return
        self.shown += 1
        self.write(self._numbered(record, self.shown) if numbers else record)

    def redraw(self, *, numbers: bool, needle: str) -> None:
        self.clear()
        self.shown = 0
        for record in self.records:
            if needle and needle.lower() not in record.plain.lower():
                continue
            self.shown += 1
            self.write(self._numbered(record, self.shown) if numbers else record)

    def wipe(self) -> None:
        self.records.clear()
        self.shown = 0
        self.clear()

    def as_text(self) -> str:
        return "\n".join(record.plain for record in self.records)

    @staticmethod
    def _numbered(record: Text, number: int) -> Text:
        return Text(f"{number:>5}  ", style="dim") + record


class StackLogs(App[None]):
    TITLE = "HR Mitra"
    SUB_TITLE = "stack logs"

    CSS = """
    Screen { background: #0d0f0e; }

    Grid#panes {
        grid-size: 2;
        grid-gutter: 1 2;
        padding: 1 2 0 2;
    }

    ServicePane {
        border: round #26302b;
        border-title-color: #d6e4dc;
        border-title-style: bold;
        padding: 0 1;
        background: #111413;
        overflow-x: hidden;
        scrollbar-size-vertical: 1;
        scrollbar-size-horizontal: 0;
        scrollbar-background: #111413;
        scrollbar-background-hover: #111413;
        scrollbar-color: #2f4b3d;
        scrollbar-color-hover: #3fa06e;
        scrollbar-color-active: #3fa06e;
    }

    ServicePane:focus {
        border: round #3fa06e;
        background: #121816;
    }

    Input#filter {
        display: none;
        dock: bottom;
        border: round #3fa06e;
        background: #111413;
        margin: 0 2;
    }

    Input#filter.open { display: block; }
    """

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "quit", "Quit"),
        Binding("z", "zoom", "Zoom"),
        Binding("c", "clear_pane", "Clear"),
        Binding("x", "clear_all", "Clear all"),
        Binding("y", "copy", "Copy"),
        Binding("n", "numbers", "Numbers"),
        Binding("w", "wrap", "Wrap"),
        Binding("p", "pause", "Pause"),
        Binding("slash", "filter", "Filter"),
        Binding("escape", "unfilter", "Clear filter", show=False),
    ]

    def __init__(self, services: list[str]) -> None:
        super().__init__()
        self.services = services
        self.numbers = False
        self.needle = ""
        self.zoomed: str | None = None
        self.processes: list[asyncio.subprocess.Process] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Grid(id="panes"):
            for service in self.services:
                yield ServicePane(service)
        yield Input(placeholder="filter every pane…", id="filter")
        yield Footer()

    def on_mount(self) -> None:
        self.relayout()
        for service in self.services:
            self.stream(service)
        self.panes[0].focus()
        self.refresh_status()
        self.set_interval(STATUS_SECONDS, self.refresh_status)

    @property
    def panes(self) -> list[ServicePane]:
        return list(self.query(ServicePane))

    def pane(self, service: str) -> ServicePane:
        return next(pane for pane in self.panes if pane.service == service)

    def focused_pane(self) -> ServicePane:
        if isinstance(self.focused, ServicePane):
            return self.focused
        return self.panes[0]

    @work(group="logs", exclusive=False)
    async def stream(self, service: str) -> None:
        """Follow one service until the app closes.

        `docker compose logs --follow` returns when the container stops, so the
        reconnect loop is what lets a restarted service pick its pane back up
        instead of leaving it frozen at the last line before the crash.
        """
        pane = self.pane(service)
        while True:
            process = await asyncio.create_subprocess_exec(
                "docker",
                "compose",
                "logs",
                "--follow",
                "--no-log-prefix",
                "--tail",
                str(TAIL),
                service,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                # A stack trace on one line is longer than the default 64 KiB
                # limit, and going over it kills the reader.
                limit=1024 * 1024,
            )
            self.processes.append(process)
            assert process.stdout is not None
            async for chunk in process.stdout:
                pane.add(
                    format_line(chunk.decode(errors="replace")),
                    numbers=self.numbers,
                    needle=self.needle,
                )
            await process.wait()
            pane.add(
                Text("— stream ended, waiting for the container —", style="dim italic"),
                numbers=self.numbers,
                needle=self.needle,
            )
            await asyncio.sleep(RECONNECT_SECONDS)

    # `exclusive` only cancels within a group, and the group matters: left on
    # the default one this would cancel every log stream on each refresh.
    @work(group="status", exclusive=True, thread=True)
    def refresh_status(self) -> None:
        """Health in each pane's title. On a thread: this shells out to Docker,
        and doing that on the event loop stutters the whole UI."""
        try:
            result = subprocess.run(
                ["docker", "compose", "ps", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return

        for row in parse_ps(result.stdout):
            service = str(row.get("Service", ""))
            if service in self.services:
                label, colour = service_state(row)
                self.call_from_thread(self.pane(service).set_status, label, colour)

    async def on_unmount(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                process.terminate()

    # Actions ---------------------------------------------------------------

    def action_zoom(self) -> None:
        target = self.focused_pane()
        self.zoomed = None if self.zoomed else target.service
        for pane in self.panes:
            pane.display = self.zoomed is None or pane.service == self.zoomed
        self.relayout()
        target.focus()

    def action_clear_pane(self) -> None:
        pane = self.focused_pane()
        pane.wipe()
        self.notify(f"cleared {pane.service}")

    def action_clear_all(self) -> None:
        for pane in self.panes:
            pane.wipe()
        self.notify("cleared every pane")

    def action_copy(self) -> None:
        pane = self.focused_pane()
        text = pane.as_text()
        if not text:
            self.notify(f"{pane.service} has nothing to copy", severity="warning")
            return
        # Two routes on purpose: the terminal escape works over SSH, and
        # `pbcopy` works in the terminals that have OSC 52 switched off.
        self.copy_to_clipboard(text)
        if shutil.which("pbcopy"):
            subprocess.run(["pbcopy"], input=text.encode(), check=False)
        self.notify(f"copied {len(pane.records)} lines from {pane.service}")

    def action_numbers(self) -> None:
        self.numbers = not self.numbers
        self.redraw_all()
        self.notify(f"line numbers {'on' if self.numbers else 'off'}")

    def action_wrap(self) -> None:
        for pane in self.panes:
            pane.wrap = not pane.wrap
        self.notify(f"wrap {'on' if self.panes[0].wrap else 'off'}")

    def action_pause(self) -> None:
        pane = self.focused_pane()
        pane.auto_scroll = not pane.auto_scroll
        self.notify(f"{pane.service} {'follows' if pane.auto_scroll else 'is held'}")

    def action_filter(self) -> None:
        field = self.query_one("#filter", Input)
        field.add_class("open")
        field.focus()

    def action_unfilter(self) -> None:
        field = self.query_one("#filter", Input)
        field.value = ""
        field.remove_class("open")
        self.needle = ""
        self.redraw_all()
        self.focused_pane().focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self.needle = event.value
        self.redraw_all()

    def on_input_submitted(self) -> None:
        self.query_one("#filter", Input).remove_class("open")
        self.focused_pane().focus()

    def redraw_all(self) -> None:
        for pane in self.panes:
            pane.redraw(numbers=self.numbers, needle=self.needle)

    # Layout ----------------------------------------------------------------

    def on_resize(self) -> None:
        self.relayout()

    def relayout(self) -> None:
        """How many boxes fit across.

        A pane narrower than about sixty columns wraps our log lines into
        confetti, so the count comes from the window rather than being fixed:
        one box on a small terminal or when zoomed, three on a wide one.
        """
        if self.zoomed or len(self.services) == 1:
            columns = 1
        else:
            columns = max(1, min(3, self.size.width // 60))
        self.query_one("#panes", Grid).styles.grid_size_columns = columns


def running_services() -> list[str]:
    result = subprocess.run(
        ["docker", "compose", "ps", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    return [
        str(row.get("Service"))
        for row in parse_ps(result.stdout)
        if str(row.get("State", "")).lower() == "running"
    ]


def main() -> int:
    services = running_services()
    if not services:
        print("Nothing is running. Start the stack with `make up` first.")
        return 1
    StackLogs(services).run()
    # The stack is deliberately left up: this is a window onto it, not its
    # lifecycle. Saying so beats discovering it from a stale port later.
    print("Containers are still running. `make down` stops them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
