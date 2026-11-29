"""修复承接领域服务：督办单与生态修复之间可追溯的承接回执。

设计要点
--------
- 承接关系是独立台账（store.HANDOVER_TABLE），不属于18个通用业务模块，
  因此不继承 BaseModuleService、不注册进 SERVICES。
- 一笔督办的本次提请最多只有一份处于可接手状态（待承接/已承接）的回执；
  重复提请走幂等逻辑，直接返回已有回执或给出可继续办理的原因。
- 受理（确认修复承接）时自动生成/挂接生态修复项目，治理队凭回执安排开工。
- 撤回时把实际撤回结论同步回督办单，工作人员据此判断是否需要另发提请。
- 历史已完成的修复保留当时的督办范围与承接编号，可随时追溯。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import HANDOVER_TABLE, store

# 可接手状态：待承接（等待治理队受理）或已承接（治理队已受理）。
OPEN_STATUSES = ("待承接", "已承接")
# 终态。
CLOSED_STATUSES = ("已撤回",)
ALL_STATUSES = ("待承接", "已承接", "已撤回")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_id() -> int:
    rows = store.rows(HANDOVER_TABLE)
    return max((int(r.get("id", 0)) for r in rows), default=0) + 1


def list_handovers() -> list[dict[str, Any]]:
    """返回全部承接回执（台账/追溯用），按编号倒序。"""
    return sorted(store.rows(HANDOVER_TABLE), key=lambda r: int(r.get("id", 0)), reverse=True)


def find_handover(handover_id: int) -> dict[str, Any] | None:
    for row in store.rows(HANDOVER_TABLE):
        if int(row.get("id", 0)) == handover_id:
            return row
    return None


def active_handover_for_order(rectify_id: int) -> dict[str, Any] | None:
    """返回督办单当前处于可接手状态的承接回执；不存在返回 None。"""
    for row in store.rows(HANDOVER_TABLE):
        if int(row.get("rectify_order_id", 0)) == rectify_id and row.get("status") in OPEN_STATUSES:
            return row
    return None


def handovers_for_order(rectify_id: int) -> list[dict[str, Any]]:
    """返回某张督办单的全部承接回执（含历史撤回记录）。"""
    return [
        row for row in store.rows(HANDOVER_TABLE)
        if int(row.get("rectify_order_id", 0)) == rectify_id
    ]


def handover_for_restore(restore_id: int) -> dict[str, Any] | None:
    """返回生态修复项目当前挂接的承接回执。"""
    for row in store.rows(HANDOVER_TABLE):
        if int(row.get("eco_restore_id") or 0) == restore_id:
            return row
    return None


def _scope_of(order: dict[str, Any]) -> str:
    """督办范围：优先取显式范围字段，回退到污染问题描述。"""
    return str(order.get("_scope") or order.get("污染问题") or "")


def create_or_get_handover(rectify_id: int) -> tuple[dict[str, Any] | None, str, bool]:
    """发起（或恢复）一笔修复承接提请，幂等。

    返回 ``(回执, 说明, 是否新建)``。
    - 已有可接手回执：原样返回，前端刷新/重进后仍能继续办理，不会重复建单。
    - 上次提请已撤回：允许重新提请，生成一份新的可接手回执。
    - 督办单不存在：回执为 None。
    """
    order = store.find("rectify_order", rectify_id)
    if order is None:
        return None, f"督办单 {rectify_id} 不存在，无法发起修复承接", False

    existing = active_handover_for_order(rectify_id)
    if existing is not None:
        return existing, f"承接回执{existing['承接编号']}已存在（{existing['status']}），可继续办理，无需重复提请", False

    handover_id = _next_id()
    handover_no = f"HAND-{handover_id:04d}"
    handover = {
        "id": handover_id,
        "承接编号": handover_no,
        "rectify_order_id": rectify_id,
        "eco_restore_id": None,
        "status": "待承接",
        "pending": True,
        "abnormal": False,
        "督办编号": order.get("登记编号", f"RECT-{rectify_id:04d}"),
        "修复编号": "",
        "督办范围": _scope_of(order),
        "受理单位": order.get("责任单位", "待指派治理队"),
        "提请时间": _now(),
        "承接时间": "",
        "撤回时间": "",
        "撤回结论": "",
        "负责人": order.get("负责人", ""),
        "备注说明": f"由督办单{order.get('登记编号', rectify_id)}提请修复承接，等待治理队受理",
    }
    store.rows(HANDOVER_TABLE).append(handover)

    # 把当前可接手承接指针同步回督办单，便于列表/详情直接读取。
    order["_active_handover_id"] = handover_id
    order["_active_handover_no"] = handover_no
    order["_handover_status"] = "待承接"
    return handover, f"已生成承接回执{handover_no}，等待修复页受理", True


def accept_handover(handover_id: int) -> tuple[dict[str, Any] | None, str]:
    """治理队在修复页确认承接（受理回执），幂等并自动挂接修复项目。"""
    handover = find_handover(handover_id)
    if handover is None:
        return None, f"承接回执 {handover_id} 不存在"
    if handover["status"] == "已承接":
        return handover, f"承接回执{handover['承接编号']}已受理，无需重复受理"
    if handover["status"] == "已撤回":
        return None, f"承接回执{handover['承接编号']}已撤回，不能再受理，请重新发起提请"

    rectify_id = int(handover["rectify_order_id"])
    order = store.find("rectify_order", rectify_id)

    restore = None
    restore_id = handover.get("eco_restore_id")
    if restore_id:
        restore = store.find("eco_restore", int(restore_id))
    if restore is None:
        # 受理时为本次提请生成配套生态修复项目（一笔可接手回执对应一个项目）。
        restore_rows = store.rows("eco_restore")
        restore_id = max((int(r.get("id", 0)) for r in restore_rows), default=0) + 1
        scope = handover.get("督办范围") or (order.get("污染问题") if order else "")
        restore = {
            "id": restore_id,
            "status": "草稿",
            "pending": True,
            "abnormal": False,
            "修复水域": str(scope or "")[:20],
            "修复方案": f"依据承接回执{handover['承接编号']}制定的植被恢复与生态修复方案",
            "植被恢复": "沉水+挺水植物复合群落、河岸带植被重建",
            "投放物种": "本地鱼虾苗增殖放流",
            "登记编号": f"ECO_-{restore_id:04d}",
            "负责人": handover.get("负责人", order.get("负责人", "") if order else ""),
            "生效版本": "v1.0",
            "备注说明": f"由承接回执{handover['承接编号']}（督办{handover.get('督办编号')}）受理生成",
            "_source_rectify_id": rectify_id,
            "_handover_id": handover_id,
        }
        restore_rows.append(restore)

    handover["status"] = "已承接"
    handover["pending"] = False
    handover["承接时间"] = handover.get("承接时间") or _now()
    handover["eco_restore_id"] = restore["id"]
    handover["修复编号"] = restore.get("登记编号", "")

    if order is not None:
        order["_active_handover_id"] = handover_id
        order["_active_handover_no"] = handover["承接编号"]
        order["_handover_status"] = "已承接"

    return handover, f"承接回执{handover['承接编号']}已受理，修复项目{restore['登记编号']}可凭回执安排开工"


def withdraw_handover(
    handover_id: int,
    reason: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """撤回承接，并把实际撤回结论同步回督办单与配套修复项目。"""
    handover = find_handover(handover_id)
    if handover is None:
        return None, f"承接回执 {handover_id} 不存在"
    if handover["status"] == "已撤回":
        return handover, f"承接回执{handover['承接编号']}已撤回，无需重复操作"

    conclusion = reason.strip() or "治理范围与相邻督办重叠，撤回本次修复承接"
    handover["status"] = "已撤回"
    handover["pending"] = False
    handover["abnormal"] = True
    handover["撤回时间"] = _now()
    handover["撤回结论"] = conclusion

    rectify_id = int(handover["rectify_order_id"])
    order = store.find("rectify_order", rectify_id)
    if order is not None:
        # 同步撤回结论回督办：工作人员据此判断下一步是否需要另发提请。
        order["_handover_status"] = "已撤回"
        order["_last_handover_id"] = handover_id
        order["_last_handover_no"] = handover["承接编号"]
        order["_withdraw_conclusion"] = conclusion
        order["_withdraw_time"] = handover["撤回时间"]
        order.pop("_active_handover_id", None)
        order.pop("_active_handover_no", None)

    # 受理时自动生成、尚未启动（仍为草稿）的配套项目一并撤回，避免误开工；
    # 已启动（已确认）的项目保留，回执仍记录其承接历史。
    restore_id = handover.get("eco_restore_id")
    restore = store.find("eco_restore", int(restore_id)) if restore_id else None
    restore_note = ""
    if restore is not None and restore.get("status") == "草稿":
        restore["status"] = "已撤回"
        restore["pending"] = False
        restore["abnormal"] = True
        restore_note = f"，配套草稿修复项目{restore.get('登记编号')}已同步撤回"
    elif restore is not None:
        restore_note = f"，修复项目{restore.get('登记编号')}已启动，保留项目并记录撤回结论"

    return handover, f"承接回执{handover['承接编号']}已撤回，结论已同步至督办{handover.get('督办编号')}{restore_note}"


def restore_startability(restore_id: int) -> dict[str, Any]:
    """判断修复项目当前可否开工，并给出可继续办理的原因。"""
    restore = store.find("eco_restore", restore_id)
    if restore is None:
        return {"restore_id": restore_id, "can_start": False, "reason": f"修复项目 {restore_id} 不存在"}

    handover = handover_for_restore(restore_id)
    if handover is None:
        # 未纳入承接管理的历史项目：沿用原流程可启动。
        return {
            "restore_id": restore_id,
            "can_start": True,
            "reason": "该项目为承接机制建立前的历史项目，无承接回执，沿用原流程可开工",
            "handover": None,
        }

    status = handover.get("status")
    if status == "已承接":
        return {
            "restore_id": restore_id,
            "can_start": True,
            "reason": f"承接回执{handover['承接编号']}已受理，可凭回执安排开工",
            "handover": handover,
        }
    if status == "待承接":
        return {
            "restore_id": restore_id,
            "can_start": False,
            "reason": f"承接回执{handover['承接编号']}尚待治理队受理，受理后方可开工",
            "handover": handover,
        }
    # 已撤回
    return {
        "restore_id": restore_id,
        "can_start": False,
        "reason": (
            f"承接回执{handover['承接编号']}已撤回（{handover.get('撤回结论', '')}），"
            "原项目不得开工，需由督办另发提请后重新承接"
        ),
        "handover": handover,
    }
