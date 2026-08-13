import asyncio
from datetime import datetime, timezone

import pytest

from telemetry_gateway.models import (
    BootRegistrationResult,
    DeviceState,
    IngestResult,
    TelemetryInput,
)
from telemetry_gateway.service import TelemetryService


class FakeRepository:
    def __init__(
        self,
        result: IngestResult,
        calls: list[str],
        error: Exception | None = None,
    ) -> None:
        self.result = result
        self.calls = calls
        self.error = error
        self.state = result.state
        self.ingest_calls = 0

    def register_boot(self, _event):
        return BootRegistrationResult("device-01", "boot-a", 1, True)

    def ingest(self, _event, _received_at):
        self.ingest_calls += 1
        self.calls.append("ingest")
        if self.error is not None:
            raise self.error
        return self.result

    def list_current_states(self):
        return []

    def list_events(self, _limit):
        return []

    def ping(self):
        return True


class RecordingPublisher:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.states: list[DeviceState] = []

    async def publish(self, state: DeviceState) -> None:
        self.calls.append("publish")
        self.states.append(state)


def test_service_publishes_changed_state_after_ingestion_commits() -> None:
    event = TelemetryInput.model_validate(
        {
            "deviceId": "device-01",
            "bootId": "boot-a",
            "sequence": 1,
            "deviceTime": "2026-08-12T09:00:00Z",
            "metric": "temperature",
            "value": 21.4,
        }
    )
    state = DeviceState(
        device_id="device-01",
        boot_id="boot-a",
        generation=1,
        sequence=1,
        device_time="2026-08-12T09:00:00+00:00",
        received_at="2026-08-12T09:00:01+00:00",
        metric="temperature",
        value=21.4,
    )
    calls: list[str] = []
    repository = FakeRepository(IngestResult(False, True, state), calls)
    publisher = RecordingPublisher(calls)
    service = TelemetryService(
        repository,
        publisher,
        now=lambda: datetime(2026, 8, 12, 9, 0, 1, tzinfo=timezone.utc),
    )

    result = asyncio.run(service.ingest(event))

    assert result.current_changed is True
    assert publisher.states == [state]
    assert repository.ingest_calls == 1
    assert calls == ["ingest", "publish"]


def test_service_does_not_publish_duplicate_or_non_current_event() -> None:
    event = TelemetryInput.model_validate(
        {
            "deviceId": "device-01",
            "bootId": "boot-a",
            "sequence": 1,
            "deviceTime": "2026-08-12T09:00:00Z",
            "metric": "temperature",
            "value": 21.4,
        }
    )
    calls: list[str] = []
    repository = FakeRepository(IngestResult(True, False), calls)
    publisher = RecordingPublisher(calls)
    service = TelemetryService(repository, publisher)

    result = asyncio.run(service.ingest(event))

    assert result.duplicate is True
    assert publisher.states == []
    assert calls == ["ingest"]


def test_service_does_not_publish_when_ingestion_fails() -> None:
    event = TelemetryInput.model_validate(
        {
            "deviceId": "device-01",
            "bootId": "boot-a",
            "sequence": 1,
            "deviceTime": "2026-08-12T09:00:00Z",
            "metric": "temperature",
            "value": 21.4,
        }
    )
    calls: list[str] = []
    repository = FakeRepository(
        IngestResult(False, False), calls, error=RuntimeError("commit failed")
    )
    publisher = RecordingPublisher(calls)
    service = TelemetryService(repository, publisher)

    with pytest.raises(RuntimeError, match="commit failed"):
        asyncio.run(service.ingest(event))

    assert publisher.states == []
    assert calls == ["ingest"]
