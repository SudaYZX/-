import asyncio
import logging
from asyncio import FIRST_COMPLETED
from typing import Any

from fastapi import APIRouter,WebSocket,status

from src.app.schemas import CurrentUser
from src.app.services.auth import decode_access_token
from src.infrastructure.redis_client import redis_client
from src.common.settings.settings import get_settings

router = APIRouter(prefix="/api/v1", tags=["实时事件订阅者路由"])

@router.websocket("/realtime")
async def realtime(ws: WebSocket):
    """
    redis订阅端,订阅当前前端页面的用户id或者staff作为通道,监听redis该通道
    实时获取数据,一旦redis该通道里面出现数据,就通过ws发送到前端
    :param ws:
    :return:
    """

    # 1 首先先建立ws通道
    await ws.accept()

    # 2 首次建立ws通道会获取前端用户或staff是令牌token
    try:
        user_info : dict[str:Any] = await ws.receive_json()
        access_token = user_info["token"]
    except Exception as e:
        logging.exception(f"用户认证信息失败,原因{str(e)}")
        await ws.close(code=status.WS_1008_POLICY_VIOLATION,reason="用户认证失败")
        return

    # 3 根据用户或客服access_token解码获取用户信息
    current_user : CurrentUser = decode_access_token(access_token)

    # 4 根据用户信息确定要注册的redis通道
    target_channel = current_user.user_id if current_user.role == 'user' else "staff"

    # 5 服务打通,修改前端服务连接中图标
    await ws.send_json({"event_type": "connected"})

    # 6 注册到通道到redis(为后续步骤做铺垫)
    async with redis_client.pubsub() as pubsub:
        # 6.1 注册目标通道
        await pubsub.subscribe(get_settings().redis_channel_prefix + target_channel)

        # 6.2 转发监听到的目标通道数据
        async def event_forward():
            """
            职责：将通道的数据 转发到ws通道中推送给前端
            :return:
            """
            async for message in pubsub.listen():
                # 过滤掉连接成功的数据
                if message["type"] == "message":
                    channel_data = message["data"]
                    await ws.send_text(channel_data)


        # 6.3 定义从ws通道中从前端获取数据到后端
        async def listen_ws():
            """
            从前端获取ws通道里面传过来的数据
            【获取数据，监听前端有没有手动将ws通道关闭。【关闭浏览器或者页面】】
            注: 这个接口除了建立ws连接最开始的时候,接收用户的access_token,之后前端便不再发送消息到ws通道里面
            这里只是监听ws连接是否中断
            :return:
            """
            while True:
                await ws.receive_text() # DisconnectedError

        # 6.4 并发启动上面这两个协程任务执行,且把这两个协程任务对象收集到tasks列表中
        tasks = [
            asyncio.create_task(event_forward()),
            asyncio.create_task(listen_ws())
        ]



        # 6.5 监控两个协程任务执行情况
        # done:做完的（死掉的协程任务）列表
        # pending：在活着协程任务列表
        done, pending = await asyncio.wait(tasks,
                                           return_when=FIRST_COMPLETED)  # 当什么条件满足的时候 别等了(任意一个协程任务做完【1.正常执行完 2. 出现异常】，就别等了)

        # 6.6 取消未完成的协程任务
        for p in pending:
            p.cancel()  # 发送了一个取消协程任务的信号而已：CanneledError（await 处）

        # 6.7 真正让未做完的协程任务(取消掉)且异常静默处理
        await asyncio.gather(*tasks, return_exceptions=True)  # 真正让未做完的协程任务(取消掉)

    # 资源清理动作-----------优雅关闭--------------

    # 两个通管 通道一（ws） 通道二 （redis）
    # ws通道关闭，redis通道没有必要在保留(订阅者取消掉，redis客户端释放)
    # redis订阅准备取消掉或者redis客户端释放(redis宕机了)，ws通道关闭掉。
    # 二者要同时存活才有意义，只要有一方出现了问题，另外一方没有必要在存活。（同生共死）
    # 魔法棒：监控器监控二者。一方死了 ，死的人给我  活人也给我
    # 自己手动的把活的人给kill杀死。







