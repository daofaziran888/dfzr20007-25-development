"""督办整改领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

撤回督办时，若该督办仍有处于可接手状态的修复承接回执，会连带撤回并把结论
同步到承接台账，保证督办与修复两侧的撤回结论一致、可追溯。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RectifyOrderService(BaseModuleService):
    MODULE = "rectify_order"
    ENTITY = "督办单"
    OPERATION_TERM = "下达督办"
    LIST_FIELDS = ["污染问题", "责任单位", "整改期限", "执法依据", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["污染问题", "责任单位", "整改期限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"下达督办": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        if action == "撤回记录":
            from app.services import restore_handover

            active = restore_handover.active_handover_for_order(entry_id)
            if active is not None:
                _, handover_message = restore_handover.withdraw_handover(
                    int(active["id"]),
                    reason=f"督办单{entry.get('登记编号', entry_id)}撤回，连带撤回修复承接",
                )
                message = f"{message}；{handover_message}"
        return entry, message
