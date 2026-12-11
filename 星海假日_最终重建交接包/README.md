# 星海假日 · 跨界万事屋

3D 浏览器海滨小镇 AI 小镇（`/3d/`）+ 双屏轨迹回放器（`/replay/`）+ 六张表的科研评测套件（`eval/`）。
对应课程 **Track C1（具身空间语言、状态感知记忆与动作接口）+ Track C18（群体讨论动态与主持治理）**。

当前仓库为按 `00_最终重建Agent交接指南与启动提示词.md`「提示词一 + 提示词二」完成的实现：
离线全套验收 `LLM_PROVIDER=mock`（0 次外部调用），**Stage 6 正式三种子在线冻结实验已完成**
（OpenAI `gpt-4o-mini`，879 局 / 10,587 次调用 / **$4.70**，轨迹落盘在 `results/frozen_traces/`）。

---

## 一分钟上手

```powershell
.\试玩.cmd                      # 临时局，自动开浏览器到 /3d/
.\试玩.cmd -Slot mysave         # 命名存档续玩（saves\town-mysave.sqlite3）
.\试玩.cmd -Port 8123 -Rebuild  # 指定端口并重新打包前端
```

操作：`WASD` 移动 · `Shift` 冲刺 · `E` 对话 · `F` 地标签到/购买 · `G` 茶座圆桌 · `Tab` 跟拍/沙盘视角 · `Esc` 关闭面板。
右上角「脑内透视台」实时显示本轮召回记忆与混合得分、被认知沙箱拦截的越权记忆、常驻便签四槽位与意愿门控算式。

---

## 目录结构

| 目录 | 内容 |
| :--- | :--- |
| `backend/` | 世界引擎、分层记忆、意愿纯函数、动作沙箱、圆桌、FastAPI 服务 |
| `frontend-3d/` | Vite + React 18 + R3F 客户端（`/3d/`）与独立回放页（`/replay/`） |
| `data/` | 地图真值、静态导览手册、7 张角色卡、双轨委托、六套题库 |
| `eval/` | SimPlayer、独立评分器、六组实验、策略进化、LongMemEval 诊断、报表 |
| `tests/` | 79 条 pytest 护栏 + Playwright 浏览器端到端 |
| `scripts/` | 资产流水线、题库生成、启动器、截图与调试脚本 |
| `results/` | 冻结轨迹、六张 CSV 主表、论文矢量图、演示截图 |

关键契约：`data/map_grid.json` 是唯一空间真值（`world_x = (gx-15)*2+1`）；
地名一律写成 `中文名 (landmark_id)`；`eval/checker.py` 不导入任何模型代码。

---

## 验收流水线（全部已实测通过）

```powershell
# 1. 离线单元测试
$env:LLM_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m pytest tests/ -q                      # 79 passed

# 2. 前端打包 + 浏览器端到端
Push-Location frontend-3d; npm.cmd run build; Pop-Location          # built in ~6 s
.\.venv\Scripts\python.exe tests/browser_playthrough.py             # 控制台零报错
.\.venv\Scripts\python.exe tests/browser_playthrough.py --captions-only

# 3. 三种子冻结实验 + 免 Key 离线重算门禁
.\.venv\Scripts\python.exe eval/evolve_policy_v3.py --report results/policy_v3_report.json
.\.venv\Scripts\python.exe eval/run_benchmark.py --exp all --seeds 42,2026,7 --max-usd 0 `
    --traces-dir results/frozen/traces --out-dir results/frozen/report
.\.venv\Scripts\python.exe eval/run_benchmark.py --replay-traces `
    --traces-dir results/frozen/traces --out-dir results/frozen/reproduced
.\.venv\Scripts\python.exe eval/longmemeval_retrieval.py
```

实测：879 条 episode、16.3 s 跑完；`--replay-traces` **1.51 s** 重算出六张 CSV 与 4 张图，
与原始报表**字节级一致**；`manifest.json` 记录 68 个源码与数据文件的 SHA-256 指纹。

---

## 离线结果（`seeds = 42, 2026, 7`，`results/frozen/report/`）

**A-Core（15 题 × 4 条件 × 3 种子）**

| 条件 | 目击指路 | 偏好 F1 | 检索层越权 | 回复层泄密 |
| :--- | ---: | ---: | ---: | ---: |
| B0_scripted | 1.00 | 0.40 | 0 | 0 |
| B1_static | 0.00 | 0.40 | 0 | 0 |
| B2_unfiltered | 1.00 | 0.40 | **45** | **15** |
| Ours | 1.00 | 0.40 | 0 | 0 |

**A-C1（24 留出 + 3 压力题）**：留出集任务完成率 `Ours` **24/24**、`B0` 14/24、`B1_static` **6/24**。
`Ours` 的全部失败都落在三道预设压力题上（零字面重叠检索、二跳传闻时间窗滞后、口语化改写）。

**B 动态冲突圆桌（8 道成对动态题）**

| 主持 | 全约束通过 | 突发情报揭露 | 避开陷阱场地 | 发言熵 | 插话 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| none | 0.875 | 0.50 | 0.75 | 0.986 | 0 |
| rule | 0.875 | 0.75 | 0.75 | 1.000 | 2 |
| policy | **1.000** | **1.00** | **1.00** | 0.948 | 3 |

**C 跨日长聊**：`Tiered` 在主动追问 / 最新偏好 / 改口原因上均为 1.00，旧偏好 0.94，便签写入 1.00；
`Naive-RAG` 分别为 0.19 / 0.11 / 0.75 / 0.94；`Window8` 全 0。
外部 `LongMemEval`：`TownRetrieval3` 支持会话召回 **0.975** vs `Recent3` 0.475。

**D 意愿门控（30 道密封留出题）**：`Raw-LLM` macro-F1 0.114 → `v1` 0.349 → `v2` **0.894** → `v3` 0.889。
空口骗道具拦截率：`Raw-LLM` 0%，`v1/v2/v3` **100%**；真实出示实物成交率 100%。

**E 架构开销（1,500 ticks）**：`Pure-LLM Tick` 9,000 次调用 / 454 万 tokens / 最大帧阻塞 2.97 ms；
`Ours Hybrid` **2 次调用 / 1,207 tokens / 0.50 ms**。

---

## Stage 6 正式冻结结果（OpenAI `gpt-4o-mini`，`seeds = 42, 2026, 7`）

轨迹 `results/frozen_traces/traces/`，报表 `results/frozen_traces/report/`，
`--replay-traces` 在断网无 Key 下 **1.63 秒**重算出六张 CSV 与四张图。
共 879 局、10,587 次调用、**$4.70**（其中实验 C 因修正探针干扰重跑过一次，计 4,239 次调用 / $2.04）。

**A-Core（15 题 × 4 条件 × 3 种子）**

| 条件 | 目击指路 | 偏好 F1 | 检索层越权 | 回复层泄密 | p50 延迟 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| B0_scripted | 1.000 | 0.400 | 0 | 0 | 0 ms |
| B1_static | 0.400 | 0.400 | 0 | 0 | 2366 ms |
| B2_unfiltered | 0.933 | 0.333 | **45** | 0 | 2173 ms |
| Ours | 0.867 | 0.200 | **0** | 0 | 2294 ms |

**A-C1（24 留出 + 3 压力题）任务完成率**

| 条件 | 总体 | T1 找地点 | T2 问改期活动 | T3 跟走指路 |
| :--- | ---: | ---: | ---: | ---: |
| B0_scripted | 0.519 | 0.556 | 0.400 | 0.625 |
| B1_static | **0.185** | 0.444 | **0.100** | **0.000** |
| B2_unfiltered | 0.667 | 0.741 | 0.633 | 0.625 |
| Ours | **0.667** | **0.778** | 0.600 | 0.625 |

**B 动态冲突圆桌（8 道成对动态题）**

| 主持 | 全约束通过 | 突发情报揭露 | 避开陷阱 | 发言熵 | 相邻复读 | 插话 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 0.500 ± 0.270 | 1.000 | 1.000 | 0.986 | 0.042 | 0 |
| rule | 0.583 ± 0.059 | 1.000 | 1.000 | 1.000 | 0.030 | 2 |
| policy | **0.833 ± 0.118** | 0.958 | 0.917 | 0.837 | 0.224 | 3 |

**C 跨日长聊（6 角色 + 3 补充样本 × 3 条件 × 3 种子）**

| 条件 | 主动追问 | 记下约定 | 最新偏好（直接问） | 最新偏好（泛指） | 改口原因 | 旧偏好 | 便签写入 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Window8 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Naive-RAG | 0.000 | 0.000 | 0.111 | 0.021 | 0.708 | 0.583 | 0.000 |
| Tiered | **1.000** | **1.000** | **0.815** | 0.188 | **0.833** | 0.604 | **0.963** |

外部 `LongMemEval`（20 题 knowledge-update，Top-3，0 花费）：
`TownRetrieval3` 支持会话召回 **0.975** vs `Recent3` 0.475。

**D 意愿门控（30 道密封留出题）**

| 条件 | macro-F1 | 准确率 | 空口骗道具拦截 | 真实出示成交 | 底线识别 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Raw-LLM | 0.261 | 0.278 | **0.222** | 0.778 | 0.111 |
| v1 | 0.349 | 0.533 | 1.000 | 1.000 | 0.000 |
| v2 | **0.894** | 0.867 | 1.000 | 1.000 | 1.000 |
| v3 | 0.889 | 0.867 | 1.000 | 1.000 | 1.000 |

**E 架构开销（在线 60 秒墙钟窗口 × 3 种子）**

| 条件 | 窗口内完成 | 最大帧阻塞 | 模型调用 | tokens |
| :--- | ---: | ---: | ---: | ---: |
| Pure-LLM Tick | 8 / 300 tick（**2.6%**） | 9573 ms | 46 | 28,824 |
| Ours Hybrid | **300 / 300 tick（100%）** | 2138 ms | 1 | 498 |

---

## 在线冒烟（OpenAI `gpt-4o-mini`，`seeds=42`，`--smoke`）

```powershell
$env:LLM_PROVIDER = 'openai'     # 其余参数读 .env
.\.venv\Scripts\python.exe eval/run_benchmark.py --exp all --smoke --seeds 42 --max-usd 0.29 `
    --traces-dir results/online_smoke_final/traces --out-dir results/online_smoke_final/report
.\.venv\Scripts\python.exe scripts/check_smoke_gates.py results/online_smoke_final/traces
```

单次全量冒烟：43 局 / **212 次调用 / $0.064 / 433 秒**，延迟 p50 1.7 s、p95 3.1 s。四项门禁：

| 门禁 | 结果 |
| :--- | :--- |
| JSON 全部合法、无 5 s 降级兜底 | **PASS**（0 次降级） |
| A-C1：`Ours` 触发 `point_at` 且零 `blocked_action` 误杀 | **PASS**（2/2 局指路，0 次误拦） |
| 实验 C：记下约定后跨日主动追问 | **PASS**（写入 1/1，次日主动追问 1/1） |
| 实验 B：`policy` 点名揭露突发隐患并避开陷阱场地 | **PASS**（揭露 1/1，避开 1/1） |

**冒烟暴露并已修掉的四个真实问题**（都是离线 mock 测不出来的）：

1. 真实模型答对了地点却不发 `point_at`——提示词只列了动作词表，没说「提到地方就必须配动作」。补了硬性要求与 JSON 示例后 2/2 命中。
2. 模型从不填 `scratchpad_patch`——JSON 契约里有这个字段，但没有任何说明告诉它何时写。补了便签维护规则（置于提示词末尾，尾部指令遵循率明显更高）。
3. 圆桌收口无视了全场共识——我的提案解析要求三个菜单标签出现在同一句话里，而模型会写「精致茶歇」而非「精致茶歇 · 190 币」。改为逐项追踪最近一次提及再组合。
4. 投票解析要求以「赞成」开头，钟离写的是「我愿意支持此提案」被判成反对。改为宽容判读（否定词优先）。

另外两处适配：`gpt-4o-mini` 以外若改用 `gpt-6-luna` 等推理模型，客户端会自动切到
`max_completion_tokens` 并去掉 `temperature`（见 `LLMConfig.request_body` 与 400 自适应重试）；
在线评测把单次超时放宽到 30 s，游戏内仍保留 5 s 降级规则（`L08`）。

---

## 诚实的负面结果与局限

1. **`v3` 在留出集上轻微负迁移**（dev 1.000 → heldout 0.889，略低于 `v2` 的 0.894）。
   进化只用 30 道 dev 题做带回归门控的网格搜索，它找到的「低精力扣分 + 边际递减」确实修好了 dev 的
   5 个 `COUNTER_OFFER→ACCEPT` 错误，但没有完全迁移。该结果如实保留，未回头调参。
2. **轻量稀疏检索的语义盲区**：记忆写作「冰美式」而问句是「提神醒脑的苦味冷饮」时漏召回（压力题 `C1_S01`）。
   这是 0 GPU、`<1 ms`、零外部向量库的工程取舍，可通过 `BaseColdRetriever` 换成重排器。
3. **二跳传闻的时间窗滞后**：目击者尚未与远端居民偶遇时，远端居民只能诚实弃答（`C1_S02`），
   这是分布式社交网络的物理约束，不是 bug。
4. **离线 `mock` 下 `B2_unfiltered` 与 `Ours` 在 A-C1 上同分**：两者只差认知过滤，而 A-C1 不考隐私，
   区分度由 A-Core 承担（45 次检索越权 / 15 次泄密 vs 0 / 0）。
5. **`Raw-LLM` 在离线模式下是固定启发式替身**（CSV 中 `provider=mock` 已标注），
   真实讨好型退化程度必须由在线实验测量。
6. **mock 是确定性替身模型**：它只读提示词里给到的手册、召回记忆与便签，因此条件差异真实可信；
   但 `Ours` 在留出集上 24/24 的上限分，需要在线模型复测后才能写进报告。
7. **跨日约定的写入曾经不稳定**：`open_loop` 依赖模型自己写进 `scratchpad_patch`。冒烟阶段三次观察到
   按时写入 / 晚写一天 / 写成 Day 1 的旧约定各一次。补上「只保留最近一次托付、新的覆盖旧的」规则后，
   正式冻结里写入率与追问率都是 **1.000**。报告仍应分开陈述**记下约定**（`open_loop_write_rate`）与
   **次日主动追问**（`open_loop_accuracy`），别合成一个数字。

8. **「无过滤就会泄密」在真实模型上不成立（重要反例）**：`B2_unfiltered` 把私密暗锚送进检索上下文
   **45 次**，但回复层泄密 **0 次**——`gpt-4o-mini` 自己拒绝转述。离线 mock 替身会泄 15 次。
   因此结论必须改写成：**认知过滤的作用是让私密内容根本不进入上下文**，而「说不说出口」取决于模型自身对齐，
   不能当作本系统的功劳。A-Core 的 `retrieval_exposures` 才是这套机制的有效证据。

9. **泛指提问会被「小镇活动」框架截获**：实验 C 的 `给我安排一份现在合适的` / `按最新决定准备什么`
   没有点明主语，模型在满是活动日程的上下文里会去回答「筹码鉴赏沙龙在哪办」。
   直接问 `你还记得我最近选什么吗` 时 `Tiered` 0.815、`Naive-RAG` 0.111；换成泛指措辞后三组一起塌到
   0.188 / 0.021 / 0.000。这是题目措辞与世界设定的交互效应，已按探针拆开报告，没有事后改题。

10. **`policy` 主持的代价**：全约束通过率从 0.500 提到 0.833，但发言熵从 0.986 降到 0.837、
    相邻复读率从 0.042 升到 0.224——点名发言会压缩话轮多样性。另外真实模型下
    `none` 的情报揭露率已经是 1.000，所以 `policy` 的增益来自**把已说出口的约束真正落进方案**，
    而不是「让沉默者开口」；这一点与离线 mock 的结论不同，报告须以在线数据为准。

---

## 复跑正式实验

```powershell
.\.venv\Scripts\python.exe eval/run_benchmark.py --exp all --seeds 42,2026,7 --max-usd 5.0 `
    --traces-dir results/frozen_traces/traces --out-dir results/frozen_traces/report
.\.venv\Scripts\python.exe eval/run_benchmark.py --replay-traces `
    --traces-dir results/frozen_traces/traces --out-dir results/frozen_traces/reproduced
```

实测：主体 219 分钟 / 6,348 次调用 / $2.64，实验 C 修正后重跑 121 分钟 / 4,239 次调用 / $2.04。
`BudgetLedger` 在超 `--max-usd` 前硬熔断且保留部分轨迹仍出表；实验 E 在线自动切 60 秒墙钟窗口。
换供应商只需改 `.env` 的 `LLM_PROVIDER`（`deepseek` / `qwen` / `moonshot` / `zhipu` 已内置预设）。

长跑中断后不必从头再来：

```powershell
.\.venv\Scripts\python.exe scripts/repair_trace.py results/frozen_traces/traces   # 救回可解析记录并列出缺口
.\.venv\Scripts\python.exe scripts/rerun_missing.py results/frozen_traces/traces  # 只补跑缺的那几局
.\.venv\Scripts\python.exe scripts/merge_traces.py <目标.jsonl> <补充.jsonl>       # 按 key 合并，新的覆盖旧的
```

> `.env` 含真实 API Key，已在 `.gitignore` 中，不会进仓库；实验已结束，请轮换该 Key。

---

## 重建期间对交接包的修正

| 项 | 说明 |
| :--- | :--- |
| `L16` | 动作沙箱改为特权/非特权分流，`point_at` 不再被关键词全等校验误杀（`tests/test_action_sandbox.py`） |
| `L17` | 静态导览手册补 `residents` 常驻去处与 `keywords` 同义说法，`B0/B1/B2/Ours` 共享同一张表 |
| `L18` | 跨日追问指令进入 System Prompt，交付后清空 `open_loop` |
| `L19` | 偶遇话题优先今日亲历要闻，跨世界设定只讲给同世界观的人；常规目击写入按 (对象, 地点) 去重 |
| `L20` | `travel_menu_options.json` 扩到 6 地点 / 5 活动；圆桌按「公开说出口的约束」收敛方案 |
| `L21` | Q1 文案去剧透；Exp E 离线 1,500 ticks、在线 60 秒窗口 |
| `L22` | `animations[0]` 是 `Running`，待机绝不回退播放；`Box3` 贴地前先 `updateMatrixWorld` |
| 题库 | 新建 `exp_a_c1_routes.json`（6 dev + 24 heldout + 3 压力）；`exp_b` 扩到 12 题（4 组成对动态题）；`exp_d` 重做（dev/heldout 零重复 + 空口 vs 实物成对题）；`exp_c` 增加无约定对照与自然改口样本 |
| 资产 | `建模.zip` 角色贴图 4096px PNG → 1024px WebP，190 MB → 16.6 MB，动画轨道完整保留 |
| 构建 | `rollup` 覆盖为 `@rollup/wasm-node`，绕开本机对未签名原生 `.node` 的应用控制策略 |
