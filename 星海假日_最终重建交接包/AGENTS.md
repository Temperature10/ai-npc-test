# AGENTS.md — 全局工程契约与多智能体开发铁律

欢迎接手 **《星海假日 · 跨界万事屋》（CUHK-SZ Fall 2026 NLP Final Project: Track C1 + C18）** 代码实现任务。
无论你是 OpenAI Codex、Claude Code 还是其他编码智能体，在创建或修改任何文件前，**必须首先阅读并严格遵守本文件规定的全局契约**。

---

## 1. 核心设计文档索引（阅读优先级）

1. **`产品文档.md`（项目全景愿景与技术架构原理书）**：阐明项目融合课程 C1 + C18 的双重设计目的、6 大地标与 7 名跨作品角色的职能分工，以及每个底层技术模块（System-1/System-2 分离、三层认知隔离记忆、特权/非特权动作分流、动态冲突圆桌、可视化脑内透视台）的设计动机。
2. **`00_最终重建Agent交接指南与启动提示词.md`（实操首读入口）**：定义了 `建模.zip` 3D 场景与角色骨骼动画轨道映射防坑规则（`L22`）及 `L16–L21` 核心升级要求。
3. **`从零重建执行大纲.md`（分阶段施工与接口契约规格书）**：定义了三维场景与 `30×30` 寻路网格坐标换算、双轨任务（四章主线 690 币基准 + S1–S3 独立 C1 支线）、Stage 0–6 分步验收标准、REST/WebSocket JSON 报文及 `L01–L15` 防御表。
4. **`实验完整方案与评测协议.md`（科研评测与独立评分规格书）**：定义了 `A-Core`、`A-C1（24 题留出路线与突发活动导航）`、`B（12 题动态冲突圆桌）`、`C（+LongMemEval）`、`D`、`E` 共 6 张标准评测表的协议、客观指标与 3 秒离线复现门禁。

---

## 2. 不可违背的十条架构与实验红线（Hard Guardrails）

1. **前后端彻底解耦与坐标唯一真值**：
   * `data/map_grid.json` 是全系统唯一的空间坐标源（`30×30` 网格对应 `60m×60m` 纯平地面，`world_x = (gx - 15)*2 + 1`）。
   * `frontend-3d/` 是唯一维护的游戏客户端，使用后端 REST 与 WebSocket 接口。记忆检索、任务判定和算分由后端执行。独立科研回放由 `frontend-3d/replay/` 提供，入口为 `/replay/`。`frontend-2d/` 仅作历史归档。
2. **严守脚本与大模型边界（System-1 / System-2 分离）**：
   * 寻路（A* 角色间软穿透）、日常作息切换、8m 视野客观扫描写入（`WITNESS`）、会话定身锁、金钱扣除与背包道具转移，**100% 由本地确定性 Python 代码执行**。
   * 大模型只允许提交结构化 JSON 意向（`speech, emotion, action, target, scratchpad_patch`），经本地权限沙箱校验通过后方可执行。
3. **防空口白话骗道具（`L06`）**：
   * `backend/decision_policy.py` 必须实现为**零外部全局依赖的纯函数** `evaluate_request(ctx: dict, policy_version: str) -> dict`（`L14`）。
   * 凡涉及实物筹码交换，只认 `world_engine` 传入的硬件背包列表 `verified_physical_items`，严禁仅凭玩家聊天文本声称“给你买了”就判定满足条件。
4. **认知权限硬隔离与信源区分（`L07`）**：
   * 当 `epistemic_filter=True` 时，严格过滤不在 `seen_by` 列表、不属于该角色 `world_tag` 或标记为 `private_with_player=True`（面对第三方时）的记忆。
   * 偶遇聊天听来的信息必须标为 `HEARSAY`，注入 Prompt 时强制加 `"[道听途说，未经亲眼证实]: "` 前缀。
5. **零额外调用顺带更新与严格同预算记账（`L03`）**：
   * 对客常驻便签更新通过单轮回复 JSON 内置字段 `scratchpad_patch` 顺带完成，不在对话结束时偷偷多调一次未记账的总结 API。
   * 所有 LLM 调用（含角色回复、轻量预判、帕姆主持）必须经由统一的 `BudgetLedger` 记录调用次数、Token 与预估美元花费。
6. **多人圆桌防语气串台与结构化收口（`L02` & `L05`）**：
   * 组装角色 `X` 的群聊 `messages` 时，**仅 `X` 本人历史发言可设为 `role: "assistant"`**，其他所有角色与玩家的发言一律设为 `role: "user"` 并冠以 `"[角色名发言]: "` 前缀。
   * 圆桌末轮必须从 `travel_menu_options.json` 枚举池提交标准 `final_plan` 并由全员逐一输出结构化 `votes`。
7. **并发互斥与玩家优先抢占（`L08` & `L09` & `L11`）**：
   * 背景 NPC 偶遇闲聊全局并发上限 `max_concurrent_npc_chats = 1`；玩家发起对话时递增目标角色 `session_epoch` 立即作废未返回的旧异步请求，并冻结作息切换时钟；API 超 `5s` 或异常时优雅降级为预设性格短句，绝不崩溃。
8. **独立评分器铁律（Independent Checker）**：
   * `eval/checker.py` 必须完全独立于 `backend/agent_brain.py`，优先使用模拟器客观状态、枚举约束表与私有数字暗锚（`L04`）判分；严禁让行动模型自己给自己打分。
9. **无 API Key 离线复现支持（`L15`）**：
   * 所有模块必须支持 `LLM_PROVIDER="mock"` 离线确定性测试模式（确保无网络无 Key 时 `pytest` 100% 跑通），且 `eval/run_benchmark.py --replay-traces` 必须能基于已保存的 JSONL 轨迹在 3 秒内重算出全部指标表格。
10. **三人异步目录隔离**：
    * 若当前任务指定了组员轨道（Track A: `backend/` | Track B: `frontend-3d/`（含游戏界面与科研回放） | Track C: `data/`, `eval/`），请仅在对应轨道目录内修改代码，只读引用共享契约，避免跨轨道制造合并冲突。
