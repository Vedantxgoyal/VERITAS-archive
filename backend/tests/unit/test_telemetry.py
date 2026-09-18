import pytest
from fastapi import FastAPI
from opentelemetry import trace
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.telemetry import add_trace_context, configure_telemetry, shutdown_telemetry


def test_telemetry_is_disabled_without_an_endpoint() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    assert configure_telemetry(FastAPI(), engine) is None


def test_shutdown_accepts_a_missing_provider() -> None:
    shutdown_telemetry(None)


def test_telemetry_configures_a_tracer_provider_when_an_endpoint_is_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "otel_exporter_otlp_endpoint", "http://collector:4318/")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    provider = configure_telemetry(FastAPI(), engine)

    assert provider is not None
    shutdown_telemetry(provider)


def test_log_events_are_untouched_outside_a_span() -> None:
    event = add_trace_context(None, "info", {"event": "hello"})

    assert event == {"event": "hello"}


def test_log_events_carry_trace_ids_inside_a_span() -> None:
    from opentelemetry.sdk.trace import TracerProvider

    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("work") as span:
        event = add_trace_context(None, "info", {"event": "hello"})
        expected = format(span.get_span_context().trace_id, "032x")

    assert event["trace_id"] == expected
    assert len(event["span_id"]) == 16
    assert trace.get_current_span().get_span_context().is_valid is False
