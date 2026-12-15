"""RequestCoalescer shares one in-flight fetch per key, even across cancellations."""

from __future__ import annotations

import asyncio

import pytest

from watcher import RequestCoalescer


@pytest.mark.asyncio
async def test_cancelled_waiter_does_not_orphan_the_in_flight_fetch():
    coalescer = RequestCoalescer()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def factory() -> str:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return "payload"

    first = asyncio.create_task(coalescer.run("key", factory))
    await started.wait()
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    second = asyncio.create_task(coalescer.run("key", factory))
    await asyncio.sleep(0)
    release.set()

    assert await second == "payload"
    assert calls == 1
    assert coalescer._futures == {}


@pytest.mark.asyncio
async def test_waiter_cancellation_does_not_cancel_shared_fetch_for_others():
    coalescer = RequestCoalescer()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def factory() -> str:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return "shared"

    waiter_one = asyncio.create_task(coalescer.run("key", factory))
    await started.wait()
    waiter_two = asyncio.create_task(coalescer.run("key", factory))
    waiter_one.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter_one
    release.set()

    assert await waiter_two == "shared"
    assert calls == 1


@pytest.mark.asyncio
async def test_completed_entry_is_cleared_so_a_later_call_fetches_again():
    coalescer = RequestCoalescer()
    calls = 0

    async def factory() -> int:
        nonlocal calls
        calls += 1
        return calls

    assert await coalescer.run("key", factory) == 1
    assert coalescer._futures == {}
    assert await coalescer.run("key", factory) == 2
    assert calls == 2


@pytest.mark.asyncio
async def test_failure_propagates_and_clears_the_entry():
    coalescer = RequestCoalescer()
    calls = 0

    async def failing() -> None:
        nonlocal calls
        calls += 1
        raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError, match="upstream down"):
        await coalescer.run("key", failing)
    assert coalescer._futures == {}

    with pytest.raises(RuntimeError, match="upstream down"):
        await coalescer.run("key", failing)
    assert calls == 2
