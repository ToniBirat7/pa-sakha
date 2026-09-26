from uuid import UUID, uuid7

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import Device, Platform


async def touch_device(
    session: AsyncSession, user_id: UUID, device_id: UUID | None, platform: Platform
) -> UUID:
    """Mark a known device as seen, or register a new one; returns the device id.

    An unknown or foreign device id (row-level security hides other users' devices) gets a new
    device rather than an error, so a reinstalled app simply registers again.
    """
    if device_id is not None:
        known = await session.scalar(
            select(Device.id).where(Device.id == device_id, Device.platform == platform)
        )
        if known is not None:
            await session.execute(
                update(Device).where(Device.id == device_id).values(last_seen_at=func.now())
            )
            return device_id
    new_id = uuid7()
    session.add(Device(id=new_id, user_id=user_id, platform=platform, last_seen_at=func.now()))
    await session.flush()
    return new_id
