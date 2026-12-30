# 海滨假日 · Baia di Flora

<p>
  <img src="frontend-3d/public/ui/avatars/pompom.svg" width="44" alt="帕姆">
  <img src="frontend-3d/public/ui/avatars/herta.svg" width="44" alt="大黑塔">
  <img src="frontend-3d/public/ui/avatars/hutao.svg" width="44" alt="胡桃">
  <img src="frontend-3d/public/ui/avatars/zhongli.svg" width="44" alt="钟离">
  <img src="frontend-3d/public/ui/avatars/aventurine.svg" width="44" alt="砂金">
  <img src="frontend-3d/public/ui/avatars/nicole.svg" width="44" alt="妮可">
</p>

**一款研究 NPC Agent 如何记忆、行动和协作的 3D 浏览器游戏。**

**共同作者**　[Temperature10](https://github.com/Temperature10) · [YanieI](https://github.com/YanieI)

**[90 秒游戏演示 · On My Way](https://github.com/Temperature10/ai-npc-test/releases/tag/demo-90s)**　[下载原片（1080p MP4，187 MiB）](https://github.com/Temperature10/ai-npc-test/releases/download/demo-90s/OnMyWay_90s_EN.mp4)

帕姆刚给你指了路，演示会就换了地点。谁收到了新通知？谁只听过转述？帕姆会主动叫住你，还是让你白跑一趟？

这座海滨小镇上的六位居民各有自己的经历和消息来源。你可以请他们带路、一起调查码头异响、开卡丁车、划船，也可以看他们围坐一桌商量周末行程。打开观察室，还能查看一次回答用到了哪些记忆。

[快速开始](#快速开始) · [第一次试玩](#第一次试玩) · [研究问题与结果](#研究问题与结果) · [智能体架构](#智能体架构) · [在线模式与语义检索](#在线模式与语义检索)

**独立实验 · [炉火镇 Mindcraft](hearth-town/)**　用「从零开始烧一块木炭」演示动态工具路由和局部规划。附 26 项离线检查，可单独运行。

## 快速开始

建议先用**离线模拟模式**试玩。对话由本地程序模拟，无需 API Key，也不会调用付费模型。首次安装依赖需要联网，角色模型和贴图已随仓库提供。

准备 **Python 3.11+**、**Node.js 22 或 24**（含 npm），以及支持 **WebGL 2** 的桌面浏览器。可直接[下载 ZIP](https://github.com/Temperature10/ai-npc-test/archive/refs/heads/main.zip) 并解压，或用 Git 克隆项目。

```sh
git clone https://github.com/Temperature10/ai-npc-test.git
cd ai-npc-test
```

**Windows · PowerShell**　进入能看到 `风帆港试玩.cmd` 的目录，运行以下命令。首次启动会通过 `py -3` 创建虚拟环境，安装依赖并构建前端。

```powershell
.\风帆港试玩.cmd --offline
```

**macOS / Linux**　在项目根目录运行以下命令。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.harbor.play --offline
```

启动器会自动打开浏览器，无需另开前端服务。如果网页没有打开，请复制终端打印的地址，离线默认是 [http://127.0.0.1:8147/3d/harbor/](http://127.0.0.1:8147/3d/harbor/)。保留终端窗口，结束时按 `Ctrl+C`。**刷新页面或开新一局会重置试玩进度。**

## 第一次试玩

### 帕姆会更正旧地址吗？

1. 默认委托是「潮汐演示会」。在帕姆身边按 `F` 询问地点，他会指向科研工坊。
2. 看到「工坊来信」后，在帕姆身边按 `N` 让他签收。默认种子 `42` 下，帕姆会把会场更正为露台茶座。
3. 按 `F` 自动前往新会场，到达后再按 `F` 签到。拿到签到章后，按提示返回帕姆身边提交回执。
4. 按 `L` 打开「小镇观察室」，查看「最近的对话和行动」。还可以在「三组对照回放」里选「旧通知迟到」，对比脚本、静态简报和状态检索的回答与路线。

### 五个人都同意，方案就能执行吗？

按 `G` 打开圆桌，选「历史回放 · 五席」中的 **S08-2「开船前的座位费」**，点击「跳至表决」，依次切换三种主持方式。

**三组都是 5 票赞成，只有一组满足所有人的要求。** 无主持和模型主持组选择游艇。190 币的茶歇加上 12 币的座位费，人均 202 币，超出妮可的 200 币预算。规则主持组选择露台，人均 198 币，刚好过关。

[离线启动后直达这场表决](http://127.0.0.1:8147/3d/harbor/?replay=S08-2&arm=M0&at=vote) · 历史回放不调用模型。切换到「实时讨论」后，由四位旅客投票，帕姆可担任主持人，不参与投票。

<details>
<summary>查看常用按键</summary>

| 按键 | 操作 |
| --- | --- |
| `WASD` / `Shift` | 移动 / 快跑 |
| 点击画面 / 移动鼠标 / 滚轮 | 进入视角控制 / 环顾 / 缩放 |
| 按住 `Alt` / `V` / `Esc` | 显示鼠标 / 切换视角 / 退出当前交互 |
| `E` / `F` / `N` | 自由交谈 / 推进委托 / 签收工坊来信 |
| `M` / `J` / `B` | 地图 / 委托手帐 / 背包 |
| `T` / `R` | 选择车船或前往停靠点 / 按提示上下车船或入座 |
| `G` / `L` / `P` | 圆桌 / 观察室 / 画质设置 |

</details>

## 研究问题与结果

项目围绕香港中文大学（深圳）NLP 课程的两个方向展开，分别研究 **C1 动态导航**与 **C18 多智能体协商**。我们还单独测试了角色知识检索、长期陪伴和规则遵循。

### 离线复算 · Reproduce Tables 1–3

[下载复算包（analysis-offline.zip）](https://github.com/Temperature10/ai-npc-test/releases/download/report-v1/analysis-offline.zip) · [版本说明与 SHA-256](https://github.com/Temperature10/ai-npc-test/releases/tag/report-v1)

主分支提供游戏和[演示回放](data/replays)。观察室的三组路线是开发样例。复算论文结果请下载上面的独立附件，解压后进入 `analysis` 文件夹，用 Python 3.10 或更新版本运行以下命令。无需安装游戏、第三方库或配置 API Key。

```sh
python reproduce.py
python verify_paths.py
```

第一条命令核验输入并重建 11 份 CSV 和论文三张表的 LaTeX 数据。第二条命令独立检查 180 趟首次留出导航和 870 个圆桌终案。复算使用已有记录，不重新调用模型。附件含已使用的留出题和答案，新一轮盲测应另选未见场景。

**English.** Download the ZIP asset above and run these commands in its `analysis` directory with Python 3.10+ (standard library only). The first command rebuilds Tables 1–3 from the frozen observations. The second checks recorded routes and decisions. The original C1/C18 runs used `deepseek-flash` at temperature 0.2. Dense C1 retrieval used `BGE-small-zh-v1.5`. See `analysis/protocol.md` for the splits, model settings and scoring criteria.

### C1 · 目的地变化后，NPC 还能带对路吗？

在同一张地图上，我们让 NPC 处理活动别名、旧通知迟到和途中改址。评分同时检查指路内容、实际动作和到达记录。带路任务还要求 NPC 与跟随的玩家共同抵达。

| 完成趟数 | 规则脚本 | 静态手册 LLM | 全量日志 LLM | 状态感知检索（Hybrid RAG） |
| --- | ---: | ---: | ---: | ---: |
| 首次留出测试（v4） | 60/60 | 36/60 | 未参与首测 | 58/60 |
| 复杂带路开发集（v8） | 240/240 | 43/240 | 214/240 | 237/240 |

规则脚本在固定地图与活动词典上完成了所有行程。静态手册组看不到新公告，因此它与检索组的差距还包含了信息可见性的影响。

更公平的对照是全量日志组与状态感知检索组，两组都能获取最新公告。在复杂带路开发集上，检索组多完成 **23 趟**，每趟平均消耗 **1,323 Token**，全量日志组为 **8,453 Token**。我们用这批题迭代过策略，结果能否推广到新地图还有待验证。

### C18 · 主持人能帮五位 NPC 达成可行的共识吗？

每个场景固定议题、初始投票和座次，分别测试无主持、规则主持和模型主持。五人独立投票后，程序另行检查预算、地点和活动限制。下表只统计五人都赞成且通过检查的方案。

| 可行且全票通过的场次 | 无主持 | 规则主持 | 模型主持 |
| --- | ---: | ---: | ---: |
| 常规场景 | 35/50 | 41/50 | 41/50 |
| 高冲突场景 | 114/240 | 117/240 | 113/240 |

在高冲突评测集中，每组 240 场，有 210 场设有指定异议，另 30 场为对照。回应率只统计有指定异议的场次，方案的可行全票率按全部 240 场计算。三组合计 469 个全票方案里有 **125 个仍违反硬条件**。两轮中，模型主持组回应关键异议的比例都略高于规则组，但差值的 95% 置信区间均包含零，也没有带来更多可行的全票方案。

### 角色知识检索、长期陪伴与规则遵循

| 问题 | 观察结果 |
| --- | --- |
| **B · 聊天时能想起相关经历吗？** | 在 90 道有依据的问题上对比 7 种检索器。为追问补全上下文、按主体与来源分配名额后，背景增强混合检索的证据覆盖率（Recall@3）从 82.04% 升至 98.33%。 |
| **D · 改约或取消后，NPC 还会按旧约行动吗？** | 原约与变更两个分支都正确才算通过。在历史可完整读取时，基础检索通过 5/6 组，长上下文与完整记忆各通过 3/6 组。样本仅覆盖六位角色。 |
| **E · 大黑塔能按规则批准设备使用请求吗？** | 让模型识别请求、程序核验资格。相比纯 LLM 决策，越权承诺从 6/96 降至 0/96，成功办理的合格请求从 81/96 升至 95/96。两组均无违规交付。 |

## 智能体架构

[React + Three.js 客户端](frontend-3d/src/harbor) 负责画面与操作，通过 HTTP 和 WebSocket 连接 [FastAPI 游戏服务](backend/harbor/server.py)。在线模式下，六位居民共用一个模型，各自维护记忆、日程与目标。

```mermaid
flowchart LR
    A["亲历、公告与转述"] --> B["个人记忆"]
    B --> C["可见性与版本检查"]
    C --> D["按当前任务检索"]
    D --> E["生成回复与行动意图"]
    E --> F["本地校验与执行"]
    F -->|实际结果| B
```

- **消息如何传播**　[居民交谈](backend/harbor/social.py)后，说话人记下自己说过什么，听者保存带来源的转述。[个人记忆](backend/harbor/knowledge.py)按角色、听众和公告版本过滤，转述不会自动变成正式通知。
- **记忆如何影响选择**　[轻量 RAG](backend/harbor/hybrid.py)结合最近对话检索角色背景和本局事件，优先提供与当前任务相关的有效通知。[自主规划](backend/harbor/planning.py)引用具体经历，执行前复查依据是否有效、目的地是否可达。
- **意图如何变成动作**　在线对话中，LLM 输出包含台词、动作和目标的结构化意图，[本地程序](backend/harbor/voices.py)检查动作权限与目标。游戏引擎负责 [A* 寻路](backend/harbor/map.py)、[委托签到](backend/harbor/quests.py)与[设备交付](backend/harbor/exchange.py)。口头答应借出设备不会直接改变背包。
- **群体如何做决定**　[圆桌模块](backend/harbor/council.py)从公开发言中记录分歧，安排主持干预、提案和独立投票。最终方案还要逐项核对每位参与者的硬条件。

想自己做对照，可以按 `L` 进入观察室，保持任务种子不变，更换检索策略后点击「开新一局」。向同一位居民提同一个问题，比较两次召回的证据和最终动作。

## 在线模式与语义检索

### 接入 DeepSeek

先完成上面的依赖安装，再将项目根目录下的 [`.env.play.example`](.env.play.example) 复制为 `.env.play`。已有配置时跳过复制。仅在本机填写 `LLM_API_KEY`，或留空该项并设置 `LLM_KEY_FILE` 指向仓库外的密钥文件。请勿提交密钥。

| 系统 | 首次复制配置 | 填好密钥后启动 |
| --- | --- | --- |
| Windows PowerShell | `Copy-Item .env.play.example .env.play` | `.\风帆港试玩.cmd` |
| macOS / Linux | `cp .env.play.example .env.play` | `python -m scripts.harbor.play`（在虚拟环境中） |

在线默认地址为 `http://127.0.0.1:8148/3d/harbor/`。

> 在线模式会产生 API 费用。玩家对话、街头闲聊、自主规划和实时圆桌都可能调用模型。示例中的 `LLM_MAX_USD=0.05` 是单个服务进程的预估美元预算，所有标签页共用，重启服务后重新计数。按 `L` 可查看用量、暂停闲聊与新规划。

### 启用本地 BGE 向量（可选）

默认选择「轻量混合 RAG」。没有本地向量模型时，游戏仍可使用词频检索。若要结合 BM25 和语义相似度，先关闭服务，在项目根目录执行以下命令。

```powershell
# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements-embedding.txt
.\.venv\Scripts\python.exe -m scripts.harbor.setup_embedding
```

```sh
# macOS / Linux，先激活虚拟环境
. .venv/bin/activate
python -m pip install -r requirements-embedding.txt
python -m scripts.harbor.setup_embedding
```

安装脚本从 Hugging Face 下载固定版本的 BGE-small-zh-v1.5 并校验文件哈希。重启后按 `L`，确认「本局检索」显示「本地语义向量」。此功能不需要 DeepSeek 密钥。

<details>
<summary>启动排查</summary>

- Windows 找不到 `py` 时，如果 `python --version` 显示 Python 3.11 或以上，可先运行 `python -m venv .venv`，再运行 `.\风帆港试玩.cmd --offline`。
- 端口被占用时，可在启动命令后追加 `--port 8150`，使用终端打印的新地址。
- 只想检查依赖和网页资源，可运行 `.\风帆港试玩.cmd --offline --check`。要重新构建前端，可用 `.\风帆港试玩.cmd --offline --rebuild`。macOS / Linux 可在 `python -m scripts.harbor.play --offline` 后追加相同参数。

</details>

## 地图与开源项目

[港口地图](data/harbor/map_grid.json)取材于意大利波托菲诺，地图数据来自 [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，采用 ODbL。

项目复用了 Generative Agents、AI Town、ai-npc-world 和 AgentBench 的部分实现。详见[代码来源与版本](frontend-3d/public/credits/harbor/sources.json)、[许可与素材说明](frontend-3d/public/credits/harbor)和[游戏资源](frontend-3d/public/assets)。第三方角色和素材权益归各自权利人所有。
