# Repository Guidelines

## Project Structure & Module Organization

Python 3.13 with FastAPI serves the React/Vite PC client in `front/pc-dnd-bot/`. `src/app.py` mounts the room and WebSocket routers from `src/api/`. Input contracts are in `src/schemas/`. `src/services/` owns room membership, the clock, connections, and model scheduling.

`src/world/engine.py` is the authority for game state. The single adventure is `src/adventures/snow_tavern.py`. Combat in `src/combat/` uses the same actors and map. Character creation and rules use `src/character/` and `src/model/`. See `docs/世界协议.md` for the protocol. Historical materials in `canon/` are not loaded by the server.

## Build, Test, and Development Commands

- `uv sync --locked` installs Python dependencies.
- In `front/pc-dnd-bot`, use `npm ci`, `npm run dev`, `npm run build`, and `npm run lint`. Build before starting the backend to serve the PC app on the same port.
- `uv run python main.py [--debug]` starts FastAPI on port `32388`.
- `uv run python -m unittest discover -s test -p "test_*.py"` runs offline unit and contract tests.
- `uv run python -m test.live_tavern` explicitly exercises real, billable model calls in separate rooms.

## Runtime Configuration & Safety

Copy `.env.example` to `.env` on first setup. Configure `LLM_PROVIDERS`, provider base URLs and API keys, `LLM_MODELS`, and `LLM_FAST_MODEL`. The optional role overrides are `ACTION_COMPILER_MODEL`, `DM_DECISION_MODEL`, and `DM_NARRATION_MODEL`.

Rooms live in one process and are lost on restart. Never commit credentials, `.env`, virtual environments, `node_modules`, or build output.

DM decisions and narration must use a real LLM and fail visibly on configuration, call, or parse errors. Never add mock, heuristic, template, or offline-DM fallbacks. Hit, damage, HP, initiative, and checks belong to the engine.

## 世界交互与行动原语

**角色提出行动，引擎裁定结果，角色根据自己能感知的信息继续决策。** 以下约束适用于新增或修改的玩法，示例不代表已实现的接口。

### 玩家和 AI 共用行动规则

- 行动原语是引擎能独立校验和结算的一步操作，如移动、拿取、倾倒、递交、攻击。键鼠操作、玩家自由输入和 AI 决策最终都提交角色行动，明确行动者、目标和必要参数。
- 服务端校验发起者能否控制该角色。同等条件下，玩家、NPC 和怪物遵循相同的距离、能力、资源、时机与检定规则。控制来源不赋予额外权限。
- 移动、开门等规则明确的操作直接交给引擎，无须等待模型。自由表达由真实 AI DM 理解并拆解为合法行动。遇到现有原语无法直接表达的创意行动，DM 可提议检定和规则允许的效果，交给引擎校验。无法结算时明确说明限制，禁止用叙述宣告成功。
- 优先按物体属性组合通用行动。例如“给商人下毒”可拆为向酒杯倾倒毒药、递杯、劝饮。商人是否喝酒由商人决定。每一步执行前按最新状态校验，条件失效就中断相关步骤，保留已发生的结果。

### 引擎维护世界事实

- **行动（Action）** 表示角色尝试做什么。玩家和 AI 都可以提出攻击，不能直接指定命中、伤害或目标剩余 HP。
- **效果（Effect）** 由引擎按规则结算并写入世界状态。技能、物品和任务特性沿用 `src/model/rule_action.py` 的 `ActionDefinition` 及其检定与效果模板，模型不得自行扩展效果权限。
- **事件（Event）** 记录实际发生的结果。地图、动画、叙述和后续决策依据已结算的事实。探索与战斗共享位置、物品归属和环境变化。剧本可以安排目标和触发条件，执行时仍须核实条件。

### 角色感知与验证

- 分开 DM 的主持信息与角色的决策信息。服务端按视野、听觉、已知信息和记忆筛选角色可见的状态、事件及行动反馈。玩家客户端和 AI 角色都不能直接读取未发现的秘密或其他角色的私有记忆。
- 新增交互时，用有代表性的场景验证规则一致性、计划中断和信息隔离。例如玩家和刺客争拿同一只酒杯，只能有一方拿到。杯子被拿走后，商人不能按原计划喝下这杯酒，未目睹下毒的角色也不会凭空知道酒里有毒。

## Coding Style & Naming Conventions

Python targets 3.13 with Black formatting. Use English `snake_case`, `PascalCase`, and `UPPER_SNAKE_CASE` identifiers; use Chinese for comments, public docstrings, logs, and user-facing text. TypeScript is strict and follows the existing two-space style.

Keep `src/model/` independent of FastAPI and room services. Put calculations in rule modules, orchestration in services, and boundary validation in schemas or API handlers. Parse LLM JSON with `src/common/utils/json_parser.py`. Lowercase enum values are wire formats; coordinate backend, frontend, tests, and docs when changing them.

## Testing Guidelines

Name files `test_*.py` and methods `test_*`. Prefer deterministic `unittest` coverage with patched LLM boundaries. No coverage threshold is enforced.

## Commit & Pull Request Guidelines

History uses prefixes such as `feat:`, `fix:`, `style:`, and `front:` with short Chinese summaries. PRs should explain impact, list verification, note environment or wire-format changes, link issues, and include UI screenshots.

## 代码风格
风格简介易懂，以实现逻辑为主，不做过多的兜底
