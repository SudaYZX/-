"""为已存在的 ai-service 库补齐表结构（可重复执行）。

用法：``python migrate.py``
"""

from sqlalchemy import text

from src.app.models.models import Base
from src.common.event_loop import run_async
from src.infrastructure.db import async_engine


async def migrate() -> None:
    async with async_engine.begin() as connection:
        await connection.run_sync(lambda db: Base.metadata.create_all(db, checkfirst=True))
        # 老库的 knowledge_chunks 没有 chunk_index，用 IF NOT EXISTS 保证可重复执行
        await connection.execute(text(
            "ALTER TABLE knowledge_chunks "
            "ADD COLUMN IF NOT EXISTS chunk_index INTEGER NOT NULL DEFAULT 0"
        ))
    await async_engine.dispose()


if __name__ == "__main__":
    run_async(migrate())
    print("ai-service 迁移完成")
