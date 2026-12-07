from enum import StrEnum


class ConversationMode(StrEnum):
    """
    会话模式：一共四种
    """
    AI = "AI"            #显示当前为AI客服
    QUEUED = "QUEUED"    #显示正在等待人工客服
    HUMAN = "HUMAN"      #显示当前为人工客服
    CLOSED = "CLOSED"    #表示当前会话已关闭（超过30分钟未活跃）



class MessageRole(StrEnum):
    """
    消息角色：3种
    """
    USER = "USER"    #用户的消息
    AI = "AI"        #AI的消息
    HUMAN = "HUMAN"  #客服的消息



class TurnStatus(StrEnum):
    """
    轮次状态：5种
    调用/messages接口，让AI客服处理时，不会让AI在这一次处理完再返回结果
    而是将将AI要回答的问题放进一个轮次表里面，接口调用完直接返回，AI在后台
    进行处理
    """
    COLLECTING = "COLLECTING"   # 初始态(收集用户问题状态)
    RUNNING = "RUNNING"         # 中间态(AI推理阶段)
    COMPLETED = "COMPLETED"     # 最终态(在推理期间，用户未插话)
    SUPERSEDED = "SUPERSEDED"   # 最终态(在推理期间，用户插话打断AI推理)
    FAILED = "FAILED"           # 最终态(AI-Service达到最大的重试次数)



class HandoffStatus(StrEnum):
    """
    工单状态
    """

    WAITING = "WAITING"
    ACTIVE = "ACTIVE"
    RESOLVE = "RESOLVE"



