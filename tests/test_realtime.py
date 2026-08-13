import asyncio

from telemetry_gateway.models import DeviceState
from telemetry_gateway.realtime import RealtimeHub


class FakeWebSocket:
    def __init__(self, block_sends: bool = False) -> None:
        self.block_sends = block_sends
        self.accepted = False
        self.sent: list[dict] = []
        self.send_started = asyncio.Event()
        self.release_send = asyncio.Event()
        self.closed = asyncio.Event()
        self.close_code: int | None = None

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, message: dict) -> None:
        self.send_started.set()
        if self.block_sends:
            await self.release_send.wait()
        self.sent.append(message)

    async def close(self, code: int = 1000) -> None:
        self.close_code = code
        self.closed.set()


def state(sequence: int) -> DeviceState:
    return DeviceState(
        device_id="device-01",
        boot_id="boot-a",
        generation=1,
        sequence=sequence,
        device_time=f"2026-08-12T09:00:{sequence:02d}+00:00",
        received_at=f"2026-08-12T09:00:{sequence:02d}+00:00",
        metric="temperature",
        value=20.0 + sequence,
    )


def test_slow_client_is_bounded_and_does_not_block_healthy_client() -> None:
    async def scenario() -> None:
        hub = RealtimeHub(max_queue_size=1)
        slow = FakeWebSocket(block_sends=True)
        healthy = FakeWebSocket()
        await hub.connect(slow)  # type: ignore[arg-type]
        await hub.connect(healthy)  # type: ignore[arg-type]

        await hub.publish(state(1))
        await asyncio.wait_for(slow.send_started.wait(), timeout=0.5)
        await asyncio.sleep(0)
        assert len(healthy.sent) == 1

        await hub.publish(state(2))
        await asyncio.sleep(0)
        assert len(healthy.sent) == 2

        await hub.publish(state(3))
        await asyncio.wait_for(slow.closed.wait(), timeout=0.5)
        await asyncio.sleep(0)

        assert slow.close_code == 1013
        assert hub.size == 1
        assert [message["data"]["sequence"] for message in healthy.sent] == [1, 2, 3]

        hub.disconnect(healthy)  # type: ignore[arg-type]
        await asyncio.wait_for(healthy.closed.wait(), timeout=0.5)

    asyncio.run(scenario())
