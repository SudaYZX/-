"""为已存在的 customer-service 库补齐表结构（可重复执行）。

用法：``python migrate_tasks.py``
"""

from src.app.models.models import Base
from src.common.event_loop import run_async
from src.infrastructure.db import engine


async def migrate() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(lambda db: Base.metadata.create_all(db, checkfirst=True))
    await engine.dispose()


if __name__ == "__main__":
    run_async(migrate())
    print("customer-service 迁移完成")
