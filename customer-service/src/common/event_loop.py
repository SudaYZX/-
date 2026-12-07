"""
需要启动异步的uvicorn
但是Windows默认启动的事件循环不支持
自定义运行异步代码时启动的事件循环
"""
import asyncio
import selectors
from collections.abc import Coroutine


def run_async(coro: Coroutine):
    """
    职责：将传入的协程对象用指定的事件循环执行
    :param coro:
    :return:
    """
    asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))