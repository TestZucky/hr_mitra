# /// script
# requires-python = ">=3.12"
# dependencies = ["textual>=8,<9", "pytest>=8"]
# ///
"""Run with `uv run --with pytest pytest tools/test_stack_logs.py`.

Only the parsing is covered, and deliberately so: the layout is a matter of
taste and changes with it, but a log line that renders as `{"ts": ...}` or a
`docker compose ps` shape that silently produces an empty dashboard are bugs
you would otherwise find by squinting at a terminal.
"""

import json

from stack_logs import format_line, parse_ps, service_state


class TestFormatLine:
    def test_our_json_becomes_columns(self):
        line = json.dumps(
            {
                "ts": "2026-09-22T09:23:50.269Z",
                "level": "info",
                "service": "hr-worker",
                "logger": "app.worker",
                "msg": "worker started",
                "event": "worker.started",
            }
        )

        rendered = format_line(line).plain

        assert "09:23:50" in rendered
        assert "INFO" in rendered
        assert "worker started" in rendered
        # The extras are the point of reading logs; the routing keys are not.
        assert "event=worker.started" in rendered
        assert "hr-worker" not in rendered

    def test_a_line_that_is_not_json_is_left_alone(self):
        line = "2026-09-22 09:23:49.455 UTC [1] LOG:  database system is ready"

        assert format_line(line).plain == line

    def test_json_that_is_not_a_log_record_is_left_alone(self):
        assert format_line('{"hello": "world"}').plain == '{"hello": "world"}'
        assert format_line("[1, 2, 3]").plain == "[1, 2, 3]"

    def test_a_record_with_no_timestamp_still_renders(self):
        assert "boom" in format_line('{"level": "error", "msg": "boom"}').plain


class TestParsePs:
    def test_reads_the_array_form(self):
        rows = parse_ps('[{"Service": "api"}, {"Service": "db"}]')

        assert [row["Service"] for row in rows] == ["api", "db"]

    def test_reads_the_one_object_per_line_form(self):
        rows = parse_ps('{"Service": "api"}\n{"Service": "db"}\n')

        assert [row["Service"] for row in rows] == ["api", "db"]

    def test_nothing_running_is_not_an_error(self):
        assert parse_ps("") == []
        assert parse_ps("   \n") == []


class TestServiceState:
    def test_health_wins_over_state(self):
        label, _ = service_state({"State": "running", "Health": "starting"})

        assert label == "starting"

    def test_a_service_without_a_healthcheck_reports_its_state(self):
        label, colour = service_state({"State": "running", "Health": ""})

        assert label == "running"
        assert colour == "#6fd0a0"

    def test_an_unhealthy_service_is_not_coloured_like_a_healthy_one(self):
        _, healthy = service_state({"State": "running", "Health": "healthy"})
        _, unhealthy = service_state({"State": "running", "Health": "unhealthy"})

        assert healthy != unhealthy
