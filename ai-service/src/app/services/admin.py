"""知识库：切片、入库、检索。

这里刻意不引入向量库 —— 演示环境的文档量很小（几份 PDF），用「段落切片 + 中文
二元组打分」就能得到稳定召回，且不依赖任何外部服务。等文档量上去后，把
``search_kb`` 换成 pgvector 或全文检索即可，接口形状不变。

相对旧实现的三处改进：
1. 整份 PDF 不再作为一个 chunk，而是按段落切成 ~600 字的块并保留 80 字重叠；
2. 检索不再依赖写死的 6 个关键词，而是把 query 拆成中文 bigram 打分；
3. 同文件重复上传会覆盖旧切片，不会重复堆积。
"""

import re
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.models import AgentToolCall, AgentTrace, KnowledgeChunk
from src.infrastructure.db import async_session_factory

MAX_CHUNK_CHARS = 600
CHUNK_OVERLAP = 80
TOP_K = 3


def split_document(text: str, size: int = MAX_CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """把整篇文本切成若干带重叠的片段。"""
    normalized = re.sub(r"\n{2,}", "\n", text.replace("\r\n", "\n")).strip()
    if not normalized:
        return []

    blocks: list[str] = []
    buffer = ""
    for paragraph in (part.strip() for part in normalized.split("\n")):
        if not paragraph:
            continue
        if len(paragraph) > size:
            if buffer:
                blocks.append(buffer)
                buffer = ""
            blocks.extend(_split_long(paragraph, size))
            continue
        if len(buffer) + len(paragraph) + 1 > size:
            blocks.append(buffer)
            buffer = paragraph
        else:
            buffer = f"{buffer}\n{paragraph}" if buffer else paragraph
    if buffer:
        blocks.append(buffer)

    if overlap <= 0 or len(blocks) < 2:
        return blocks

    result = [blocks[0]]
    for previous, current in zip(blocks, blocks[1:]):
        result.append((previous[-overlap:] + "\n" + current).strip())
    return result


def _split_long(paragraph: str, size: int) -> list[str]:
    pieces: list[str] = []
    buffer = ""
    for sentence in re.split(r"(?<=[。！？；.!?;])", paragraph):
        if not sentence:
            continue
        if len(buffer) + len(sentence) > size and buffer:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer += sentence
    if buffer.strip():
        pieces.append(buffer)
    return pieces


def query_terms(query: str) -> list[str]:
    """把查询拆成中文二元组 + 英文/数字词。"""
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", query or "").strip()
    terms: list[str] = []
    for word in cleaned.split():
        if re.search(r"[\u4e00-\u9fff]", word):
            if len(word) <= 2:
                terms.append(word)
            else:
                terms.extend(word[index:index + 2] for index in range(len(word) - 1))
        elif len(word) >= 2:
            terms.append(word.lower())
    return list(dict.fromkeys(terms))


def score_chunk(content: str, terms: list[str]) -> float:
    """命中次数与命中词种类共同决定相关性。"""
    if not terms:
        return 0.0
    body = content.lower()
    hits = sum(body.count(term) for term in terms)
    if hits == 0:
        return 0.0
    kinds = sum(1 for term in terms if term in body)
    return hits * 0.5 + kinds


class AdminService:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def upload_knowledge(self, file_name: str, file_bytes: bytes) -> int:
        """解析 PDF、切片入库，返回切片数。同名文件重复上传会覆盖旧切片。"""
        reader = PdfReader(BytesIO(file_bytes))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        chunks = split_document(text)
        if not chunks:
            raise ValueError("这份 PDF 没有可提取的文字，可能是扫描件")

        await self._session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.file_name == file_name))
        for index, chunk in enumerate(chunks):
            self._session.add(KnowledgeChunk(file_name=file_name, chunk_index=index, content=chunk))
        await self._session.commit()
        return len(chunks)

    async def list_knowledge(self) -> list[dict[str, Any]]:
        """按文件聚合，返回每份文档的切片数与预览。"""
        rows = (await self._session.execute(
            select(
                KnowledgeChunk.file_name,
                func.count(KnowledgeChunk.id).label("chunks"),
                func.min(KnowledgeChunk.created_at).label("created_at"),
                func.min(KnowledgeChunk.content).label("preview"),
            ).group_by(KnowledgeChunk.file_name).order_by(func.min(KnowledgeChunk.created_at))
        )).all()
        return [
            {
                "file_name": row.file_name,
                "chunks": int(row.chunks),
                "created_at": row.created_at,
                "preview": (row.preview or "")[:200],
            }
            for row in rows
        ]

    async def get_metric(self) -> dict[str, Any]:
        return {
            "agent_runs": await self._scalar(func.count(AgentTrace.id)),
            "average_latency_ms": await self._scalar(func.avg(AgentTrace.latency_ms)),
            "input_tokens": await self._scalar(func.sum(AgentTrace.input_tokens)),
            "output_tokens": await self._scalar(func.sum(AgentTrace.output_tokens)),
        }

    async def _scalar(self, expr):
        return await self._session.scalar(select(expr))

    async def get_metric_runs(self) -> list[dict[str, Any]]:
        """最近 30 条 Agent 运行轨迹。"""
        stmt = select(AgentTrace).order_by(AgentTrace.created_at.desc()).limit(30)
        traces = list((await self._session.scalars(stmt)).all())
        return [
            {
                "id": trace.id,
                "conversation_id": trace.conversation_id,
                "state": ((trace.result or {}).get("reply_type")) or trace.status,
                "model_name": trace.model_name,
                "latency_ms": trace.latency_ms,
                "input_tokens": trace.input_tokens,
                "output_tokens": trace.output_tokens,
                "created_at": trace.created_at.isoformat() if trace.created_at else None,
            }
            for trace in traces
        ]

    async def get_traces_detail(self, trace_id: str) -> dict[str, Any]:
        trace = await self._session.get(AgentTrace, trace_id)
        if trace is None:
            raise LookupError("轨迹不存在")
        tool_calls = list(
            (await self._session.scalars(
                select(AgentToolCall).where(AgentToolCall.trace_id == trace_id)
            )).all()
        )
        return {
            "run": {
                "id": trace.id,
                "state": ((trace.result or {}).get("reply_type")) or trace.status,
                "prompt_version": trace.prompt_version,
                "outcome": trace.result,
                "input_tokens": trace.input_tokens,
                "output_tokens": trace.output_tokens,
                "latency_ms": trace.latency_ms,
            },
            "tool_calls": [
                {
                    "tool_call_id": call.tool_call_id,
                    "tool_name": call.tool_name,
                    "arguments": call.arguments,
                    "latency_ms": call.latency_ms,
                    "success": call.success,
                }
                for call in tool_calls
            ],
        }


async def search_kb(query: str) -> dict[str, Any]:
    """按 chunk 粒度检索知识库。"""
    terms = query_terms(query)
    async with async_session_factory() as session:
        chunks = list((await session.scalars(
            select(KnowledgeChunk).order_by(KnowledgeChunk.created_at.desc())
        )).all())

    scored = [(score_chunk(chunk.content, terms), chunk) for chunk in chunks]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda item: item[0], reverse=True)
    matches = [chunk for _, chunk in scored[:TOP_K]]

    # 库里只有一份文档时，即使没命中关键词也交给模型按原文核对。
    if not matches and len({chunk.file_name for chunk in chunks}) == 1:
        matches = chunks[:TOP_K]

    return {
        "success": bool(matches),
        "code": "OK" if matches else "NO_POLICY",
        "message": "请按原文回答并注明演示规则" if matches else "未找到相关政策资料",
        "data": [
            {"file_name": item.file_name, "content": item.content, "chunk_index": item.chunk_index}
            for item in matches
        ],
    }
