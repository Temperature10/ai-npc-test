# 炉火镇 · 动态工具路由与局部 Planner

玩家让 Andy「从零开始烧一块木炭」时，模型可以提交成品和数量。程序根据背包、可见设施和采集许可选择下一步，每个动作结束后都用实际库存更新计划。这套实验独立运行，不改变海滨小镇的启动流程。

## 快速验证

准备 Git、Node.js 22（本地验证版本 22.24.0）和 npm。在本仓库根目录执行以下命令。首次拉取 Mindcraft 和安装依赖需要联网。

```sh
cd hearth-town
git clone --no-checkout https://github.com/mindcraft-bots/mindcraft.git mindcraft
git -C mindcraft checkout --detach a678dd2a9a63a701b5b6de41af6f2fc021310947
cd mindcraft
npm install
cd ..
node check.cjs
```

已有对应版本和依赖时，可以把环境变量 `MINDCRAFT_DIR` 指向该 Git 工作目录，直接在本目录运行 `node check.cjs`。脚本核对提交和受跟踪文件，只将受跟踪的源码复制到临时目录，通过目录联接或符号链接复用本机依赖。若本机无法安装原生依赖，请参考 [Mindcraft FAQ](https://github.com/mindcraft-bots/mindcraft/blob/a678dd2a9a63a701b5b6de41af6f2fc021310947/FAQ.md)。

**离线检查共 26 项**，包括 [16 项工具路由与联合执行检查](test/test.mjs) 和 [10 项规划回归检查](test/regression.mjs)。检查使用真实的 Agent 消息循环、提示词、命令解析、1.21.6 数据和部分技能实现，模拟模型输出、游戏交互与动作调度。检查过程不需要游戏服务器、账户或模型密钥，结束后清理临时副本。

如需单独查看应用改动后的 Mindcraft，在本目录运行 `node install.cjs`。它会把独立副本保留在 `runtime/` 下并打印路径。启动客户端与连接服务端仍按[上游运行说明](https://github.com/mindcraft-bots/mindcraft/tree/a678dd2a9a63a701b5b6de41af6f2fc021310947#install-and-run)配置。不要将密钥和运行记录提交到仓库。

## 一条指令怎么执行

以离线用例为例，Andy 初始背包为空，附近有可采的树和空熔炉，玩家允许采木。

| 阶段 | 实际处理 |
|---|---|
| 选择入口 | 工具路由按当前请求筛选候选。模型在可用工具中选 `produce`，提交 `item=charcoal, count=1`。数量表示新增成品件数。 |
| 查询配方 | 生产入口先查询材料、燃料和设施。规划器保留一块原木作为原料，另外一块用于燃料。 |
| 执行与更新 | 调用采集技能。检查背包已增加两块原木，再检查熔炉并启动熔炼。 |
| 核对结果 | 背包实际净增一块木炭才报告成功。若还有交付步骤，把库存和增量交回 ReAct。 |
| 无法继续 | 若只允许使用背包且只有一块原木，返回 `MISSING_MATERIAL`，不消耗库存。 |

如果玩家只问「木炭怎么做」，`recipeInfo` 提供只读查询，并限制本轮后续写入。导航、普通查询和其余任务继续使用原有 ReAct 循环。

## 从代码读起

| 入口 | 职责 |
|---|---|
| [adapter.cjs](adapter.cjs) · [install.cjs](install.cjs) | 针对固定上游提交，一次性修改临时副本中的命令注册、提示词、消息循环和技能调用。每个修改点都检查匹配次数。 |
| [catalog.cjs](catalog.cjs) · [工具目录](data/catalog.json) | 将原有合成与熔炼的检索信号映射到 `produce`，将配方查询映射到 `recipeInfo`，合并后再排名。 |
| [router.mjs](src/fusion/router.mjs) · [context.mjs](src/fusion/context.mjs) | 结合 BM25、向量相似度与 RRF 排序。按库存和上一动作调整候选，允许 `searchTools` 在授权范围内补充工具。执行时再次检查可见性。 |
| [plan.mjs](src/production-v2/plan.mjs) · [recipe.mjs](src/production-v1/recipe.mjs) · [split.mjs](src/production-v1/split.mjs) | 反查配方，递归计算材料、合成批次和剩余库存，尝试分批选料并区分原料和燃料。 |
| [runtime.mjs](src/production-v2/runtime.mjs) | 处理委托、检查权限、调用本地技能，按库存变化生成回执或将未解决条件交回模型。 |

## 实验边界

- 本目录包含固定工具向量和[两条测试输入](test/fixtures/)。运行时复用示例检索的查询向量，缺失或不匹配时可使用词法检索。模型是否选对工具、真实延迟、Token 开销与整场成功率需要另做在线对照。
- 局部规划每轮最多执行十步，覆盖受支持的合成、熔炼和有限采木。它没有通用采矿、自建设施或任意目标的最优规划。通用 Verifier 和 Recovery Manager 未接入。
- `production-v1` 只包含依赖查询和分批计算。旧委托执行器、评测答案、运行日志、游戏存档和模型密钥都不属于运行依赖。

本实验基于 [Mindcraft](https://github.com/mindcraft-bots/mindcraft/tree/a678dd2a9a63a701b5b6de41af6f2fc021310947) 开发，保留[上游 MIT 许可声明](MINDCRAFT-LICENSE.txt)。
