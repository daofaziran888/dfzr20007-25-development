"""业务路由汇总：固定前缀路由先于资源路由注册，避免动态路径冲突。"""
from __future__ import annotations

from app.routers import business, handover, resource

ROUTERS = [business, handover, resource]
