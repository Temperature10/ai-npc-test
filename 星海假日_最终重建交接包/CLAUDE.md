# CLAUDE.md — Claude Code 项目上下文与 3D 视觉交互开发指南

请首先完整阅读根目录下的 **`00_最终重建Agent交接指南与启动提示词.md`**、**`AGENTS.md`**、**`从零重建执行大纲.md`** 与 **`实验完整方案与评测协议.md`**，其中定义了全部系统架构、双轨委托玩法、接口 JSON 契约与 `L01–L22` 防护红线。

---

## 3D 游戏界面、真实模型加载与科研回放规范（`frontend-3d/`）

1. **米哈游假日二次元毛玻璃 UI 质感（拒绝简陋黑白后台框）**：
   * **配色体系**：采用清爽通透的海岛假日毛玻璃风格——深海蓝半透明底板（`rgba(18, 26, 42, 0.82)` + `backdrop-filter: blur(12px)`）、暖白圆角卡片、鎏金高亮边框（`#E6C35C`）与角色专属主题色徽章（头像优先使用 `data/avatars/` 下的角色 SVG）。
   * **万事屋公告板双页签**：支持清晰切换「主线委托（Q1–Q4）」与「假日寻访支线（S1–S3）」，支线问路获得 `point_at` 时提供清晰的世界空间方向指引与抵达地标后的签到按钮。
2. **右侧【小星书 & 科研脑内透视台（Agent Inspector）】双标签**：
   * `小星书 Tab`：展示带真实突发事件与地标标签的二次元社区动态卡片；
   * `脑内透视 Tab`：用绿标展示 `✅ [已召回记忆 + 混合得分]`、红标展示 `🚫 [认知权限沙箱拦截原因]`、常驻便签四槽位实时状态，以及可视化的 **意愿净得分公式计算条（`ACCEPT / COUNTER_OFFER / REFUSE / HARD_REFUSE`）**。
3. **真实 3D 建模（`建模.zip`）接入、防原地跑步铁律与回放器（`L13` & `L22`）**：
   * 毛玻璃 HUD 位于 `frontend-3d/public/ui/`；独立双屏轨迹回放页位于 `frontend-3d/replay/`（入口 `/replay/`，支持单轨或双轨并排 `1×/2×/4×` 倍速同步对照，无需 WebGL 即可独立打开）。
   * 3D 场景使用 `Vite + React 18 + @react-three/fiber + @react-three/drei + @react-three/rapier`，加载 `建模.zip` 解压后的海岛环境 `starsea_island_environment.glb` 与 6 座地标 `<id>.glb`（严格读取 `landmark_calibration.json` 校准位置、宽度缩放与旋转角）。
   * 5 个 Meshy 角色模型（`zhongli, hutao, herta, nicole, aventurine`）执行 `THREE.Box3` 贴地（`y=0`）与 `1.5m` 身高归一化。**注意它们 `animations[0]` 均为 `Running`，待机 `idle` 严禁回退播放 `Running`**（详见 `00_最终重建Agent交接指南与启动提示词.md` 的 `L22` 轨道映射表）；尚无 `.glb` 的 `pompom`、`bangboo`（`1.0m` 身高对齐柜台）和 `player` 自动渲染精致的程序化 Q 版小人并支持后续同名 `.glb` 即插即用。
