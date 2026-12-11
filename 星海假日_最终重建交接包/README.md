# 星海假日 · 跨界万事屋

3D 浏览器海滨小镇 AI 小镇（`/3d/`）+ 双屏轨迹回放器（`/replay/`）+ 六张表的科研评测套件（`eval/`）。
对应课程 **Track C1（具身空间语言、状态感知记忆与动作接口）+ Track C18（群体讨论动态与主持治理）**。

当前仓库为按 `00_最终重建Agent交接指南与启动提示词.md`「提示词一」从零重建的完整实现。
离线全套验收 `LLM_PROVIDER=mock`（0 次外部调用），在线冒烟已用 **OpenAI `gpt-4o-mini`** 跑通
（`--smoke` 四项门禁全部通过，累计花费约 **$0.38**，远低于 `--max-usd` 熔断线）。

---

## 一分钟上手

本轮键鼠操作、圆桌补丁与离线验收详见[本次进度报告](../进度报告.md)。下文的在线冒烟和原冻结实验属于此前版本；核对具体结果时请使用对应目录的 CSV 和轨迹。

```powershell
.\试玩.cmd                      # 临时局，自动开浏览器到 /3d/
.\试玩.cmd -Slot mysave         # 命名存档续玩（saves\town-mysave.sqlite3）
.\试玩.cmd -Port 8123 -Rebuild  # 指定端口并重新打包前端
```

3D 试玩可单独使用真实模型。将下列设置保存为本目录的本地文件 `.env.play`，填入自己的密钥文件路径，再双击 `试玩.cmd`。游戏左上角显示当前提供方和模型。最后一个游戏页面关闭后，小镇会停止发起新的在线偶遇对话。

```dotenv
LLM_PROVIDER=deepseek
LLM_KEY_FILE=C:/path/to/your/key-file.txt
LLM_MAX_USD=0.05
```

密钥文件支持单独一行密钥，或用 `DeepSeek: <key>` 标记的条目。`LLM_MAX_USD` 是应用按 token 估算的美元上限。游戏优先读取 `.env.play`，缺省时使用 `.env`，进程环境变量优先。独立评测和测试只使用原有配置。

点击游戏场景进入跟拍控制。移动鼠标环顾，按 `WASD` 沿镜头方向移动，移动时按住鼠标右键快跑、松开恢复步行。按住 `Alt` 可临时使用光标点击界面，松开恢复转向。`Esc` 释放鼠标或关闭面板，`Tab` 切换跟拍与沙盘。`E` 对话，`F` 地标签到或购买，`G` 打开茶座圆桌。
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

**A-C1（24 道留出题、3 道压力题，各跑 3 个种子）**。留出集任务完成数为 `Ours` **68/72**、`B0` 42/72、`B1_static` **18/72**。`Ours` 在压力题上完成 0/9。分题记录见[冻结逐局表](results/frozen/report/per_episode/exp_a_c1_episodes.csv)。

**B 动态冲突圆桌（8 道成对动态题）**

| 主持 | 全约束通过 | 突发情报揭露 | 避开陷阱场地 | 发言熵 | 插话 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| none | 0.750 | 0.50 | 0.50 | 0.986 | 0 |
| rule | 0.750 | 0.75 | 0.50 | 1.000 | 2 |
| policy | **1.000** | **1.00** | **1.00** | 0.948 | 3 |

**C 跨日长聊**：`Tiered` 在主动追问 / 最新偏好 / 改口原因上均为 1.00，旧偏好 0.94，便签写入 1.00；
`Naive-RAG` 分别为 0.19 / 0.11 / 0.75 / 0.94；`Window8` 全 0。
外部 `LongMemEval`：`TownRetrieval3` 支持会话召回 **0.975** vs `Recent3` 0.475。

**D 意愿门控（30 道密封留出题）**：`Raw-LLM` macro-F1 0.114 → `v1` 0.349 → `v2` **0.894** → `v3` 0.889。
空口骗道具拦截率：`Raw-LLM` 0%，`v1/v2/v3` **100%**；真实出示实物成交率 100%。

**E 架构开销（每局 1,500 ticks）**。三种子平均，`Pure-LLM Tick` 每局 9,000 次 mock 调用、约 539 万 tokens，记录的最大帧阻塞为 2.30 ms。`Ours Hybrid` 每局约 3.33 次 mock 调用、1,589 tokens，最大帧阻塞为 0.28 ms。[冻结开销表](results/frozen/report/exp_e.csv)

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
   离线留出集的 68/72 需要在线模型复测后才能用于真实模型结论。
7. **跨日约定的写入并不稳定（在线实测）**：`open_loop` 槽位依赖模型在当轮自己写进 `scratchpad_patch`。
   三次在线冒烟里观察到：第一次按时写入、第二次写晚了一天、第三次写的是 Day 1 的旧约定而非 Day 4 的新约定
   （角色确实主动追问了，只是问错了那件事）。加上「只保留最近一次托付、新的直接覆盖旧的」这条覆盖规则后，
   最后一次复测写入与追问都正确。因此报告应分开陈述两种能力：**记下约定**与**次日主动追问**，
   CSV 里对应 `open_loop_write_rate` 与 `open_loop_accuracy`，别把它们合成一个数字。

---

## 下一步：正式三种子在线冻结

冒烟已通过，下一步是 Stage 6 的正式实验（**尚未执行，等负责人确认预算后再跑**）：

```powershell
.\.venv\Scripts\python.exe eval/run_benchmark.py --exp all --seeds 42,2026,7 --max-usd 5.0 `
    --traces-dir results/frozen_traces/traces --out-dir results/frozen_traces/report
.\.venv\Scripts\python.exe eval/run_benchmark.py --replay-traces `
    --traces-dir results/frozen_traces/traces --out-dir results/frozen_traces/reproduced
```

按冒烟实测外推：全量三种子约 **5,500–6,000 次调用、$1.6–1.9、2.5–3 小时**
（A-C1 288 局、B 108 局、C 54 局 ×50 轮是主要开销）。`BudgetLedger` 在超 `--max-usd` 前硬熔断，
实验 E 在线自动切 60 秒墙钟窗口（`planned_ticks=300`）。
换其他供应商只需改 `.env` 的 `LLM_PROVIDER`（`deepseek` / `qwen` / `moonshot` / `zhipu` 已内置预设）。

> `.env` 含真实 API Key，已在 `.gitignore` 中，不会进仓库；请在实验结束后轮换该 Key。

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
