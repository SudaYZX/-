from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from sqlalchemy import select,func, text

from src.app.models.models import Message,Conversation,ConversationTurn,ConversationRating,Handoff
from src.app.models.enums import MessageRole,ConversationMode,TurnStatus,HandoffStatus
from src.app.schemas import ChatMessageRequest
from src.app.services import tasks
from src.app.services.admin import AdminService
from src.app.services.realtime import RealTimeService
from src.common.settings.settings import get_settings
from src.common.utils import get_utcnow, get_uid


class ChatService:
    def __init__(self,session:AsyncSession):
        self._session = session
        self._settings = get_settings()
        self._realtime_service = RealTimeService(session)
        self._admin_service = AdminService(session)


    async def get_chat_history(self, user_id: str, conversation_id: str | None = None,
                               limit: int = 120) -> dict[str, Any]:
        """
        职责: 返回会话列表 + 指定会话的消息（分页）

        旧实现一次捞出该用户所有会话的全部消息，会话一多就是全表扫描加一个巨型
        JSON。现在只取当前会话最近 ``limit`` 条，会话列表单独返回标题与活跃时间。
        """
        # 1. 确保存在活跃会话（懒加载创建），并落库
        active_conversation = await self._get_or_create_conversation(user_id)
        await self._session.commit()

        # 2. 会话列表（最多 50 条）
        conversations = list((await self._session.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.last_active_at.desc())
            .limit(50)
        )).all())

        # 3. 校验要查看的会话归属
        target_id = conversation_id or active_conversation.id
        if not any(item.id == target_id for item in conversations):
            raise HTTPException(404, "会话不存在")

        # 4. 倒序取 limit+1 条，多出来的一条说明还有更早的历史
        rows = list((await self._session.scalars(
            select(Message)
            .where(Message.conversation_id == target_id)
            .order_by(Message.id.desc())
            .limit(limit + 1)
        )).all())
        has_more = len(rows) > limit
        rows = list(reversed(rows[:limit]))

        # 5. 会话标题取自每条会话的第一条用户消息
        titles = await self._conversation_titles([item.id for item in conversations])

        # 6. 当前激活的办理任务、排队位次、满意度评价
        _, task_state = await tasks.load_state(self._session, active_conversation.id)
        rating = await self._session.scalar(
            select(ConversationRating).where(ConversationRating.conversation_id == target_id))

        return {
            "conversation_id": active_conversation.id,
            "viewing_conversation_id": target_id,
            "conversation_mode": active_conversation.mode,
            "conversations": [
                {
                    "id": item.id,
                    "startedAt": item.started_at,
                    "lastActiveAt": item.last_active_at,
                    "mode": item.mode,
                    "title": titles.get(item.id) or "新会话",
                    "active": item.id == active_conversation.id,
                }
                for item in conversations
            ],
            "messages": [
                {
                    "id": record.id,
                    "message_id": record.message_id,
                    "created_at": record.created_at,
                    "conversation_id": record.conversation_id,
                    "role": record.role,
                    "content": record.content,
                }
                for record in rows
            ],
            "has_more": has_more,
            "active_task": task_state["active"],
            "suspended_tasks": task_state["suspended"],
            "queue": await self.queue_info(active_conversation.id),
            "rating": {"score": rating.score, "comment": rating.comment} if rating else None,
        }

    async def current_queue(self, user_id: str) -> dict[str, Any]:
        """当前用户的排队情况，供学员端轮询展示位次。"""
        conversation = await self._get_or_create_conversation(user_id)
        await self._session.commit()
        return await self.queue_info(conversation.id) or {}

    async def _conversation_titles(self, ids: list[str]) -> dict[str, str]:
        """批量取每个会话的第一条用户消息作为标题。"""
        if not ids:
            return {}
        result = await self._session.execute(
            text("""
                SELECT DISTINCT ON (conversation_id) conversation_id, content
                FROM messages
                WHERE conversation_id = ANY(:ids) AND role = 'USER'
                ORDER BY conversation_id, id
            """),
            {"ids": ids},
        )
        titles: dict[str, str] = {}
        for row in result:
            content = row.content or {}
            raw = content.get("text") or content.get("label") or ""
            titles[row.conversation_id] = str(raw).replace("\n", " ").strip()[:40] or "新会话"
        return titles

    async def queue_info(self, conversation_id: str) -> dict[str, Any] | None:
        """当前会话在人工队列中的位次；不在排队则返回 None。"""
        handoff = await self._session.scalar(select(Handoff).where(
            Handoff.conversation_id == conversation_id,
            Handoff.status == HandoffStatus.WAITING))
        if handoff is None:
            return None
        ahead = await self._session.scalar(select(func.count(Handoff.id)).where(
            Handoff.status == HandoffStatus.WAITING,
            Handoff.created_at < handoff.created_at))
        waiting = await self._session.scalar(select(func.count(Handoff.id)).where(
            Handoff.status == HandoffStatus.WAITING))
        return {
            "position": int(ahead or 0) + 1,
            "waiting": int(waiting or 0),
            "since": handoff.created_at.isoformat() if handoff.created_at else None,
        }

    async def rate_conversation(self, user_id: str, conversation_id: str,
                                score: int, comment: str | None) -> dict[str, Any]:
        """学员对会话评分（1-5），同一会话重复提交视为修改。"""
        conversation = await self._session.scalar(select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id))
        if conversation is None:
            raise HTTPException(404, "会话不存在")

        rating = await self._session.scalar(select(ConversationRating).where(
            ConversationRating.conversation_id == conversation_id))
        if rating is None:
            rating = ConversationRating(
                conversation_id=conversation_id, user_id=user_id, score=score, comment=comment)
            self._session.add(rating)
        else:
            rating.score = score
            rating.comment = comment
        await self._session.commit()
        return {"score": rating.score, "comment": rating.comment}


    async def process_chat_message(self,payload: ChatMessageRequest,user_id: str):
        """
        职责：真正处理对话。对数据库做[写]。 三张表的初始化
        :param payload:
        :param user_id:
        :return:
        """

        # 1. 重复消息去重[重试同一条消息：message_id是一样的]
        # 1.1 构建查询消息的SQL语句
        stmt = select(Message).where(Message.message_id == payload.message_id)

        # 1.2 执行SQL语句
        message = await self._session.scalar(stmt)

        if message:
            return

        # 2. 确保存在活跃会话
        conversation = await self._get_or_create_conversation(user_id)

        if payload.conversation_id is not None and conversation.id != payload.conversation_id:
            raise HTTPException(409, "当前会话已切换，请刷新后重新发送")
        # 3. 构建用户角色的消息对象，并且add到数据库中
        message = Message(
            message_id = payload.message_id,
            conversation_id = conversation.id,
            role = MessageRole.USER,
            message_type = payload.type,
            content = payload.content,
        )

        self._session.add(message)   # 没刷盘,先不提交,之后统一提交
        conversation.last_active_at = get_utcnow()  #将会话的最后活跃时间设置为当前消息添加的时间

        # 4.获取当前会话mode,进行分流
        if conversation.mode == ConversationMode.AI:
            # AI_Worker处理的：交给AI 智能体处理（调用AI-Service接口，结果在获取到，判断是否插话，如果插话，修改轮次状态。如果没插话，存储结果）
            row, state = await tasks.load_state(self._session, conversation.id)
            reply = tasks.transition(state, payload.content)
            if reply is None:
                if row and row.state != state:
                    tasks.store_state(self._session, conversation.id, row, state)
                await self._create_turn(conversation.id)
            else:
                tasks.store_state(self._session, conversation.id, row, state)
                await self._session.flush()
                self.save_ai_reply(conversation, reply)

        else:
            # 会话模式要不是QUEUED[等待人工客服]/HUMAN【人工客服服务中】
            # 交给人工客服处理---链路很长(点击看工单、接入工单、回复工单、结束工单)
            # 发送一个能够让前端调用查询工单项的接口信号。（为了后续真正处理工单的条件）ws
            self._realtime_service.add_events(message,conversation,notify_staff=True)

        # 5.统一提交
        await self._session.commit()


    async def _get_or_create_conversation(self, user_id) -> Conversation:
        """
        职责： 返回一个活跃的会话对象
        :param user_id:
        :return:
        """
        await self._session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:uid, 0))"), {"uid": user_id})
        # 1. 查询当前用户活跃会话
        # 1.1 构建查询当前用户活跃会话的SQL语句
        stmt = select(Conversation).where(
            Conversation.user_id == user_id,
            Conversation.mode != ConversationMode.CLOSED
        ).with_for_update()

        # 1.2 执行SQL语句
        conversation = await self._session.scalar(stmt)  # Conversation对象 or None对象

        # 2. 懒加载,如果不存在有效的会话,将会话关闭,之后创建新会话;如果存在直接返回
        if conversation:
            timeout = timedelta(minutes=self._settings.conversation_idle_timeout_minutes)
            if conversation.mode == ConversationMode.AI and get_utcnow() - conversation.last_active_at >= timeout:
                _, state = await tasks.load_state(self._session, conversation.id)
                if state["active"]:
                    return conversation
                conversation.mode = ConversationMode.CLOSED
                await self._session.flush()
            else:
                return conversation

        # 3. 创建一个活跃的会话对象
        conversation = Conversation(id=get_uid("con"), user_id=user_id, mode=ConversationMode.AI)  # id:单独给一次值
        self._session.add(conversation)

        # 4. 返回活跃的会话
        return conversation


    async def switch_conversation(self, user_id: str, target_id: str | None):
        current = await self._get_or_create_conversation(user_id)
        if current.id == target_id:
            return {"conversation_id": current.id}
        pending = await self._session.scalar(select(ConversationTurn.id).where(
            ConversationTurn.conversation_id == current.id,
            ConversationTurn.status.in_([TurnStatus.COLLECTING, TurnStatus.RUNNING])).limit(1))
        _, state = await tasks.load_state(self._session, current.id)
        if current.mode != ConversationMode.AI or pending or (state["active"] or {}).get("submission"):
            raise HTTPException(409, "请在当前回复、人工接待或业务确认结束后切换会话")
        if target_id:
            target = await self._session.scalar(select(Conversation).where(
                Conversation.id == target_id, Conversation.user_id == user_id).with_for_update())
            if target is None:
                raise HTTPException(404, "会话不存在")
        else:
            target = Conversation(id=get_uid("con"), user_id=user_id)
        current.mode = ConversationMode.CLOSED
        await self._session.flush()
        target.mode = ConversationMode.AI
        target.last_active_at = get_utcnow()
        self._session.add(target)
        await self._session.commit()
        return {"conversation_id": target.id}

    async def _create_turn(self, conversation_id: str) -> ConversationTurn:
        """
        职责：创建COLLECTING待收集状态的轮次
        :param conversation_id:
        :return:
        """
        # 1. 查询待收集状态的轮次
        # 1.1 定义SQL语句
        stmt = select(ConversationTurn).where(
            ConversationTurn.conversation_id == conversation_id,
            ConversationTurn.status == TurnStatus.COLLECTING
        )
        # 2. 查询轮次
        turn = await  self._session.scalar(stmt)

        # 3. 创建新收集状态的轮次
        if turn is None:
            turn = ConversationTurn(conversation_id=conversation_id, status=TurnStatus.COLLECTING,
                                    collect_until=get_utcnow() + timedelta(milliseconds=self._settings.message_merge_delay_ms))
            self._session.add(turn)

        # 4. 返回收集状态的轮次
        return turn



    # ============================================处理轮次的方法逻辑=============================================

    async def claim_turn_build_payload(self) -> tuple[ConversationTurn , dict[str,Any],str] | None:
        """
        职责： 领取满足条件的轮次以及构建调用AI Service服务的请求载荷数据payload
        :return:
        ConversationTurn: 轮次表对象
        dict[str,Any]: 构建出来的要交给AI Service的字典数据payload
        str: 当前用户id
        """
        # 1. 领取满足条件的轮次(条件一：轮次的状态是COLLECTING && 条件二：轮次的收集时间到期)
        # 1.1 构建领取满足轮次的SQL
        # SKIP LOCKED 保证多副本部署时同一轮次只会被一个 Worker 领走，
        # 否则两个进程会同时读到同一行、各自调一次大模型，造成重复回复和双倍 token。
        stmt = (select(ConversationTurn).where(
            ConversationTurn.status == TurnStatus.COLLECTING,
            ConversationTurn.collect_until <= get_utcnow()
        ).order_by(ConversationTurn.created_at)
                .limit(1)
                .with_for_update(skip_locked=True))

        # 1.2 执行SQL语句  因为是按时间升序排列,所以拿一条,就是拿最早创建出来的那一条
        claimed_turn = await self._session.scalar(stmt)

        # 1.3 如果没有拿到轮次表信息说明,没有要处理的轮次
        if claimed_turn is None:
            return None

        # 2 查询当前轮次对应的会话对象
        conversation = await self._session.scalar(
            select(Conversation).where(Conversation.id == claimed_turn.conversation_id).with_for_update()
        )

        # 3 修改领取到的轮次的信息
        # 3.1 修改轮次状态
        claimed_turn.status = TurnStatus.RUNNING
        # 3.2 修改添加轮次的重试次数
        claimed_turn.attempts += 1
        # 3.3 修改轮次的快照消息ID ( 快照消息用于定位本次轮次消息的下限,以及判断用户是否插话 )
        claimed_turn.snapshot_message_id = await self._get_latest_user_message_id(str(conversation.id))

        # 4 构建AI Service请求需要的载荷数据payload
        payload : dict[str,Any] = await self.build_request_payload(claimed_turn)

        if not payload["message"]:
            claimed_turn.status = TurnStatus.SUPERSEDED
            await self._session.commit()
            return None

        # 5 内部单独提交 todo 后续解释
        await self._session.commit()

        # 6 返回当前轮次表对象,以及后续要交给AI Service的payload,还有用户id
        return claimed_turn, payload, str(conversation.user_id)


    async def _get_latest_user_message_id(self, conversation_id : str) -> int:
        """
        职责：获取消息表中当前轮次对应的会话下最新用户角色的消息ID
        :param conversation_id:
        :return:
        """
        #查询并返回消息属于该会话id的消息,角色为用户的最大的消息ID
        stmt = select(func.max(Message.id)).where(
            Message.conversation_id == conversation_id,
            Message.role == MessageRole.USER,
        )
        return await self._session.scalar(stmt)


    async def build_request_payload(self, claimed_turn : ConversationTurn) -> dict[str: Any]:
        """
        职责：构建AI Service请求的载荷数据
        :param claimed_turn:
        :return:
        {
         "conversation_id":"", 会话id
         "message":[],该轮次消息,可能为多条
         "history":[],历史消息,拿最近的30条
        }
        """
        # 1. 查询当前轮次的消息（消息归属轮次，在真正调用ai-service请求的时候，才确定）

        # 1.1 确定当前轮次的上限,(快照消息id为下限,拿取两者之间的全部消息作为本轮次消息)
        # 1.1.1 在会话中拿取最近一次非用户会话的ID,作为上限(首次会话没有非用户消息,没找到就返回0)
        stmt = select(func.max(Message.id)).where(
            Message.conversation_id == claimed_turn.conversation_id,
            Message.role != MessageRole.USER,
        )
        latest_no_user_message_id = await self._session.scalar(stmt) or 0

        # 1.2 拿取快照消息,作为下限
        latest_user_message_id = claimed_turn.snapshot_message_id

        # 1.3 查询构建当前轮次的轮次消息
        turn_stmt = select(Message).where(
            Message.conversation_id == claimed_turn.conversation_id,
            Message.id > latest_no_user_message_id,
            Message.id <= latest_user_message_id,
        ).order_by(Message.id)
        turn_messages = (await self._session.scalars(turn_stmt)).all()

        # 2 查询历史消息作为上下文输入(消息id小于等于最后非用户消息id)
        history_stmt = select(Message).where(
            Message.conversation_id == claimed_turn.conversation_id,
            Message.id <= latest_no_user_message_id,
        ).order_by(Message.id.desc()).limit(30)  # 因为要拿最近的30条消息,所以用倒序排列取前30条,之后真正查找的时候再将列表反转

        history_messages = reversed((await self._session.scalars(history_stmt)).all())

        # 3. 返回请求载荷的数据
        return {
            "conversation_id": claimed_turn.conversation_id,
            "message": [
                {
                    "content": turn_message.content,
                    "type": turn_message.message_type
                }
                for turn_message in turn_messages
            ],
            "history": [
                {
                    "content": history_message.content,
                    "type": history_message.message_type,
                    "role": history_message.role
                }
                for history_message in history_messages
            ]
        }

    async def finish_turn(self,
                          claimed_turn : ConversationTurn,
                          ai_result: dict[str, Any] | None,
                          error: Exception | None
                          ):
        """
        职责：结算轮次
        1. 修改轮次状态(COMPLETED/SUPERSEDED/FAILED)--终态
        2. 判断用户是否插话，如果插话，不会存储AI Service结果
        3. 如果没有插话，需要保存AI Service结果
        4. AI Service是否调用成功，如果没有成功，需要重试，重试次数达到，主动触发转接人工.
        :param claimed_turn:
        :param ai_result:
        :param error:
        :return:
        """

        # 1 先根据轮次的会话id查询拿到对应的会话对象
        conversation = await self._session.scalar(
            select(Conversation).where(Conversation.id == claimed_turn.conversation_id).with_for_update()
        )

        # 2 如果用户插话()
        if claimed_turn.snapshot_message_id != await self._get_latest_user_message_id(str(conversation.id)):
            # a) 修改当前轮次的状态为终态SUPERSEDED(修改轮次状态为过期，改轮次对应的消息，后续依然能够被新轮次拿走，之前任务没有丢)
            claimed_turn.status = TurnStatus.SUPERSEDED
            # b) 提交
            await self._session.commit()
            # c) 返回结束
            return

        # 3 如果本次调用AI Service失败 (error不为空,没有ai_result)
        if error is not None:
            # a) 重试该轮次重试次数耗尽
            if claimed_turn.attempts >= self._settings.ai_worker_max_attempts:
                # 修改轮次终态
                claimed_turn.status = TurnStatus.FAILED
                # 服务失效转人工
                self._admin_service.create_handoffs(conversation,
                                                    summary="AI 服务多次调用异常，系统自动降级转接人工客服")

                # 修改当前会话模式为队列模型等待客服接应(不改变会话)
                conversation.mode = ConversationMode.QUEUED
                self.save_ai_reply(conversation, {"text": "当前智能助手正忙，已自动为您转接人工客服处理，请稍候。"})
            # b) 重试次数未耗尽,继续重试
            else:
                # 将本轮次状态从RUNNING再次转换成COLLECTING,进行重试
                claimed_turn.status = TurnStatus.COLLECTING
                claimed_turn.collect_until = get_utcnow() + timedelta(
                    seconds=self._settings.ai_worker_retry_delay_seconds) # 将收集时间延长当前时间+2秒,防止过快无效尝试

            # c) 统一提交
            await self._session.commit()
            # d) 返回结束
            return

        claimed_turn.status = TurnStatus.COMPLETED
        # 4 处理AI Service返回的ai_rsult (ai回复,转人工请求)
        # 4.1 转人工请求
        if ai_result['reply_type'] == "REQUEST_HANDOFF":
            # 初始化创建人工工单
            self._admin_service.create_handoffs(conversation,summary=ai_result['summary'])
            # 修改会话模式为等待队列模式,等待人工官方接管
            conversation.mode = ConversationMode.QUEUED

        # 4.2 正常ai回复
        # a) ai回复要添加存储到Messages表当中去
        # b) ai回复要添加到实时事件RealtimeEvent表,推送到前端页面当中去
        '''
        推送到前端有不同对象,user(用户)和staff(客服)
        user主要是ai会话和右上角会话模式标识(AI,QUEUED,HUMAN)
        staff主要是工单信息
        '''
        row, state = await tasks.load_state(self._session, conversation.id)
        if state["active"] and ai_result.get("reply_type") != "CLARIFY":
            state["active"].pop("query_pending", None)
            tasks.store_state(self._session, conversation.id, row, state)
        if state["active"] and ai_result.get("reply_type") == "ANSWER":
            ai_result = dict(ai_result)
            ai_result["text"] += "\n您还有未完成的" + tasks.NAMES[state["active"]["kind"]] + "，回复“继续办理”可恢复。"
        self.save_ai_reply(conversation, ai_result)

        # 统一提交
        await self._session.commit()



    def save_ai_reply(self,
                      conversation: Conversation,
                      ai_result: dict[str, Any], *, message_id: str | None = None
                      ):
        """
        职责：保存AI 回复，推送AI 回复
        如果是业务回答内容，推送给用户端即可，目的为了让用户看到业务结果。右上角徽章不用变
        如果是转人工请求，既要推送给用户端【内容区域看到转人工请求成功/右上角区域看到徽章变化】，还要推送给客服端【让客服前端调用刷新handoffs列表接口，查询出来用户的工单项】
        :param conversation:
        :param ai_result:
        :return:
        """
        message = Message(
            message_id = message_id or get_uid('msg'),
            conversation_id=conversation.id,
            role=MessageRole.AI,
            message_type="text",
            content=ai_result,
        )
        self._session.add(message)

        # 2 修改会话的激活时间
        conversation.last_active_at = get_utcnow()

        # 3 保存ai回复到实时事件表realtime_events表
        self._realtime_service.add_events(message, conversation,
                                          notify_user=True,
                                          notify_staff=conversation.mode == ConversationMode.QUEUED)








