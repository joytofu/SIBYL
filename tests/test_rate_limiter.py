import pytest
import asyncio
import time
from ingester.rate_limiter import TokenBucket


@pytest.mark.asyncio
async def test_initial_tokens_available():
    bucket = TokenBucket(rate=10, capacity=10)
    start = time.monotonic()
    await bucket.acquire()
    elapsed = time.monotonic() - start
    assert elapsed < 0.1


@pytest.mark.asyncio
async def test_empty_bucket_blocks():
    bucket = TokenBucket(rate=100, capacity=1)
    await bucket.acquire()  # consumes the single token
    start = time.monotonic()
    await bucket.acquire()  # must wait for refill at rate=100/s -> ~0.01s
    elapsed = time.monotonic() - start
    assert elapsed >= 0.005


@pytest.mark.asyncio
async def test_refill_does_not_exceed_capacity():
    bucket = TokenBucket(rate=1000, capacity=2)
    await bucket.acquire()
    await bucket.acquire()
    await asyncio.sleep(0.1)
    await bucket.acquire()
    await bucket.acquire()
    done = False

    async def try_acquire():
        nonlocal done
        await bucket.acquire()
        done = True

    task = asyncio.create_task(try_acquire())
    await asyncio.sleep(0.0005)
    assert not done
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
