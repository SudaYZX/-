"""
本模块职责：
轮询查询realtime_event表中的数据
实时推送到redis通道中

整个实时推送机制整体流程：
轮询搜索realtime_event表中的数据，将数据推送发布到redis通道中，数据中包括，要推送的通道名和数据
 |
建立ws连接，首次建立连接，拿到前端的的通道名
 |
利用redis中的发布和监听机制，用ws连接拿到的通道名注册目标redis通道
 |
实时监听redis该通道的数据，一旦有数据就send到前端（由于发布时已经将数据data“json.dumps”所以send_test就行）
 |
由于ws和redis两者缺一不可，两者协程独立，现在要想要：如果一方出现异常或关闭，另一方也进行关闭，防止资源泄露

# 注：这里只做第一步将轮询查询realtime_event表中的数据实时推送到redis通道中 (且为一个单独后台启动的协程worker)
"""
# 发布端
import asyncio
import json
import logging
from redis import RedisError

from src.app.services.realtime import RealTimeService
from src.common.event_loop import run_async
from src.common.settings.settings import get_settings
from src.infrastructure.db import AsyncSessionFactory
from src.infrastructure.redis_client import redis_client


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)

class RealtimeWorker:

    def __init__(self):
        self._settings = get_settings()
        # 在fastapi外部,所以要单独那session
        self._session_factory = AsyncSessionFactory
        self._redis_client = redis_client

    async def start(self):
        logger.info("Realtime Worker启动")

        while True:
            # 从数据库里面申领待发布的事件,发布到Redis通道
            claimed_event = await self._claim_process_event()
            # 没有领取到,让轮询休息一会
            if not claimed_event:
                await asyncio.sleep(0.8)

    async def _claim_process_event(self) -> bool:
        """
        职责：负责领取待发布的事件，发布到redis通道，修改该事件为已发布
        :return:  返回bool值标记是否领取到待发布的事件
        """
        # 要查询需要session
        async with self._session_factory() as session:
            # 将session传入realtime_service,在realtime_service里面统一做功能和查询
            # 1 实例化RealTimeService
            realtime_service = RealTimeService(session)

            # 2 查询待发布的事件
            event = await realtime_service.get_unpublish_event()
            if event is None:
                return False

            # 3 拿到事件确定要发布的通道.以及要发布的数据
            channel = self._settings.redis_channel_prefix + event.target
            channel_data = event.data

            # 4 将数据发布到Redis通道 (通道名,通道数据)
            try:
                await self._redis_client.publish(channel, json.dumps(channel_data))
            except RedisError as e:
                logger.exception("发布事件到Redis通道%s失败,原因:%s", channel, str(e))
                return False

            # 5 将事件标记为已发布
            await realtime_service.mark_published(event)

            # 6 返回
            return True




async def main():
    realtime_worker = RealtimeWorker()

    await  realtime_worker.start()


if __name__ == '__main__':
    # asyncio.run(main())
    run_async(main())




