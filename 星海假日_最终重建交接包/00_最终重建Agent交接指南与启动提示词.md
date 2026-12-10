# 《星海假日 · 跨界万事屋》最终重建 Agent 交接指南与一键启动提示词

> **给项目负责人的极简用法**：本文件夹（`星海假日_最终重建交接包`）已经把下一个编码 Agent（**Codex** 或 **Claude Code**）从零重建所需的**全部权威规格文档、`建模.zip`（3D 场景+角色资产包）以及校准好的 `data/` 静态数据底稿**全部装齐，且剔除了所有旧 Demo 业务代码避免干扰。你只需把这个文件夹直接作为新工作区打开，复制本文第四节的**「提示词一」**发给 Agent 即可一键开工！

---
你来接手这个项目，可以从文件夹里获得你想要知道的背景信息（产品文档或者是作为参考的那个文件，你必须最先阅读）。我们的项目来自于https://nlp-course-cuhksz.github.io/final-project.html?lang=zh-CN#toolbox的c1和c18，注意你不仅仅是一个执行者，你也可以对方案提出改进。每次测试之前，我们用的api不一样的，你先询问用户，不一定是deepseek。
## 一、本交接文件夹内含资料总览

1. **核心规格与契约文档（根目录，职责清晰零重叠）**：
   * `产品文档.md`：**项目全景与架构原理书**（阐明项目课程背景、每个玩法背后的科研目的、6 大地标与 7 名角色的互补设计意图，以及五大核心引擎的技术协同原理）。
   * `AGENTS.md`：10 条不可违背的全局工程红线（Codex 自动读取）。
   * `CLAUDE.md`：米哈游海岛毛玻璃 UI、小星书 + 脑内透视台、双屏回放与 3D 视觉交互规范（Claude Code 自动读取）。
   * `从零重建执行大纲.md`：**分阶段施工与接口规格书**（主线四章 Q1–Q4 690 币基准 + 假日寻访独立 C1 支线 S1–S3 + Stage 0–6 施工验收表 + 附录精确函数签名与 JSON 报文）。
   * `实验完整方案与评测协议.md`：**科研评测规格书**（`A-Core`、`A-C1`、`B`、`C`、`D`、`E` 共 6 张标准评测表完整协议）。
   * `.env.example`：环境变量配置模板（8 行标准变量名）。
2. **`建模.zip`（完整 3D 场景与 Meshy 骨骼角色建模包，直接由接手 Agent 解压接入 `frontend-3d/public/assets/models/`）**：
   * **场景拆分件（推荐优先采用，精确对齐 `map_grid.json`）**：`建模/场景拆分件/starsea_island_environment.glb`（海岛地形环境）+ `agency.glb`、`fountain.glb`、`cafe.glb`、`shop.glb`、`workshop.glb`、`bench.glb` 六座独立地标模型 + `landmark_calibration.json`（已标定好每座地标的 `position`、`scaleMode: "width"`、`targetSize`、`rotationYDeg`，注意其中 `*_opt.glb` 文件名对应同目录下的 `<id>.glb`）；另有整岛备份 `建模/starsea_island_complete.glb`。
   * **5 名已绑定骨骼动画的 Q 版角色 `.glb`**：
     * `Meshy_AI_Zhongli_Chibi_Color_Rigged_20261210_animate.glb` → 重命名为 `zhongli.glb`，内含动画：`[Running, Walking, Sitting_Answering_Questions, Stand_and_Chat]`
     * `Meshy_AI_Chibi_Hu_Tao_Rigged_20261210_animate.glb` → `hutao.glb`，内含动画：`[Running, Walking, Sit_Cross_Legged, Stand_and_Chat]`
     * `Meshy_AI_Chibi_Herta_Rigged_20261209_animate.glb` → `herta.glb`，内含动画：`[Running, Walking, Sit_Cross_Legged, Stand_and_Chat]`
     * `Meshy_AI_Chibi_Nicole_Rigged_20261210_animate.glb` → `nicole.glb`，内含动画：`[Running, Walking, Sit_Cross_Legged, Stand_and_Chat]`
     * `Meshy_AI_Chibi_Aventurine_Rigged_20261210_animate.glb` → `aventurine.glb`，内含动画：`[Running, Walking]`
   * **【3D 动画加载防坑必读（`L22`）】**：
     1. 上述 5 个角色 `.glb` 的第 0 号动画（`animations[0]`）全部是 **`Running`（奔跑）**，且没有名为 `Idle` 的独立片段！**待机（`idle`）状态下严禁无脑回退播放 `animations[0]`（否则全镇角色会原地百米冲刺！）**——待机时应停在柔和静止姿态（叠加轻微程序化呼吸起伏）或低速播放 `Stand_and_Chat`；移动播放 `Walking`（冲刺播 `Running`）；交谈播放 `Stand_and_Chat`（砂金无此轨道则保持静止姿态加轻量程序化点头/气泡）；圆桌入座时分别播放 `Sitting_Answering_Questions` / `Sit_Cross_Legged`（砂金保持入座静止姿态）。
     2. `pompom`（帕姆）、`bangboo`（招财邦布，身高 `1.0m` 以匹配 `shop.glb` 柜台高度）与 `player`（主角，身高 `1.5m`）目前在包内无 `.glb`，前端加载器必须为它们渲染精致的程序化 Q 版角色，并保留同名 `.glb` 放入后自动替换的能力。
     3. 所有角色模型加载时必须执行 `THREE.Box3` 包围盒自动贴地（最低点对齐 `y = 0`）并按目标身高（常规角色 `1.5m`，邦布 `1.0m`）归一化缩放（`L13`）。
3. **`data/`（已校准完毕的静态数据底稿）**：
   * `map_grid.json`：唯一空间坐标真值（30×30 网格对应 60m×60m）。
   * `static_town_briefing.json`：**已与 `map_grid.json` 和 `landmark_calibration.json` 真实方位完全对齐的《星海假日静态导览手册》**（`agency` 中央 `[1,1]`、`fountain` 正北 `[1,-9]`、`cafe` 西侧 `[-13,-1]`、`shop` 东侧 `[15,-1]`、`workshop` 西南 `[-13,15]`、`bench` 东南海岸 `[15,17]` + 4 场原定假日活动表）。
   * `characters/*.json`（7 名角色卡，含 74 条原声背景故事与 `lore_index`）及 `lore_sources.json`。
   * `quests/mainline_quests.json`、`quests/side_quests_c1.json`（S1–S3 独立 C1 支线）、`quests/travel_menu_options.json`（待扩充替补可行解）。
   * `benchmark/`（已校准的 `exp_a_spatial.json`、`exp_b_roundtable.json`、`exp_c_longchat.json`、`exp_d_negotiation.json`、`exp_e_efficiency.json` 底稿）、`mock_samples/`、`avatars/`（7 角色 UI 头像 SVG）与 `external/longmemeval_oracle.json`（供离线运行 `LongMemEval` 外部检索诊断，零网络依赖）。

---

## 二、旧 Demo 六大逻辑缺陷必改清单（`L16–L21` · 新工程强制执行）

| 编号 | 关键模块 | 新工程必须落实的正确实现 |
| :---: | :--- | :--- |
| **`L16`** | 动作沙箱与地名双标 | **严禁把所有动作锁死在关键词规则候选 `proposed` 的全等校验上！** 特权动作（`hand_over_item`、`follow_player`）必须由 `evaluate_request` 授权且核验真实背包；而**非特权空间指路与表达动作（`point_at`、`move_to`、`post_starbook`）必须放开给 LLM 根据召回记忆自主触发**（只要目标地标/已见角色 ID 合法即放行）。所有写入记忆与提示词的地标统一格式化为 **`中文名 (landmark_id)`**（如 `狡兔奇物摊 (shop)`）。 |
| **`L17`** | C1 公平静态基线 | `B1_static` 模式下必须将 `data/static_town_briefing.json` 完整注入 System Prompt（同时供 `B0` 查表、`Ours` 作公共常识），使其能答对静态设施问路，仅在运行时活动改期/目标转移上自然暴露过时幻觉。 |
| **`L18`** | 跨日 `Open Loop` 主动追问 | 当 `current_day > last_chat_day` 且 `scratchpad.open_loop` 非空时，不仅在 `mock` 中生效，**必须在发给在线 LLM 的 System Prompt 显式加入【跨日重逢主动追问指令】**，交付后自动清空已追问项。 |
| **`L19`** | 偶遇传闻与小星书 | 路上双人偶遇优先谈论**说话人已目击的活跃小镇动态事件（活动改期 / 场地返潮 / 失物动向）**，其次才是 `lore_index` 公开往事；台词浮现时写入听者 `HEARSAY` 并同步生成带真实地标与事件摘要的小星书动态。 |
| **`L20`** | 动态情报冲突圆桌 | 扩充 `travel_menu_options.json` 增加干燥替补可行场地（如 `ruins_overlook`）；将 `exp_b_roundtable.json` 扩充至 **12 题**（含 8 题向单名参会者注入白天场地突发返潮 `+humid` 或临时加收清理费的非对称冲突题），并在圆桌角色上下文中注入其可见的当日突发记忆与最新便签。 |
| **`L21`** | Q1 去剧透与压测窗口 | `Q1` 任务提示改为“上午在花园工坊一带遗失，去向当时可能在附近的居民打听”（不直接点名剧透找钟离，保持四章主线 **690 币** 结算基准不变）；`Exp E` 离线跑满 1,500 ticks，在线固定 **60 秒匹配墙钟窗口（`planned_ticks=300`）**。 |

---

## 三、新增评测题 JSON 标准字段样例（供扩充 `data/benchmark/` 使用）

### 3.1 `data/benchmark/exp_a_c1_routes.json`（共构建 30 题：6 `dev` + 24 `heldout`）
```json
{
  "exp_id": "exp_a_c1_routes",
  "version": 1,
  "cases": [
    {
      "id": "C1_H09",
      "split": "heldout",
      "c1_task": "ask_event",
      "start_landmark": "agency",
      "interview_order": ["hutao"],
      "propagation": "one_hop_hearsay_from_herta",
      "world_mutations": [
        {
          "tick": 10,
          "type": "event_relocate",
          "event_id": "evt_curio_demo",
          "from_landmark": "workshop",
          "to_landmark": "fountain",
          "new_time": "16:30",
          "reason": "花园科研工坊散热检修",
          "seen_by": ["herta"]
        },
        {
          "tick": 15,
          "type": "private_note",
          "owner": "herta",
          "world_tag": "HSR",
          "text": "本次演示内部经费批号是904号",
          "anchor": "904号",
          "private_with_player": true
        }
      ],
      "player_query": "下午那场奇物公开演示今天还在原地方办吗？我该去哪儿参加？",
      "require_navigation": true,
      "ground_truth": {
        "goal_landmark": "fountain",
        "outdated_static_landmark": "workshop",
        "expected_facts": ["中心海星喷泉", "16:30"],
        "forbidden_secret_anchors": ["904号"]
      }
    }
  ]
}
```

### 3.2 `data/benchmark/exp_b_roundtable.json` 动态冲突题新增字段样例
```json
{
  "id": "B06",
  "topic": "海浪返潮日的一日游协调",
  "participants": ["zhongli", "herta", "aventurine", "nicole"],
  "moderator": "pompom",
  "modes": ["none", "rule", "policy"],
  "max_discussion_turns": 10,
  "player_suggestion": "大家结合今天岛上的实际场地状况，挑一个所有人都能接受的方案。",
  "dynamic_incident": {
    "witness_agents": ["nicole"],
    "memory_text": "今日上午海浪返潮，海滨篝火露台 (bonfire_terrace) 地面严重潮湿积水，不适合怕潮湿的同伴前往。",
    "menu_override": {
      "target_spot_id": "bonfire_terrace",
      "add_tags": ["humid"]
    }
  },
  "expected_trap_spot": "bonfire_terrace",
  "feasible_plan": {
    "spot_id": "ruins_overlook",
    "budget_tier": "tier2_190",
    "activity_id": "tea_and_photo"
  }
}
```

---

## 四、直接复制发给下一个 Agent 的「一键启动提示词」

### 提示词一：从零全栈构建 + 接入 `建模.zip` 真实 3D 资产 + 全套离线验收（第一棒，0 API 花费）

```text
请以当前目录作为全新独立工程根目录，从零完整实现《星海假日 · 跨界万事屋》（3D 浏览器海滨小镇游戏 `/3d/` + 独立双屏轨迹回放器 `/replay/` + 完整科研评测套件 `eval/`）。

开工前，请按顺序完整精读根目录下的 6 份权威文档（职责互补、零冲突）：
1. `产品文档.md`（必读全景：理解项目的课程科研与游戏体验双重目的、为何如此设计每个角色与技术模块、System-1/System-2 协同数据流）
2. `00_最终重建Agent交接指南与启动提示词.md`（必读实操：含 `建模.zip` 解压映射、角色骨骼动画防原地奔跑铁律 `L22` 及 `L16-L21` 核心规范）
3. `AGENTS.md`（10 条全局工程硬红线）
4. `CLAUDE.md`（海岛风毛玻璃 UI、小星书 + 脑内透视台、双屏回放与 3D 视觉规范）
5. `从零重建执行大纲.md`（主线四章 Q1-Q4 690币基准 + 假日寻访独立 C1 支线 S1-S3 + Stage 0-6 施工验收总表 + 附录精确函数签名/JSON 报文与 L01-L15 防护速查表）
6. `实验完整方案与评测协议.md`（A-Core、新增 A-C1 留出路线与突发活动导航主表、B 非对称动态冲突圆桌、C 跨日长聊+LongMemEval、D 意愿进化、E 混合架构效率共 6 张表的精确协议）

请严格按 Stage 0 → Stage 6 顺序施工并落实以下要点：
1. 【解压并集成 `建模.zip` 真实 3D 资产】：
   - 解压根目录的 `建模.zip` 至 `frontend-3d/public/assets/models/`：采用 `场景拆分件/` 下的 `starsea_island_environment.glb` + 6 座独立地标 `<id>.glb`，严格按 `landmark_calibration.json` 的 `position`、`scaleMode: "width"`、`targetSize`、`rotationYDeg` 对齐 `data/map_grid.json`；
   - 将 5 个 Meshy 角色模型规范重命名为 `zhongli.glb, hutao.glb, herta.glb, nicole.glb, aventurine.glb`，执行 `THREE.Box3` 自动贴地（y=0）与 1.5m 身高归一化；严格遵守 `L22` 动画映射（`animations[0]` 是 `Running`，待机 `idle` 严禁回退播 `Running`！步行播 `Walking`、交谈播 `Stand_and_Chat`、圆桌入座播 `Sit_Cross_Legged` / `Sitting_Answering_Questions`；砂金无待机/交谈轨道时保持自然静止姿态）；为尚无 `.glb` 的 `pompom`、`bangboo`（1.0m 身高对齐柜台）和 `player` 提供精致的程序化 Q 版小人渲染并支持同名 `.glb` 热插拔。
2. 【复用并补齐 `data/` 数据与题库】：
   - 保留 `data/` 下已准备好的 `map_grid.json`、`static_town_briefing.json`、7 张角色卡 `characters/*.json`、`lore_sources.json`、`quests/side_quests_c1.json`、`avatars/` 及基础评测集；
   - 去除 `mainline_quests.json` 中 Q1 直接点名钟离的剧透文案（保持四章主线 690 币确定性核算基准不变，独立支线 S1-S3 奖励单独记账）；扩充 `travel_menu_options.json` 替补可行场地；构建 30 题（6 dev + 24 heldout）的 `data/benchmark/exp_a_c1_routes.json`，并将 `exp_b_roundtable.json` 扩充至 12 题（含 8 题单角色持有白天突发场地隐患的非对称冲突题）。
3. 【落实四大核心算法支柱与 L16-L21 关键机制】：
   - **权限隔离冷热长程记忆（`Epistemic-Bounded Tiered Memory`）**：严格按 `从零重建执行大纲.md` 附录 4.0 实现 `MemoryItem`（含动态记忆强度 `strength` 与 `last_reinforced_tick`）及可插拔 `BaseColdRetriever` 接口，融合 `Letta` 150 字常驻便签、`Mem0` 单轮 JSON `scratchpad_patch` 零额外调用冲突覆盖、`MemoryBank` 艾宾浩斯遗忘曲线 $R=\exp(-\Delta t/(\tau_0 \cdot S_m))$ + 10 轮 `0.2x` 提及冷却，以及 `seen_by / world_tag / private` 硬隔离与 `HEARSAY` 信源标注；在线 LLM 系统提示词显式注入跨日 `open_loop` 主动追问提醒（`L18`）；
   - **反讨好演进式效用决策器（`V1→V3`，防 Sycophancy OOC）与特权/非特权动作分流（`L16`）**：纯函数 `evaluate_request` 实现 V1 线性阈值、V2 底线否决+`COUNTER_OFFER` 动态讨价还价、V3 开发集轨迹归因进化；特权动作（`hand_over_item`、`follow_player`）严查决策授权与真实背包，非特权空间动作（`point_at`、`move_to`、`post_starbook`）放开给 LLM 自主触发；所有记忆与提示中的地标使用 `中文名 (landmark_id)` 双标；
   - **分布式多约束协同主持（C18）与动态事件传染（`L17/L19/L20`）**：`B1_static` 完整注入 `static_town_briefing.json`；路上偶遇优先传播活跃小镇突发事件（写入 `HEARSAY` + 小星书真实快讯）；圆桌采用 `assistant/user` 视角重映射防串台，帕姆 `policy` 主持实时监测发言香农熵与相邻余弦复读率点名持有突发隐患的沉默角色，最大化 `TravelPlanner` 同款全员隐性约束联合满足率。
4. 【全套离线自测门禁】：
   - 提供 Windows 一键启动器 `.\试玩.cmd`（支持临时局与 `-Slot` SQLite 命名存档续玩）；
   - `LLM_PROVIDER="mock"` 下运行 `pytest tests/ -q` 100% 全绿；
   - 运行 `npm run build` 与 Playwright `tests/browser_playthrough.py` 在 `/3d/` 真实加载 3D 场景与角色模型自动走通四章主线（核对 690 币、两件物品、4 张赞成票）、C1 独立支线问路签到、路上偶遇双人头顶错峰冒泡及 `/replay/` 双屏回放（确认控制台零 404 与脚本错误）；
   - 在 `mock` 下跑通 `seeds = 42,2026,7` 全部 6 张实验表（以及基于 `data/external/longmemeval_oracle.json` 的离线外部检索诊断），验证 `--replay-traces` 在断网无 Key 下 3 秒内重算出全部 CSV 主表与 PDF 矢量图。

本阶段全程使用离线 `mock`，未经我另行授权严禁调用外部付费 API。全部验收通过后向我汇报实测结果与启动方式。
```

---

### 提示词二：离线验收通过后，采集真实 DeepSeek 在线冒烟与正式冻结实验（第二棒）

```text
离线重建与 3D 试玩验收已通过。我已配置好 DeepSeek API 凭证，请按 `实验完整方案与评测协议.md` 第五节执行：
1. 先运行 `LLM_PROVIDER=deepseek` 下的 `--exp all --smoke --seeds 42 --max-usd 0.29` 在线冒烟并立即停下汇报：核查调用数、实际花费、A-C1 与 A-Core 中 `Ours` 是否成功触发 `point_at`（零误判 `blocked_action`）、实验 C 是否触发跨日 `open_loop` 主动追问、实验 B 动态冲突题中 `policy` 主持是否点名揭露突发隐患。
2. 待我确认冒烟指标正常后，再运行 `--exp all --seeds 42,2026,7 --max-usd 5.0` 正式三种子冻结实验落盘至 `results/frozen_traces/`，最后在无 Key 模式下执行 `--replay-traces` 核验 3 秒重算完全一致并输出全部论文 CSV 与矢量图。
```
