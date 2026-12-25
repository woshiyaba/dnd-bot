# 雪夜酒馆

一场发生在暴风雪里的 1～4 人 PC 网页冒险。商人在等人举杯，侍者袖口有玻璃反光。巡夜人十二分钟后赶到。你可以拿走杯子，调查柜台，劝商人别喝，或者先找到后门的路。

游戏只有一张地图。战斗时人物在原地掷先攻，之前拿走的东西、打开的门和认出的线索都会保留。每人只看见自己的见闻。参见[四人同屏实测](docs/雪夜酒馆四人同屏.png)，图中展示了缺少模型配置时的提示。

## 启动

使用 Python 3.13、uv、Node.js 和 npm。在仓库根目录运行以下命令。首次配置时复制示例，已有 `.env` 请直接编辑。

```sh
uv sync --locked
cp -n .env.example .env
```

在本机 `.env` 里填入可用的 OpenAI 兼容服务。使用示例服务时填写 `LLM_PROVIDER_DEEPSEEK_API_KEY`，并按账号可用模型设置 `LLM_MODELS` 和 `LLM_FAST_MODEL`。换服务时同步修改 `LLM_PROVIDERS` 与对应的 `LLM_PROVIDER_<名称>_BASE_URL`、`LLM_PROVIDER_<名称>_API_KEY`。模型名格式为 `供应商/模型ID`。意图解析、自主决策、个人叙述默认使用同一个模型，也可用示例里的三个变量分开指定。真实调用会产生模型费用。

```sh
(cd front/pc-dnd-bot && npm ci && npm run build)
uv run --locked python main.py
```

打开 [本机酒馆](http://127.0.0.1:32388/)。开发时可在前端目录另开 `npm run dev`，详见 [PC 操作说明](front/pc-dnd-bot/README.md)。

- 房主建房选角，把六位房间码交给同伴，等全员进大厅后开始。单人可以直接开始。每个玩家用独立的浏览器身份。
- WASD 移动，鼠标选择，E 互动，空格观察，B 打开背包。点「角色」回看已掌握的调查线索。进入战斗后按先攻行动，在「行动」中选择攻击或技能。
- 直接操作、规则检定和掷骰由服务器结算。自由输入、角色自主行动和叙述依赖真实模型。缺少配置时依然能操作地图，遇到 AI 回合会停在该回合并显示错误。补齐首次配置后点击「重试」。成功加载过模型后要修改配置，需要重启服务。
- 同一角色最后一个标签页断开后，若有队友在线，AI 拥有该角色的完整行动权。重连立即收回控制，已发生的结果保留。全员离线暂停。
- 单进程内存房间，重启会丢失本局。只保留本机最近一次进入房间的恢复凭据。每局独立，旧剧本和存档不会导入。

## 验证

```sh
uv lock --check
uv run --locked python -m unittest discover -s test -p 'test_*.py'
uv run --locked black --check src test main.py
(cd front/pc-dnd-bot && npm run lint && npm run build)
```

配置模型后，另行运行 `uv run --locked python -m test.live_tavern`。它会在独立房间尝试拿杯劝阻、原地开战、离线托管，打印耗时、事件及杯子归属。该命令调用真实模型，常规离线测试不会触发。

## 代码入口

- [世界协议](docs/世界协议.md)说明房间、行动、个人视图与实时同步。
- [世界引擎](src/world/engine.py)结算动作，[酒馆](src/adventures/snow_tavern.py)定义布局、人物、时刻和结局。[战斗](src/combat/encounter.py)持有先攻、敌对关系与行动预算。
- [房间调度](src/services/game.py)处理时钟、托管、重连和模型调用。[AI](src/dm/agent.py)读取个人视图并提出行动，不能直接指定伤害、改写物品归属或替别人喝酒。
- [文档目录](docs/README.md)区分当前契约和历史资料。
