import asyncio
from decimal import Decimal

import pytest

from kur_bot.database import Database


async def test_persist_list_isolate_delete(db):
    one = await db.create(1, 1, "USD", "above", Decimal("40"), 20)
    two = await db.create(2, 2, "EUR", "below", Decimal("50"), 20)
    assert [a.id for a in await db.list_user(1)] == [one]
    assert [a.id for a in await db.list_user(2)] == [two]
    assert not await db.delete(2, one)
    assert not await db.delete(1, 999)
    restored = Database(db.path)
    await restored.initialize()
    assert [a.id for a in await restored.list_user(1)] == [one]
    assert await restored.delete(1, one)
    assert not await db.list_user(1)
    assert len(await db.list_user(2)) == 1


async def test_duplicate_limit_and_normalized_decimal(db):
    await db.create(1, 1, "USD", "above", Decimal("40.00"), 2)
    with pytest.raises(ValueError, match="zaten"):
        await db.create(1, 1, "USD", "above", Decimal("40"), 2)
    await db.create(1, 1, "EUR", "below", Decimal("50"), 2)
    with pytest.raises(ValueError, match="En fazla"):
        await db.create(1, 1, "USD", "below", Decimal("35"), 2)
    await db.create(2, 2, "USD", "above", Decimal("40"), 2)


async def test_atomic_claim_and_recovery(db):
    aid = await db.create(1, 1, "USD", "above", Decimal("40"), 20)
    results = await asyncio.gather(db.claim(aid), db.claim(aid))
    assert sorted(results) == [False, True]
    assert not await db.delete(1, aid)
    with pytest.raises(ValueError, match="zaten"):
        await db.create(1, 1, "USD", "above", Decimal("40"), 20)
    await db.initialize()
    assert (await db.list_user(1))[0].status == "uncertain"
    assert not await db.active()
    assert await db.delete(1, aid)


async def test_concurrent_user_limit(db):
    results = await asyncio.gather(
        *[db.create(1, 1, "USD", "above", Decimal(n), 1) for n in range(1, 6)],
        return_exceptions=True,
    )
    assert sum(isinstance(r, int) for r in results) == 1
    assert len(await db.active()) == 1


async def test_state_roundtrip(db):
    assert await db.get_state("missing") is None
    await db.set_state("sample", "one")
    await db.set_state("sample", "two")
    assert await db.get_state("sample") == "two"
