"""
检验格式，请求体传入参数或其他参数
"""
from pydantic import BaseModel

from typing import Any,Literal

class ChatMessageRequest(BaseModel):
    conversation_id: str | None = None
    message_id : str
    type : Literal['text', 'object']
    content : dict[str, Any]


class CurrentUser(BaseModel):
    user_id: str
    role : Literal['user', 'admin' , 'staff'] = 'user'

class ReplyRequest(BaseModel):
    text : str