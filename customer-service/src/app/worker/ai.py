"""
(轮询while Ture)后台启动,独立运行
负责实时拉取ConversationTurn表里面，时间超过collect_until的消息
将消息和历史打包交给ai处理
"""
import asyncio
import logging
from typing import Any
import httpx

from src.app.services.auth import encode_downstream_token
from src.app.services.chat import ChatService
from src.common.settings.settings import get_settings
from src.infrastructure.db import AsyncSessionFactory

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


class AIWorker:

    def __init__(self):
        self._settings = get_settings()
        self._session_factory = AsyncSessionFactory


    async def start(self):
        """
        启动入口
        :return:
        """
        logger.info('AIWorker start')

        while True:
            #申领并处理轮次,返回对象是为了,后面如果没有申领到,就休眠0.1秒然后继续轮询,防止cpu一直空转
            claimed_turn =  await self._claim_process_turn()

            if not claimed_turn:
                await asyncio.sleep(self._settings.ai_worker_poll_interval_ms/1000)

    async def _claim_process_turn(self) -> bool:
        """
        领取并处理轮次
        :return:
        """
        #要从数据库里面吗拿到turn消息,需要session
        async with self._session_factory() as session:
            # 1.为了代码统一简洁易维护,session操作数据库统一放chat_service里面
            chat_service = ChatService(session)

            # 2.领取轮次turn并且组装AI_Service需要的数据payload
            claimed_turn_payload = await chat_service.claim_turn_build_payload()
            if claimed_turn_payload is None:
                return False

            # 3.解包获取claimed_turn_payload里面的数据 tuple(claimed_turn,payload,user_id)
            claimed_turn,payload,user_id = claimed_turn_payload

            # 4.调用AI Service处理轮次消息
            ai_result, error = await self._call_ai_service(payload, user_id)
            
            # 5.处理AI Service的返回结果 并修改轮次turn的终态(是否正常生产或用户打断,或超时)
            await chat_service.finish_turn(claimed_turn,ai_result, error)

            # 6.完成处理返回True,不会终止轮询,就是给claimed_turn返回一个值,不用进行下一次100ms的等待,更多起标识作用
            return True

    async def _call_ai_service(self,
                               payload : dict[str,Any],
                               user_id:str) -> tuple[dict[str,Any] | None, Exception | None]:
        """
        输入payload和用户id调用AI Service,输出将AI推理生成的内容封装成的字典形式,或者调用AI Service失败返回错误信息
        职责：调用AI Service
        携带两部分的认证信息：
        1. 用户身份的令牌，确保AI Service推理任务的时候，锁定用户
        2. 服务之间调用认证令牌。确保服务调用可信
        :param payload:
        :param user_id:
        :return:
        """
        #模板代码

        # 1.构建下游业务令牌(短有效期 + read scope；写操作只能由页面确认接口发起)
        access_token = encode_downstream_token(user_id, scope="read")

        # 2.构建请求头数据
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }

        # 3. 获取http客户端，发送请求 获取响应(粘贴)

        # c) 构建超时
        timeout = httpx.Timeout(self._settings.ai_timeout_seconds, connect=3)

        # d) 发送请求
        try:
            # 无ai测试
            # raise RuntimeError("debug")
            async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                response = await client.post(
                    f"{self._settings.ai_service_url}/internal/v1/agent/runs",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                return response.json(), None
        except Exception as exc:
            logger.exception("会话 %s 调用 AI Service 失败: %s", payload["conversation_id"], exc)
            return None, exc

            


if __name__ == '__main__':
    pass





