"""生态修复领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

启动项目前必须通过修复承接回执校验：只有处于「已承接」的回执对应的项目才能开工，
保证治理队凭承接回执安排开工，撤回后的项目不会被误启动。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EcoRestoreService(BaseModuleService):
    MODULE = "eco_restore"
    ENTITY = "修复项目"
    OPERATION_TERM = "启动项目"
    LIST_FIELDS = ["修复水域", "修复方案", "植被恢复", "投放物种", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["修复水域", "修复方案", "植被恢复"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"启动项目": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "启动项目":
            # 延迟导入，避免与承接服务在模块加载期产生循环依赖。
            from app.services import restore_handover

            decision = restore_handover.restore_startability(entry_id)
            if not decision.get("can_start"):
                return None, decision.get("reason", "当前承接状态不允许开工")
        return super().run_action(entry_id, action)
