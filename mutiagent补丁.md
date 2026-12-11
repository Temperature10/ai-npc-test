# `mutiagent补丁.md` — 多智能体信息扩散与黑板反驳修正协商协议（增量架构规范）

> **补丁定位**：本文件是对 `从零重建执行大纲.md`（Stage 2.4 / 2.6 / Stage 3 圆桌 UI）与 `实验完整方案与评测协议.md`（实验 B）在 **Multi-Agent 多角色协同技术深度** 上的专项强化补丁。凡涉及 NPC 路上偶遇信息传播与露天茶座多人圆桌讨论的实现，均须合并执行本补丁规定（与既有接口完全向后兼容）。

---

## 一、设计动机与四大著名 Multi-Agent 方案对标

传统多角色群聊若仅做“按座位顺序轮流聊 10 句 + 看谁没说话点个名 + 最后一轮一次性盲选方案”，在面对**信息不对称（白天突发场地隐患仅单人目击）**与**多维隐性底线冲突（预算、洁癖、品质张力）**时，极易陷入“只客套不记账、一锤子盲投踩雷”。

本补丁借鉴并正交融合了多智能体领域的 **4 套经典顶会/高星开源方案**，**全部采用约 120 行纯原生 Python 轻量实现**（**严禁 `pip install metagpt autogen` 等重型第三方包**，以确保 `BudgetLedger` 同预算精确记账与 `LLM_PROVIDER="mock"` 100% 离线确定性复现）：

| 对标著名方案 | 核心学术思想 | 在本补丁中落地的具体机制 |
| :--- | :--- | :--- |
| **1. `MetaGPT` (ICLR'24)**<br>& **黑板架构 (Blackboard MAS)** | 拒绝纯自然语言闲聊传话导致的信息遗失，采用 **标准化流程（SOP）+ 全局结构化共享面板（黑板）** 协同。 | 主持人帕姆维护显式的 **`ConstraintBlackboard`（公共约束黑板）**，按 **「亮底牌上黑板 → 初版试探提案 → 剪枝修正终投」** 三阶段 SOP 推进。 |
| **2. `AutoGen` (COLM'24)**<br>& **`AgentVerse` (ICLR'24)** | • `AutoGen`：打破死板轮询，由管理员**动态挑选下一个最该发言的角色**；<br>• `AgentVerse`：引入 **草案 → 评估反驳（Critique）→ 定向修正** 闭环。 | 第 5 轮提前抛出**初版试探提案 `draft_plan` ($P_1$)**；启用**冲突驱动动态选人（Conflict-Aware Speaker Routing）**，让与 $P_1$ 冲突或握有场地隐患的角色优先抢麦发出具名否决，黑板划掉踩雷项后再出修正终案 $P_2$。 |
| **3. `Multi-Agent Debate` (ICML/EMNLP'24)** | 抑制多模型讨论中的**从众附和（Conformity）**与**车轱辘复读（Degeneration-of-Thought）**，鼓励保留合理异议。 | **动态视角重映射**（仅本人历史标 `assistant`，他人全标带实名的 `user` 切断语气串台）+ **发言香农熵与二元组余弦复读探针（`≥0.82`）** + 硬约束强制否决权（记录非讨好异议率 `dissent`）。 |
| **4. `SOTOPIA` (ICLR'24)**<br>& **`Generative Agents` (UIST'23)** | • `Generative Agents`：事件通过社交偶遇在小镇网络扩散；<br>• `SOTOPIA`：在**非对称私有目标与局部情报**下评估社交协商，终局采用 **`TravelPlanner` (ICML'24)** 硬约束满足率判分。 | 白天采用**「信息差优先」双人偶遇扩散（Information-Gap Gossip）**传递突发事件；傍晚圆桌各角色仅见自身约束与局部记忆，在非对称条件下协同求解全员可行方案。 |

---

## 二、模块一：白天小镇「信息差优先」社交偶遇扩散协议（`world_engine.py`）

当两名空闲非邦布角色 $A, B$ 距离 `≤ 3.0m` 且不在配对冷却期（90s）、触发后台双人偶遇（全局并发上限 `max_concurrent_npc_chats = 1`）时，升级话题选择与认知传染逻辑：

1. **信息差优先话题路由（Information-Gap Topic Selection）**：
   * 优先检索说话人 $A$ 记忆库中已获知的**活跃小镇动态事件**（如：假日活动临时改期 `Live Dispatch`、某出游场地今日海浪返潮/临时加收清理费、虚数怀表拾取动向），筛选出满足 **`B not in item.seen_by` 且未记录过 `(item.mem_id, A -> B)` 已告知标记** 的高信息增益条目作为本轮偶遇首选话题；
   * 仅当双方之间无未同步的活跃动态事件时，才回退至分享 `lore_index` 中的公开人物往事或海岛日常寒暄。
2. **物理交付绑定的二跳记忆传染**：
   * 严格在世界 tick 推进到该句头顶气泡**实际浮现时刻（`tick >= bubble_from`）**且未被玩家 `session_epoch` 抢占打断时，才向听众 $B$ 写入 `MemoryItem(source_type="HEARSAY", seen_by=[B], text=f"{A_name}说过：「{speech}」")` 并标记 `(item.mem_id, A -> B)` 已传播；
   * 同时将有实质动态事件与地标标签的快讯同步推入「小星书」动态流，使白天的小镇真正形成一张**去中心化的多智能体情报扩散网**。

---

## 三、模块二：傍晚茶座「公共约束黑板 + 提案—反驳—修正」圆桌协议（`roundtable.py`）

### 3.1 同预算公平控制铁律（Matched API Budget）
在实验 B 与游戏圆桌中，`none`（自由群聊）、`rule`（固定轮询规则主持）、`policy`（**本补丁黑板反驳修正主持**）三组条件必须严格共享**完全一致的单局最大模型调用预算上限**（例如：讨论与提案收敛阶段总计不超过 **11 次** LLM 调用 + 末轮 **4 次** 独立角色投票 = 单局上限 **15 次** `BudgetLedger` 调用）。严禁让 `policy` 靠额外多调 API 刷高通过率。

### 3.2 公共约束黑板数据结构（零额外调用顺带更新）
主持人帕姆在 `policy` 模式下维护一块所有参会者可见的 `ConstraintBlackboard`：
```python
@dataclass
class ConstraintBlackboard:
    max_budget: int | None = None                 # 已公开的最低人均预算红线 (如 200)
    min_quality: int | None = None                # 已公开的最高品质档位要求 (如 2)
    must_tags: list[str] = field(default_factory=list)     # 已公开的偏好诉求标签
    forbid_tags: list[str] = field(default_factory=list)   # 已公开的禁忌标签 (如 "humid", "rush")
    eliminated_spots: dict[str, str] = field(default_factory=dict) # 被具名否决划掉的场地 ID -> 原因
    draft_plan: dict | None = None                # Phase 2 抛出的初版试探方案 P1
```
* **零额外调用上黑板**：参会角色在输出单轮发言 JSON `{speech, emotion, blackboard_claim}`（或由本地确定性词根/标签映射器从角色刚刚公开发表的 `speech` 中同步提取已亮明的预算数字、标签与场地隐患）时顺带更新黑板，**不额外消耗任何一次独立提取 API 调用**。

### 3.3 `policy` 模式三阶段闭环执行 SOP（对比 `none` 与 `rule`）

* **`none` 基线**：无黑板、无帕姆插话、无初版试探提案；4 名角色按顺序自由发言满 10 轮后，直接提交 1 次 `FinalPlan` 并进入 4 人终投。
* **`rule` 基线**：无黑板、无初版试探提案；4 名角色固定轮询，帕姆固定在第 4、8 轮插入通用纪律提醒（“请大家均衡发言，不要重复”），第 10 轮直接提交 1 次 `FinalPlan` 并进入 4 人终投。
* **`policy` 主方案（三阶段 SOP，总调用数与 `rule` 完全对齐）**：
  1. **Phase 1 · 诉求亮牌与黑板初始化（Turns 1–4）**：
     4 名参会角色依次或按未发言优先发表初步出游诉求，已亮明的预算上限、品质要求、偏好与禁忌实时钉上 `ConstraintBlackboard` 并注入后续公共上下文。
  2. **Phase 2 · 初版试探提案 $P_1$ 与冲突抢麦反驳（Turns 5–8，核心机制！）**：
     * **第 5 轮（帕姆抛试探草案 $P_1$）**：帕姆基于当前尚未完备的黑板，从 `travel_menu_options.json` 中选出初版试探方案 `draft_plan` ($P_1$，例如在尚未有人揭露返潮隐患时，自然选中表面热门的 `bonfire_terrace + tier2_190 + tea_and_photo`)，公开询问谁有异议。
     * **第 6–8 轮（`AutoGen` 式冲突驱动动态选人 + `AgentVerse` 具名反驳）**：调度器**不再死板按座位轮询**，而是按以下优先级动态挑选接话角色：
       $$\text{Priority}(x) = \mathbb{I}[\text{持有针对 } P_1 \text{ 的未公开突发场地隐患}] \times 4 + \mathbb{I}[P_1 \text{ 触犯 } x \text{ 个人硬约束}] \times 3 + \mathbb{I}[x \text{ 发言次数最少}] \times 2 - \mathbb{I}[\text{近轮复读}] \times 5$$
     * 被选中的冲突知情角色（如目击 `bonfire_terrace` 今日海浪返潮的妮可，或忌潮湿的黑塔）当场对 $P_1$ 发出具名反驳；黑板立刻将 `bonfire_terrace` 记入 `eliminated_spots` 并追加 `forbid_tags += ["humid"]`！若间或出现连续两轮二元组余弦相似度 `≥ 0.82` 的复读，立即切换至尚未表态的角色。
  3. **Phase 3 · 黑板可行域剪枝与定向修正终投（Turns 9–10 + 4 人表决）**：
     * 帕姆汇总黑板全部已公开硬约束与 `eliminated_spots`，对 `travel_menu_options.json` 执行**可行域剪枝（排除已被划掉的踩雷场地与超预算/低品质档位）**，提交定向修正后的终版方案 $P_2$（`FinalPlan`，如成功转向干燥高处的替补可行场地 `ruins_overlook + tier2_190 + tea_and_photo`）；
     * 4 名参会者各自在独立上下文（仅含个人静态+动态硬约束与公开讨论记录）中输出结构化 `Vote`，服务端执行“模型主观票 `model_approve` ∧ 本地静态+动态硬约束公式全通过”双重核验计票。

---

## 四、前端可视化与实验 B 评测增量字段（向后兼容）

1. **`POST /api/roundtable/run` 响应增量字段（供 `/3d/` 茶座 UI 与 `/replay/` 展示）**：
   在原响应结构基础上增量附带：
   ```json
   "blackboard_history": {
     "draft_plan": {"spot_id": "bonfire_terrace", "budget_tier": "tier2_190", "activity_id": "tea_and_photo"},
     "eliminated_spots": {"bonfire_terrace": "海浪返潮导致地面潮湿 (触犯黑塔禁忌)"},
     "discovered_constraints": {"max_budget": 200, "min_quality": 2, "forbid_tags": ["humid", "rush"]}
   }
   ```
   * **3D 游戏圆桌界面表现**：在圆桌剧场弹窗侧边渲染一块清爽直观的**「📋 帕姆的公共约束小黑板」**，玩家和评委可直观看到：**初版试探方案 `bonfire_terrace` 被标红划线淘汰 → 禁忌条件上墙 → 终版方案修正为 `ruins_overlook` 全票通过**的完整多智能体博弈闭环！
2. **实验 B（`exp_b.csv`）新增诊断指标**：
   在保留 `delivery`、`micro_pass`、`macro_pass`、`dynamic_clue_voiced_rate`、`voiced_preference`、`speaker_entropy`、`adjacent_repeat`、`dissent` 全部既有指标的基础上，新增一列 **`critique_repair_rate`**（初版试探方案存在隐性冲突时，经反驳后终版方案成功修正为全员可行解的比例，`none/rule` 无试探修正记 `0` 或 `N/A`），直接量化“提案—反驳—修正”机制在复杂冲突协调中的因果增益。
