# 水域生态治理调度平台

环保专员、检测员和治理队长共同管理水体监测、排污溯源与生态修复，确保每一段水域从监测预警到治理验收全程闭环。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 水体登记 | `water_body` | 水域名录 | 水域名称、水域类型、所属流域 |
| 采样布点 | `sample_point` | 采样点位 | 点位坐标、采样深度、监测指标 |
| 水质检测 | `water_quality` | 检测记录 | 采样日期、pH值、溶解氧 |
| 预警规则 | `alert_rule` | 规则配置 | 指标名称、预警阈值、触发等级 |
| 预警事件 | `alert_event` | 预警通知 | 超标指标、实测数值、所属水域 |
| 排污溯源 | `pollution_src` | 污染源 | 污染源名称、排放口位置、主要污染物 |
| 排放记录 | `discharge_rec` | 排放档案 | 排放时段、排放总量、浓度均值 |
| 督办整改 | `rectify_order` | 督办单 | 污染问题、责任单位、整改期限 |
| 整改进展 | `rectify_prog` | 进展记录 | 对应督办、进展描述、附件材料 |
| 生态修复 | `eco_restore` | 修复项目 | 修复水域、修复方案、植被恢复 |
| 修复验收 | `restore_check` | 验收报告 | 验收日期、水质复测、植被覆盖率 |
| 巡河记录 | `river_patrol` | 巡河日志 | 巡河日期、巡查河段、发现问题 |
| 监测站点 | `monitor_stn` | 站点设备 | 站点名称、设备型号、安装日期 |
| 藻华防控 | `algae_ctrl` | 防控记录 | 爆发水域、藻类密度、打捞数量 |
| 底泥治理 | `sediment` | 清淤工程 | 清淤河段、淤泥厚度、清淤方量 |
| 湿地保护 | `wetland` | 湿地档案 | 湿地名称、湿地面积、保护等级 |
| 执法案件 | `justice_case` | 案件卷宗 | 案由描述、当事人、处罚依据 |
| 公众举报 | `public_report` | 举报记录 | 举报内容、举报人联系、受理日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载各模块的业务规则。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 修复承接（督办 → 生态修复的可追溯回执）

督办单与生态修复之间通过独立的「修复承接关系」台账（`restore_handover`）串联，
它是跨模块关系表，不属于上面的18个业务模块，因此不出现在模块列表、概览与健康检查里。

- 领域逻辑：`backend/app/services/restore_handover.py`
- 接口前缀：`/api/restore-handover`
- 前端面板：`frontend/src/components/RepairHandoverPanel.vue`
  （在「督办整改」与「生态修复」工作台的每条记录下点「承接」打开）

业务规则：

1. 一笔督办的本次提请最多只有一份处于可接手状态（待承接/已承接）的承接回执；
   重复提请走幂等逻辑，刷新或重新进入页面后直接返回已有回执，不重复建单。
2. 治理队在修复页「确认修复承接」后，回执置为已承接并自动挂接（必要时新建）
   生态修复项目，治理队凭回执安排开工；撤回后的项目在业务层禁止启动。
3. 撤回承接时把实际撤回结论同步回督办单与配套草稿修复项目，工作人员据此判断
   是否需要另发提请；撤回后可对同一督办重新提请，生成新的可接手回执。
4. 已完成的历史修复保留当时的督办范围与承接编号，可在承接台账与追溯表中查询；
   相邻督办的承接回执彼此独立，撤回其中一张不影响另一张。
