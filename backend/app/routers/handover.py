"""修复承接路由：督办单 → 承接回执 → 生态修复 的可追溯办理接口。

承接关系独立于通用资源路由（不是18个业务模块之一），单独成组注册。
所有写操作都由承接领域服务保证幂等：刷新或重新进入页面后重复办理不会产生
重复回执，只会返回已承接结果或可继续办理的原因。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import HandoverWithdrawPayload
from app.services import restore_handover as handover_service
from app.store import store

router = APIRouter(prefix="/api/restore-handover", tags=["修复承接"])


@router.get("")
def list_all() -> dict[str, Any]:
    """承接台账：返回全部承接回执（含已撤回、历史已完成），供追溯查询。"""
    items = handover_service.list_handovers()
    return {"items": items, "total": len(items)}


@router.get("/by-order/{rectify_id}")
def by_order(rectify_id: int) -> dict[str, Any]:
    """查询某张督办单的承接情况：当前可接手回执 + 全部历史回执。"""
    order = store.find("rectify_order", rectify_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"督办单{rectify_id}不存在")
    history = handover_service.handovers_for_order(rectify_id)
    active = handover_service.active_handover_for_order(rectify_id)
    return {
        "rectify_id": rectify_id,
        "rectify_no": order.get("登记编号"),
        "scope": order.get("_scope") or order.get("污染问题"),
        "active": active,
        "history": history,
        "withdraw_conclusion": order.get("_withdraw_conclusion"),
    }


@router.post("/request/{rectify_id}")
def request_handover(rectify_id: int) -> dict[str, Any]:
    """发起修复承接提请（幂等）：已存在可接手回执时直接返回，不重复建单。"""
    handover, message, created = handover_service.create_or_get_handover(rectify_id)
    if handover is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "created": created, "message": message, "entry": handover}


@router.post("/{handover_id}/accept")
def accept_handover(handover_id: int) -> dict[str, Any]:
    """治理队在修复页确认承接，受理后挂接生态修复项目并可安排开工。"""
    handover, message = handover_service.accept_handover(handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": handover is not None, "message": message, "entry": handover}


@router.post("/{handover_id}/withdraw")
def withdraw_handover(handover_id: int, payload: HandoverWithdrawPayload | None = None) -> dict[str, Any]:
    """撤回承接，撤回结论同步回督办单与配套修复项目。"""
    reason = payload.reason if payload else ""
    handover, message = handover_service.withdraw_handover(handover_id, reason)
    if handover is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": handover is not None, "message": message, "entry": handover}


@router.get("/restore-startability/{restore_id}")
def restore_startability(restore_id: int) -> dict[str, Any]:
    """查询修复项目当前可否开工及原因（供修复页刷新后判断）。"""
    return handover_service.restore_startability(restore_id)
