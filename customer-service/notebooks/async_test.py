import asyncio
import selectors

from sqlalchemy import String, select, text
from sqlalchemy.exc import MissingGreenlet
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from src.common.settings.settings import get_settings

engine = create_async_engine(url=get_settings().database_url, echo=False)
AsyncSessionFactory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    # 自增主键
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(20))

    def __repr__(self):
        return f"id:{self.id},name:{self.name}"


async def select_demo():
    async with AsyncSessionFactory() as session:
        # print("1. 新增")
        # user = User(name="张三", age=20)
        # session.add(user)
        # await session.commit()

        print("2. 查询")
        stmt = select(User)
        db_user = (await session.scalars(stmt)).all()
        print(f"查询结果: {db_user}")


async def compare_expire_on_commit():
    async with AsyncSessionFactory() as session:
        user_tom = User(name="Tom")
        session.add(user_tom)

        # commit 成功后，若 expire_on_commit=True
        # SQLAlchemy 会把 user_tom 内存里的属性全部清空（标记为过期）
        # 当在访问 user_tom.name 时，SQLAlchemy 发现这个属性处于“过期”状态，会自动在后台偷偷发一条SQL去数据库把最新数据重新拉回来填进属性里。
        # 同步环境下，这一步是无感
        # 异步环境下，因为访问属性 user_tom.name 是普通同步语法（不能写 await），SQLAlchemy 无法在同步属性访问器里隐式执行异步 I/O 查询，所以直接抛出异常
        await session.commit()
        try:
            print(f"尝试在 commit 后直接读取属性: user_tom.id = {user_tom.name}")
        except Exception as e:
            print(f"原因：commit 后属性已过期，异步环境禁止隐式发起同步查询！\n   报错详情: {e}")


async def main():
    # 1. 初始化建表
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    # 2. 运行select
    await select_demo()

    # 3. 运行 expire_on_commit 对比
    # await compare_expire_on_commit()

    # 4. 关闭引擎
    await engine.dispose()
