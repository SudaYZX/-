from typing import List, Any
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from src.app.models.enums import HandoffStatus, ConversationMode, MessageRole
from src.app.models.models import Conversation, ConversationRating, Handoff, Message
from src.app.schemas import ReplyRequest
from src.app.services.realtime import RealTimeService
from src.common.utils import get_uid, get_utcnow


class AdminService:
    def __init__(self, session: AsyncSession):
        self._session = session
        self._realtime_service = RealTimeService(session)

    def create_handoffs(self,
                        conversation: Conversation,
                        *,
                        summary: str
                        ):
        """
        职责：创建工单
        :param conversation: 当前哪个会话要进行人工回答,进行创建人工工单
        :param summary: 给客服看到的会话概述
        :return: 
        """

        # 实例化工单数据模型对象
        handoffs = Handoff(
            conversation_id=conversation.id,
            user_id=conversation.user_id,
            summary=summary,
            status=HandoffStatus.WAITING
        )

        # 保存添加到表中(只添加,外部调用create_handoffs统一提交)
        self._session.add(handoffs)

    async def get_handoffs(self) -> List[Handoff]:
        """
        查询所有出处于有效状态的工单列表
        """
        stmt = select(Handoff).where(
            Handoff.status.in_([HandoffStatus.WAITING, HandoffStatus.ACTIVE])
        )
        # 不加list类型为Sequence[Handoff],跟list性质差不多,list可以修改里面的值Sequence不能
        return list((await self._session.scalars(stmt)).all())

    async def get_handoffs_messages(self, handoff_id: str) -> dict[str, Any]:
        """
        查询指定工单对应的会话下所有的消息
        :param handoff_id:
        :return:
        """
        # 关联查询,工单和消息表都有会话id,将相同会话id的所有消息按时间顺序全部拿出来
        stmt = select(Message).join(Handoff, Handoff.conversation_id == Message.conversation_id).where(
            Handoff.id == handoff_id
        ).order_by(Message.created_at)

        # 要返回字典数据类型,先将数据全部查询出来
        messages = (await self._session.scalars(stmt)).all()

        return {"messages": messages}

    async def accept_handoff(self, handoff_id: str, staff_id: str):
        """
        客服staff_id接收工单handoff_id,并返回提示语给前端
        :param handoff_id:
        :param staff_id:
        :return:
        """
        # 1 根据工单ID查询工单信息和会话信息
        handoff, conversation = await self._get_handoff_conversation(handoff_id)

        # 2 判断工单是否已经被其他客服接走
        if handoff.status != HandoffStatus.WAITING:
            # 已经是活跃状态,说明已经被接走
            raise HTTPException(status_code=409, detail="该工单已经被接入，请勿重试抢单")



        # 3 修改工单状态以及会话模式
        # a) 先修改工单状态
        handoff.status = HandoffStatus.ACTIVE
        # b) 更新工单客服ID
        handoff.staff_id = staff_id
        # c) 修改用户端会话模式
        conversation.mode = ConversationMode.HUMAN

        # 4 调用保存人工的回复的函数方法
        self.save_human_reply(conversation, reply_text=f"客服 {staff_id} 已经接入工单，请问您有什么需要帮助的?")

        # 5 提交
        await self._session.commit()



    async def _get_handoff_conversation(self, handoff_id) -> tuple[Handoff, Conversation]:
        """
        职责：返回工单对象以及会话对象
        :param handoff_id:
        :return:
        """
        # 查询工单对象
        handoff = await self._session.scalar(
            select(Handoff).where(Handoff.id == handoff_id).with_for_update())  # 为防止并发冲突加上写锁

        if handoff is None:
            raise HTTPException(status_code=404, detail='接待记录不存在')

        # 查询会话对象
        conversation = await self._session.scalar(
            select(Conversation).where(Conversation.id == handoff.conversation_id).with_for_update()
        )

        return handoff, conversation

    def save_human_reply(self, conversation: Conversation, *, reply_text: str):
        """
        保存并推送要实时推送到前端用户页面的人工回复
        :param conversation:
        :param reply_text:
        :return:
        """
        message = Message(
            message_id=get_uid("human"),
            conversation_id=conversation.id,
            role=MessageRole.HUMAN,
            message_type="text",
            content={"text": reply_text}
        )

        self._session.add(message)

        # 会话每次添加一个消息就要更新最新的活跃时间
        conversation.last_active_at = get_utcnow()

        # 调用add_event方法将消息添加到实时事件表里面去(只推送到用户端里面去)
        self._realtime_service.add_events(message, conversation,notify_user=True)


    def require_active_owner(self, handoff: Handoff, staff_id: str):
        if handoff.status != HandoffStatus.ACTIVE or handoff.staff_id != staff_id:
            raise HTTPException(status_code=409, detail='只有当前接待人员可以操作此会话')

    async def reply_message(self, handoff_id: str, payload: ReplyRequest, staff_id: str):
        """
        客服发送的消息
        :param handoff_id:
        :param payload:
        :return:
        """
        # 查询工单对应的会话
        handoff, conversation = await self._get_handoff_conversation(handoff_id)
        self.require_active_owner(handoff, staff_id)

        # 保存请求体负载payload里面的客服回答到消息表和实时事件表里面
        self.save_human_reply(
            conversation=conversation,
            reply_text=payload.text
        )

        # 统一提交
        await self._session.commit()

    async def resolve_handoff(self,handoff_id:str, staff_id: str):
        """
        结束工单,修改工单状态,修改用户会话模式,并给出结束提示语到用户端
        :param handoff_id:
        :return:
        """
        # 先根据工单号查询对应工单和会话
        handoff, conversation = await self._get_handoff_conversation(handoff_id)

        # 修改工单状态为已完成状态
        self.require_active_owner(handoff, staff_id)
        handoff.status = HandoffStatus.RESOLVE

        # 修改会话模式为AI模式
        conversation.mode = ConversationMode.AI

        # 添加结束语到用户前端
        self.save_human_reply(conversation,reply_text=f"人工客服{handoff.staff_id}已经结束，稍后由AI 继续为你服务。")

        # 统一提交
        await self._session.commit()


    async def get_metric(self) -> dict[str, Any]:
        """
        职责：返回customer-service观测的指标项
        :return:
        """
        return {

            "conversations": await  self._get_count(Conversation.id),  # 会话总数（不会区分哪一种会话模式）
            "handoffs": await self._get_count(Handoff.id),  # 工单总数
            "queued": await self._get_count(Conversation.id, Conversation.mode == ConversationMode.QUEUED),
            # 查询会话模式是排队中的会话数
            "human": await self._get_count(Conversation.id, Conversation.mode == ConversationMode.HUMAN),
            # 查询会话模式是人工服务中的会话数
            "csat": await self._csat(),  # 学员满意度
            "resolved": await self._get_count(Handoff.id, Handoff.status == HandoffStatus.RESOLVE)
        }

    async def _csat(self) -> dict[str, Any]:
        """满意度统计：平均分、评价数、各分档分布。"""
        count, average = (await self._session.execute(
            select(func.count(ConversationRating.id), func.avg(ConversationRating.score))
        )).one()
        distribution = {
            str(score): int(number)
            for score, number in (await self._session.execute(
                select(ConversationRating.score, func.count(ConversationRating.id))
                .group_by(ConversationRating.score)
            )).all()
        }
        return {
            "count": int(count or 0),
            "average": round(float(average), 2) if average is not None else None,
            "distribution": distribution,
        }

    async def _get_count(self, col, *condition_expr1) -> int:
        """
        :param col:
        :param condition_expr1:
        :return:
        """
        return await self._session.scalar(select(func.count(col)).where(*condition_expr1))
