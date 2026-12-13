# 海滨假日 · Baia di Flora

在海港广场找到帕姆，问问今天的潮汐演示会在哪里。路上留意新公告，活动可能临时改址。你可以让居民带路，和他们开卡丁车、乘船，或坐下来聊一会儿。六位居民各自保留亲历和听来的消息，晚上还可以在圆桌讨论行程。

## 快速试玩

准备 Python 3.11+、Node.js 22 或 24 和带 WebGL 2 的桌面浏览器。首次启动会安装依赖并构建网页，需要联网。游戏直接读取仓库里的模型和贴图，无需另下建模包或安装 Blender。

**Windows 离线试玩**　解压或克隆仓库后，在项目根目录打开 PowerShell，运行以下命令。无需 API Key，角色使用本地模拟对话。

```powershell
.\风帆港试玩.cmd --offline
```

**DeepSeek 在线试玩**　将根目录下的 `.env.play.example` 复制为 `.env.play`，只在本机填写自己的 `LLM_API_KEY`，确认 `LLM_MAX_USD` 的值后双击 `风帆港试玩.cmd`。也可将密钥留空，另设 `LLM_KEY_FILE` 指向仓库外的私人密钥文件。

在线模式下，玩家对话、居民闲聊和圆桌讨论会调用付费 API。示例的 0.05 美元是单个服务进程的预估预算，所有标签页共用，重启后重新计数。可在观察室调整或关闭街聊。请勿提交本机配置或密钥。

启动器会打开默认浏览器。也可以把终端打印的地址复制到 Edge，通常为 [离线入口](http://127.0.0.1:8147/3d/harbor/) 或 [在线入口](http://127.0.0.1:8148/3d/harbor/)。试玩期间保留终端窗口，用 `Ctrl+C` 关闭服务。刷新网页会开始新的一局。

### macOS / Linux

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.harbor.play --offline
```

在线模式按上文配置密钥，去掉 `--offline` 即可。首次启动自动执行 `npm ci` 和 `npm run build`，不需要另开前端服务。

## 操作

| 按键 | 操作 |
| --- | --- |
| WASD · Shift | 移动、快跑 |
| 点击画面 · 移动鼠标 · 滚轮 | 进入视角控制、环顾、缩放 |
| 按住 Alt · V | 唤出鼠标、切换视角 |
| E · F | 与附近角色交谈、推进当前委托 |
| M · J · B | 地图、委托、背包 |
| T · R | 车船寻路、按场景提示上下车船 |
| G · L | 圆桌、观察室 |

## 可选的本地语义检索

基础版可直接使用词法检索。若需要 BGE 语义向量，在已激活的项目虚拟环境中运行下列命令，然后重启游戏。安装脚本会从 Hugging Face 下载指定版本的权重并校验哈希。

```sh
python -m pip install -r requirements-embedding.txt
python -m scripts.harbor.setup_embedding
```

## 游戏文件与来源

- [3D 客户端](frontend-3d/src/harbor) 包含海港、角色交互、驾驶和圆桌界面。[运行时资源](frontend-3d/public/assets) 包含角色骨骼、动画、场景和材质。
- [游戏服务](backend/harbor) 负责 NPC 感知与记忆、行动校验、导航和群体协商。[数据](data) 包含地图、角色、委托，以及观察室和圆桌可直接播放的公开片段。
- 港口地图依据 [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright) 的波托菲诺数据制作，地图数据采用 ODbL。开源代码、材质和对应许可见 [来源清单](frontend-3d/public/credits/harbor)。第三方角色和素材权益归各自权利人所有。
