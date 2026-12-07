"""管理端路由：知识库维护与 Agent 观测。"""

from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile

from src.app.dependencies import AdminDep, AdminServiceDep

router = APIRouter(prefix="/api/v1", tags=["管理端"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("/knowledge/upload", description="上传 PDF 知识文档（同名文件覆盖）")
async def upload_knowledge_endpoint(_: AdminDep,
                                    file: UploadFile,
                                    service: AdminServiceDep) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "只支持 PDF 文件")
    file_bytes = await file.read()
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "文件超过 20MB")
    try:
        chunks = await service.upload_knowledge(file.filename, file_bytes)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"file_name": file.filename, "chunks": chunks}


@router.get("/knowledge")
async def list_knowledge_endpoint(_: AdminDep,
                                  service: AdminServiceDep) -> list[dict[str, Any]]:
    return await service.list_knowledge()


@router.get("/admin/metrics")
async def get_metric_endpoint(_: AdminDep,
                              service: AdminServiceDep) -> dict[str, Any]:
    return await service.get_metric()


@router.get("/runs")
async def get_metric_runs_endpoint(_: AdminDep,
                                   service: AdminServiceDep) -> list[dict[str, Any]]:
    return await service.get_metric_runs()


@router.get("/runs/{trace_id}")
async def get_traces_detail_endpoint(
        trace_id: str,
        _: AdminDep,
        service: AdminServiceDep) -> dict[str, Any]:
    try:
        return await service.get_traces_detail(trace_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
