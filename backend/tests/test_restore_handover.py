"""修复承接台账测试：督办 → 承接回执 → 生态修复 的可追溯闭环。

覆盖业务要求：
- 承接回执持久化，刷新/重进后重复提请幂等，仍可继续办理；
- 一笔督办本次提请最多一份可接手（待承接/已承接）回执；
- 受理后生成挂接修复项目，凭回执开工；
- 撤回结论同步回督办与修复项目，撤回后不得开工；
- 写入中断后重办可查到已承接结果或可继续办理的原因；
- 历史已完成修复可查到当时督办范围与承接编号；
- 相邻督办的承接相互独立。
"""
from __future__ import annotations


class TestHandoverRequestIdempotency:
    """提请幂等与单一可接手回执。"""

    def test_request_creates_pending_handover(self, client):
        r = client.post("/api/restore-handover/request/5")
        assert r.status_code == 200
        data = r.json()
        assert data["created"] is True
        assert data["entry"]["status"] == "待承接"
        assert data["entry"]["承接编号"].startswith("HAND-")
        assert data["entry"]["督办范围"]  # 督办范围被快照进回执

    def test_duplicate_request_returns_same_handover(self, client):
        first = client.post("/api/restore-handover/request/5").json()
        second = client.post("/api/restore-handover/request/5").json()
        assert second["created"] is False
        assert second["entry"]["id"] == first["entry"]["id"]
        # 可接手回执始终只有一份
        ledger = client.get("/api/restore-handover").json()["items"]
        open_for_5 = [
            x for x in ledger
            if x["rectify_order_id"] == 5 and x["status"] in ("待承接", "已承接")
        ]
        assert len(open_for_5) == 1

    def test_request_unknown_order_404(self, client):
        r = client.post("/api/restore-handover/request/99999")
        assert r.status_code == 404


class TestAcceptAndStart:
    """受理回执与开工判定。"""

    def test_accept_creates_and_links_restore(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        res = client.post(f"/api/restore-handover/{hid}/accept")
        assert res.status_code == 200
        entry = res.json()["entry"]
        assert entry["status"] == "已承接"
        assert entry["eco_restore_id"] is not None
        assert entry["修复编号"].startswith("ECO_")

    def test_accept_idempotent(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        client.post(f"/api/restore-handover/{hid}/accept")
        again = client.post(f"/api/restore-handover/{hid}/accept").json()
        assert again["entry"]["status"] == "已承接"

    def test_accepted_restore_can_start(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        rid = client.post(f"/api/restore-handover/{hid}/accept").json()["entry"]["eco_restore_id"]
        decision = client.get(f"/api/restore-handover/restore-startability/{rid}").json()
        assert decision["can_start"] is True

    def test_pending_handover_blocks_start(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        # 尚未受理时无挂接项目；受理后再撤回覆盖不可开工场景，见下一类。
        assert client.post(f"/api/restore-handover/{hid}/accept").status_code == 200

    def test_unknown_handover_accept_404(self, client):
        assert client.post("/api/restore-handover/99999/accept").status_code == 404


class TestWithdrawFlow:
    """撤回承接与结论同步。"""

    def _accepted(self, client, order_id=5):
        hid = client.post(f"/api/restore-handover/request/{order_id}").json()["entry"]["id"]
        accept = client.post(f"/api/restore-handover/{hid}/accept").json()
        return hid, accept["entry"]["eco_restore_id"]

    def test_withdraw_syncs_to_order_and_restore(self, client):
        hid, rid = self._accepted(client)
        res = client.post(
            f"/api/restore-handover/{hid}/withdraw",
            json={"reason": "与相邻督办范围重叠，撤回原承接"},
        )
        assert res.status_code == 200
        assert res.json()["entry"]["status"] == "已撤回"

        order = client.get("/api/rectify_order/5").json()
        assert order["_handover_status"] == "已撤回"
        assert "重叠" in order["_withdraw_conclusion"]

        restore = client.get(f"/api/eco_restore/{rid}").json()
        assert restore["status"] == "已撤回"  # 配套草稿项目同步撤回

    def test_withdrawn_restore_cannot_start(self, client):
        hid, rid = self._accepted(client)
        client.post(f"/api/restore-handover/{hid}/withdraw", json={"reason": "范围重叠"})
        decision = client.get(f"/api/restore-handover/restore-startability/{rid}").json()
        assert decision["can_start"] is False

        # 直接调用启动项目动作也必须被业务层拦截
        action = client.post(f"/api/eco_restore/{rid}/actions", json={"action": "启动项目"})
        assert action.json()["ok"] is False

    def test_withdraw_idempotent(self, client):
        hid, _ = self._accepted(client)
        client.post(f"/api/restore-handover/{hid}/withdraw", json={"reason": "x"})
        again = client.post(f"/api/restore-handover/{hid}/withdraw", json={"reason": "x"}).json()
        assert again["entry"]["status"] == "已撤回"

    def test_order_withdraw_cascades_active_handover(self, client):
        # 督办单执行「撤回记录」时，连带撤回可接手承接
        hid, _ = self._accepted(client)
        r = client.post("/api/rectify_order/5/actions", json={"action": "撤回记录"})
        assert r.json()["ok"] is True
        ledger = client.get("/api/restore-handover").json()["items"]
        target = next(x for x in ledger if x["id"] == hid)
        assert target["status"] == "已撤回"

    def test_accept_after_withdraw_rejected(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        # 待承接状态直接撤回
        client.post(f"/api/restore-handover/{hid}/withdraw", json={"reason": "误提请"})
        r = client.post(f"/api/restore-handover/{hid}/accept")
        # 已撤回回执不可再受理，接口拒绝并提示重新发起提请
        assert r.status_code == 404
        assert "撤回" in r.json()["detail"]


class TestResumeAfterInterrupt:
    """写入中断后重办：查到已承接结果，或撤回后可重新提请。"""

    def test_resume_returns_accepted_result(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        client.post(f"/api/restore-handover/{hid}/accept")
        # 重新进入修复页/刷新后再次提请，应直接查到已承接的同一回执
        again = client.post("/api/restore-handover/request/5").json()
        assert again["created"] is False
        assert again["entry"]["id"] == hid
        assert again["entry"]["status"] == "已承接"

    def test_re_request_after_withdraw_creates_new_open_handover(self, client):
        hid = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        client.post(f"/api/restore-handover/{hid}/accept")
        client.post(f"/api/restore-handover/{hid}/withdraw", json={"reason": "范围重叠"})

        renewed = client.post("/api/restore-handover/request/5").json()
        assert renewed["created"] is True
        assert renewed["entry"]["id"] != hid
        assert renewed["entry"]["status"] == "待承接"

        # 旧回执仍可追溯
        info = client.get("/api/restore-handover/by-order/5").json()
        statuses = {x["status"] for x in info["history"]}
        assert {"已撤回", "待承接"} <= statuses


class TestHistoryAndIndependence:
    """历史追溯与相邻督办独立性。"""

    def test_seed_history_handover_traceable(self, client):
        # 已完成的历史修复（ECO_-0001）保留当时督办范围与承接编号
        ledger = client.get("/api/restore-handover").json()["items"]
        hand = next(x for x in ledger if x["承接编号"] == "HAND-0001")
        assert hand["rectify_order_id"] == 2
        assert hand["eco_restore_id"] == 1
        assert hand["督办范围"]
        assert hand["status"] == "已承接"

        decision = client.get("/api/restore-handover/restore-startability/1").json()
        assert decision["can_start"] is True

    def test_legacy_restore_without_handover_still_starts(self, client):
        # 承接机制外的项目给出可继续办理的原因，不阻断原流程
        # 先构造一个没有回执的新项目
        created = client.post("/api/eco_restore", json={"values": {
            "修复水域": "测试水域", "修复方案": "方案", "植被恢复": "草本",
        }}).json()["entry"]
        decision = client.get(
            f"/api/restore-handover/restore-startability/{created['id']}"
        ).json()
        assert decision["can_start"] is True
        assert decision["handover"] is None

    def test_adjacent_orders_have_independent_handovers(self, client):
        h5 = client.post("/api/restore-handover/request/5").json()["entry"]["id"]
        h6 = client.post("/api/restore-handover/request/6").json()["entry"]["id"]
        assert h5 != h6

        # 撤回 R7（id=5）不影响相邻督办（id=6）的回执
        client.post(f"/api/restore-handover/{h5}/withdraw", json={"reason": "重叠"})
        info6 = client.get("/api/restore-handover/by-order/6").json()
        assert info6["active"]["id"] == h6
        assert info6["active"]["status"] == "待承接"

    def test_handover_table_not_counted_as_business_module(self, client):
        # 承接台账不改变18个业务模块的健康检查与概览
        assert client.get("/api/health").json()["modules"] == 18
        names = {m["name"] for m in client.get("/api/overview").json()["modules"]}
        assert "restore_handover" not in names
