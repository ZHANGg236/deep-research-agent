# DeepScope · 深度研究台

> 借鉴 [Hello-Agents 第十四章《自动化深度研究智能体》](https://datawhalechina.github.io/hello-agents/#/./chapter14/%E7%AC%AC%E5%8D%81%E5%9B%9B%E7%AB%A0%20%E8%87%AA%E5%8A%A8%E5%8C%96%E6%B7%B1%E5%BA%A6%E7%A0%94%E7%A9%B6%E6%99%BA%E8%83%BD%E4%BD%93) 与配套示例的架构、模块划分和工具接入思路，独立实现核心流程并增强为可直接使用的中文研究应用。

输入一个开放问题，研究智能体会把它拆成 3–5 个互补 TODOs，逐项检索、总结并写入笔记，最后整合为带引用编号、可点击回溯来源的 Markdown 报告。本项目位于独立的 `D:\deep-research-agent` 目录，不再放在其他工作区中；原有「电商助理」项目的业务文件没有被修改。

![DeepScope 最终报告与证据夹](docs/screenshots/04-citation-evidence.png)

## 立即使用

新项目的依赖已安装，前端也已构建。当前后端已在本机 `8000` 端口启动，并已使用你提供的 DeepSeek 密钥完成真实联调。直接用浏览器打开：

**http://127.0.0.1:8000/**

以后重新启动只需在 PowerShell 运行：

```powershell
cd D:\deep-research-agent
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

当前配置是**实时研究**：`deepseek-chat` + **Tavily**（已开启正文抓取，每任务最多 5 条结果）。输入主题后会真实检索并调用 DeepSeek 生成带引用的报告。DeepSeek 与 Tavily 的密钥只保存在已忽略提交的 `backend/.env`，不会返回给前端或写入文档。

如果想零配置体验，在首页点选「离线演示」即可：预填或点击「自动化深度研究智能体如何工作？」「Datawhale 是一个什么样的组织？」两个示范选题，约 5 秒完成。输入其他演示主题会明确提示不支持，不会拿不相关的内置资料冒充研究结果。

### 真实 DeepSeek + Tavily 实测结果（当前配置）

已用真实 `deepseek-chat` + Tavily 对「Datawhale 是一个什么样的组织？」完成一次实时研究（2026-12-27）：

| 指标 | 实测值 |
| --- | --- |
| 子任务完成 | **5 / 5**，无跳过、无失败 |
| 真实流式总结块 | 5,653 |
| 证据编号条目 / 引用编号 | 25 / 25，全部通过账本校验 |
| 已摘录正文的证据 | 25 / 25 |
| 去重后的不同 URL / 域名 | 24 个 URL，来自 20 个域名 |
| 真实 NoteTool 写入 | 5 份任务笔记 + 1 份结论笔记 |
| 端到端耗时 | 87.9 秒（实时 DeepSeek + Tavily 调用） |
| 报告 | 11,552 字符，含核心结论、五个分主题、7 组风险限制和系统重建的参考来源 |

完整实际输出见 [`docs/tavily-live-research-report.md`](docs/tavily-live-research-report.md)，脱敏验收记录见 [`docs/tavily-live-acceptance.json`](docs/tavily-live-acceptance.json)。其中对 Datawhale 的组织性质、规模数据口径冲突、来源同源性与信息缺口均作了显式提醒；引用可定位仍不等于事实已独立核实。

此前 `deepseek-chat` + 必应 RSS 的连通性验收结果保留在 [`docs/live-research-report.md`](docs/live-research-report.md) 与 [`docs/live-acceptance.json`](docs/live-acceptance.json)：当时为 25 条编号来自仅 5 个不同 URL。切换 Tavily 后覆盖到 24 个不同 URL，并拿到 25 条正文摘录。

![当前实时模式首页：DeepSeek + Tavily](docs/screenshots/08-tavily-mode.png)

## 两项新增功能（严格限制为 2 项）

章节原有的规划、检索、总结、笔记与报告流程均保留。在它之上只增加了两项用户功能：

### 1. 可核验证据链

- 每条真实检索结果（或内置语料来源）都会获得稳定编号 `S{子任务号}-{来源序号}`，例如 `[S2-1]`。
- 任务总结与最终报告的提示词要求关键判断保留编号；后端用 `EvidenceRegistry` 登记来源、去重、校验引用并移除伪造/失效编号。
- **模型写的参考来源列表不再被信任。** 最终报告的「参考来源」部分由系统根据本次实际入库的来源清单重建，模型无法凭空塞入未检索到的链接。
- 界面把正文中的 `[S1-1]` 渲染成可点击的蓝色证据标记；点击后右侧证据夹高亮并滚动到对应卡片，可查看标题、来源域名、摘录及原始链接。「被引用」状态与证据总数实时计算。
- 若模型写总结时忘了加引用，系统会为该子任务追加只包含其真实来源的「本节来源」锚点，避免完全失去可追溯性。

> 设计边界：它保证「正文引用 → 本次检索结果 → 原始链接」的链条可定位，不宣称搜索结果本身绝对正确，也不替代独立事实核查。

### 2. 零配置离线演示模式

- 后端默认 `RESEARCH_MODE=demo`，不需要 API Key，不访问外部网络，不消耗模型或搜索额度。
- 内置「自动化深度研究智能体如何工作？」与「Datawhale 是一个什么样的组织？」两份示范语料，包含 3 个 TODOs、7 条编号来源、完整报告和证据边界说明。
- 演示不是静态截图：它逐步产生与实时模式相同的 SSE 事件协议（阶段、任务状态、来源、逐块总结、工具事件、报告事件），并真实调用 HelloAgents `NoteTool` 把任务笔记与最终结论落盘。
- 界面全程显示 `DEMO · 内置示范语料` / `离线演示生成` 等标识，演示资料标为 `demo-corpus`；报告中说明其非实时检索属性。

除这两项外没有额外添加用户功能（例如没有另做账号、历史库、PDF 导出、浏览器插件或调度器）。界面重做、错误隔离、引用清洗与测试属于对原有功能的工程实现与质量保障。

## 与第十四章的对应关系

| 章节内容 | 本项目的实现 |
| --- | --- |
| 14.1 前后端分离与四层架构 | Vue 3 + TypeScript 前端；FastAPI；HelloAgents 智能体层；模型/搜索外部服务层 |
| 14.2 TODO 驱动：规划 → 执行 → 报告 | `DeepResearchAgent.run_stream()`；3–5 个互补 TODOs；逐项检索、总结、记录；最终综合 |
| 14.3.1 三个专门 Agent | 研究规划专家、任务总结专家、报告撰写专家；分别负责拆题、带证据总结、综合报告 |
| 14.3.2 `ToolAwareSimpleAgent` | 三角色全部由真实的 `hello_agents.ToolAwareSimpleAgent` 创建，共享监听器把工具调用写入 `ToolCallTracker` |
| 14.3.3 协作 | 协调器顺序推进；研究报告生成前汇总全部任务；单个子任务失败不会吞掉其他结果 |
| 14.4.1 `SearchTool` | `SearchService` 调用真实 `hello_agents.tools.SearchTool` 的结构化模式；支持多搜索后端配置与正文抓取开关 |
| 14.4.2 `NoteTool` | 真实 `hello_agents.tools.builtin.note_tool.NoteTool`；保存每条任务笔记并更新、归档最终报告 |
| 14.4.3 `ToolRegistry` | `note` 工具注册进真实 `ToolRegistry` 并交给三角色；协调器另做确定性落盘，避免模型漏调工具 |
| 14.5 服务层 | `services/` 下规划、搜索、总结、报告、笔记、工具事件；另加 `evidence.py` 证据账本 |
| 14.6 前端交互 | 全屏研究工作台：TO-DO 状态、阶段进度、实时日志、流式阶段总结、最终 Markdown、证据侧栏 |

## 快速开始

### 1. 离线演示

- 打开 http://127.0.0.1:8000/
- 在首页点选「离线演示」（若 `.env` 保持模板默认值 `RESEARCH_MODE=demo`，打开即已选中）
- 点击「开始演示研究」

界面左侧是研究蓝图（进度环、三阶段、TODOs、实时活动日志）；中间是当前任务与流式总结，结束后显示最终报告；右侧是证据夹。

### 2. 启用实时研究

没有随项目提供任何真实 API 密钥。请自行准备一个 OpenAI 兼容模型服务，然后：

```powershell
cd D:\deep-research-agent\backend
Copy-Item .env.example .env
notepad .env
```

在 `.env` 中最少填写：

```dotenv
RESEARCH_MODE=live
LLM_PROVIDER=deepseek
LLM_MODEL_ID=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=在这里填写你自己的密钥
SEARCH_API=tavily
TAVILY_API_KEY=你的Tavily密钥
```

也可以保留 `RESEARCH_MODE=demo`，启动后在首页手动点选「实时研究」。修改 `.env` 后重启后端。模型提供方也支持 `openai`、`qwen`、`kimi`、`zhipu`、`ollama` 等 HelloAgents 已支持的值；通用自建 OpenAI 兼容服务用 `LLM_PROVIDER=custom`。`.env.example` 内有注释示例。当前 `backend/.env` 已配置为 `RESEARCH_MODE=live`、`deepseek-chat`、`SEARCH_API=tavily`、`FETCH_FULL_PAGE=true`。

搜索后端：

| `SEARCH_API` | 要求 |
| --- | --- |
| `duckduckgo` | 模板默认，不需要搜索密钥；本机实测连接超时，因此当前 `.env` 未使用 |
| `tavily` | `.env` 中填写 `TAVILY_API_KEY`；**当前 `.env` 的值**，本机真实调用成功，可抓取正文 |
| `bing` | 本项目补充的无密钥必应 RSS 适配，返回标题、链接与摘要；本机实测可用，是备用选项 |
| `perplexity` | 填写 `PERPLEXITY_API_KEY` |
| `searxng` | 有自己的 SearXNG 实例并配置地址 |
| `advanced` | 优先使用可用的 Tavily/SerpApi，再回退 DuckDuckGo；完全取决于上游 `SearchTool` 行为 |

其他与实时质量有关的设置：`FETCH_FULL_PAGE=true` 对 Tavily 等原生 HelloAgents 搜索后端会尝试抓取正文，可能更慢或遇到反爬；本次实测 25/25 条证据都有正文摘录，单任务检索约 2–6 秒。必应 RSS 适配目前只使用其返回的摘要，不额外抓取全文；`MAX_RESULTS_PER_TASK` 控制每个任务入库来源上限；`MAX_WEB_RESEARCH_LOOPS` 透传给原生搜索工具。`bing` 是为网络不可达时补充的检索可靠性适配，不增加新的用户功能。

实时模式会把研究主题与检索查询发送给你配置的模型与搜索服务，请勿在主题里输入不希望外发的敏感信息。

### 3. 开发模式（可选）

后端运行后，另开终端：

```powershell
cd D:\deep-research-agent\frontend
npm run dev
```

访问 `http://127.0.0.1:5174/`。Vite 会把 `/meta`、`/healthz`、`/research/*` 代理到 `127.0.0.1:8000`。生产/日常使用推荐直接访问已由 FastAPI 同源托管的前端 `http://127.0.0.1:8000/`。

## 实现步骤（对应代码）

1. **配置与密钥隔离** — `backend/src/config.py` 读取 `.env`；只向前端暴露安全元数据，不返回密钥或内部地址。实时模式缺模型凭据时返回可操作的中文 400 提示，不会偷偷降级成假结果。
2. **定义研究状态** — `models.py`：`SummaryState`、`TodoItem`、`EvidenceSource`；三个阶段共享同一份状态，引用与笔记元数据随任务传递。
3. **证据账本** — `services/evidence.py`：URL 合法性/去重、稳定编号、失效引用清洗、任务级来源锚点、最终参考来源重建。
4. **规划与提示词** — `prompts.py` + `services/planner.py`：把主题拆成有 `title/intent/query` 的 3–5 个任务，解析裸 JSON、代码围栏或带多余文本的模型输出，过滤重复查询。
5. **真实工具接入** — `services/search.py` 封装 `SearchTool`，并为 DuckDuckGo 不可达的网络补充无密钥必应 RSS 适配；`services/notes.py` 封装 `NoteTool` 并通过 `ToolCallTracker` 上报真实写入；`agent.py` 将三角色接到 `ToolAwareSimpleAgent` 与 `ToolRegistry`。
6. **带引用的总结与报告** — `services/summarizer.py` 逐块流式输出并剥离 `<think>`；`services/reporter.py` 生成报告；`EvidenceRegistry` 在结果离开后端前校验引用并替换参考清单。
7. **SSE 接口** — `main.py`：`POST /research/stream` 持续输出 `data: {...}\n\n`；`POST /research` 提供阻塞式调用；`GET /meta`、`GET /healthz` 用于界面和探活。
8. **演示引擎** — `demo.py` + `demo_corpus.py`：按同一事件协议逐阶段/分块推送，演示每个任务笔记和最终结论都真实落到 NoteTool；不支持的主题返回显式错误事件。
9. **研究界面** — `frontend/src/App.vue`、`services/api.ts`、`utils/markdown.ts`：状态机接收 SSE，`marked` + `DOMPurify` 安全渲染 Markdown，引用标记转成可访问按钮，移动端自适应。

### 事件序列

```text
status → phase(planning) → tool_call(note create) → todo_list
       → phase(researching)
          → task_status(in_progress) → [tool_call] → sources
          → task_summary_chunk… → tool_call(note update) → task_status(completed)
          → … 其余子任务 …
       → phase(reporting) → tool_call(note create conclusion) → report_note
       → final_report(stats, evidence, todo_items) → status → done
```

流式接口兼容原章节 `todo_list`、`task_status`、`sources`、`task_summary_chunk`、`tool_call`、`report_note`、`final_report`、`done` 等核心事件，并额外提供 `phase`、结构化 `evidence`、`citations`、`stats` 等字段。任务按顺序执行，使稳定性、引用编号与日志可预测；章节参考仓库的某些流式路径采用线程并行，这一点在项目演示报告的风险部分也有说明。

## 接口

FastAPI 自动文档：http://127.0.0.1:8000/docs

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/healthz` | 存活检查、版本、默认模式、实时模型是否就绪 |
| `GET` | `/meta` | 前端需要的安全设置、搜索选项、两个内置选题；不含密钥 |
| `POST` | `/research/stream` | SSE 流式研究，前端实际使用 |
| `POST` | `/research` | 阻塞式研究，返回 `report_markdown`、`todo_items`、`stats` |
| `GET` | `/` | 构建后的前端静态文件（若已执行 `npm run build`） |

请求示例（PowerShell 读取 SSE 可自行用浏览器/脚本；阻塞接口更容易在终端验证）：

```powershell
$body = @{ topic = "Datawhale 是一个什么样的组织？"; mode = "demo" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/research `
  -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

实时请求可增加 `"mode": "live"` 与可选 `"search_api": "tavily"`。

## 目录结构

```text
deep-research-agent/
├─ backend/
│  ├─ .env.example
│  ├─ pyproject.toml / requirements.txt
│  ├─ notes/                       # NoteTool 运行时笔记（默认 gitignore）
│  ├─ src/
│  │  ├─ main.py                   # FastAPI、SSE、静态前端托管
│  │  ├─ agent.py                  # 实时三阶段协调器，真实 HelloAgents 接线
│  │  ├─ demo.py                   # 离线演示引擎
│  │  ├─ demo_corpus.py            # 两个内置示范选题的精选语料
│  │  ├─ config.py / models.py / prompts.py / utils.py
│  │  └─ services/                 # evidence、search、planner、summarizer、reporter、notes、tool_events
│  └─ tests/                       # 17 个自动化测试
├─ frontend/
│  ├─ src/App.vue                  # 首页、研究工作台、证据交互
│  ├─ src/services/api.ts          # SSE 解析与错误处理
│  ├─ src/utils/markdown.ts        # Markdown 安全渲染 + 引用按钮
│  ├─ src/components/MarkdownView.vue
│  ├─ src/style.css / types.ts
│  └─ dist/                        # 已构建的静态资源
├─ docs/
│  ├─ screenshots/                 # 无头 Edge 实际验收截图
│  ├─ acceptance.json              # 浏览器验收记录
│  ├─ tavily-live-acceptance.json  # 当前 DeepSeek + Tavily 实测脱敏记录
│  ├─ tavily-live-research-report.md # 当前 Tavily 实测完整报告
│  ├─ live-acceptance.json         # 此前 DeepSeek + 必应 RSS 实测脱敏记录
│  └─ live-research-report.md      # 此前必应 RSS 实测完整报告
├─ scripts/
│  ├─ start.ps1                    # 启动应用
│  └─ test.ps1                     # 运行自动化测试
├─ .venv/                          # 已安装的项目隔离 Python 环境
└─ README.md
```

`node_modules/`、`.venv/` 与缓存保留在本机以便立即运行，已写入 `.gitignore`；正常提交代码时不会包含它们。

## 测试与验收

### 自动化测试：17 passed

```powershell
cd D:\deep-research-agent
powershell -ExecutionPolicy Bypass -File .\scripts\test.ps1
```

覆盖范围：

- 证据账本：URL 去重、危险协议过滤、稳定编号、伪造引用清除、来源自动补充、参考列表重建。
- 必应 RSS 适配：标题/链接/摘要规范化、HTML 标签清理、结果上限、危险链接跳过、网络失败转为可读提示。
- 离线演示：两个主题的规划→来源→流式总结→笔记→报告完整链路；7 条来源与 7 个引用编号校验；任务笔记和结论真实写入；未知主题显式拒绝。
- 实时流水线：**真实安装的** `ToolAwareSimpleAgent`、`ToolRegistry`、`NoteTool`、`SearchService` 搭配脚本化模型/搜索，验证三角色调用顺序、流式块、真实笔记落盘、失败子任务隔离、伪造引用清除。
- 真实网络客户端链路：让 `DeepResearchAgent` 自行创建真实的 `HelloAgentsLLM`，通过本机回环的 OpenAI 兼容桩服务器完成非流式规划/报告与真实 SSE 流式总结，确认第三方客户端解析、多字节流式分块、证据引用与笔记正常。
- API：健康检查、元数据、静态首页/图标、两个演示主题的 SSE 事件顺序、阻塞接口、实时缺凭据的 400 提示、空主题 422、未知演示主题的错误事件。

### 浏览器验收：无 JS 异常

使用独立无头 Edge 对实际运行的 FastAPI 同源生产包进行点击验收，记录见 [`docs/acceptance.json`](docs/acceptance.json)。确认：

- 1600×1000 首屏完整显示主要操作，无横向或纵向溢出；390px 手机宽度无横向溢出。
- 离线演示约 4.8 秒完成 3/3 子任务、7 条证据、7 个被引用编号，正文生成 25 个可点击引用标记。
- 点击报告中的 `S2-1` 后，右侧 `evidence-S2-1` 成为选中卡片，标记为已引用，原始链接指向 GitHub 上的第十四章英文文档。
- 第二个内置主题同样完成，证据卡 7 张且全部已引用。
- 无密钥时点选实时模式有明确说明；提交会被拦截，不会静默伪装。
- 未知演示主题展示可恢复错误状态，不编造报告。

验收截图：

| 首页 | 实时研究过程 |
| --- | --- |
| ![首页](docs/screenshots/01-landing.png) | ![实时过程](docs/screenshots/02-live-research.png) |

![最终研究报告](docs/screenshots/03-final-report.png)

### 真实外部服务验收与边界

- **DeepSeek + Tavily 真实通过（当前）。** 用 `deepseek-chat` 与 `tavily` 对同一主题真实完成 5/5 任务、5,653 个流式中文块、25 条带正文的证据、25 个有效引用编号、11,552 字符报告和 6 份 NoteTool 笔记，端到端 87.9 秒。Tavily 的来源覆盖 20 个域名、24 个不同 URL。模型识别了来源同源、数据口径冲突与宣传性偏差，没有把检索结果直接等同于定论；仍建议对关键事实点开原文核对。
- **DuckDuckGo 在本机不可达。** 首次真实运行中 DDG 连续 10 秒超时，5 个子任务全部被标记 `skipped`。系统没有捏造引用：模型明确写了“无可用来源、不作事实判断”，报告统计 `0` 条证据。这次失败也验证了降级路径的诚实性。
- **必应 RSS 是无密钥备用。** 此前同一主题真实完成 5/5，但必应对五个子查询返回同一批 5 个 URL，证据广度明显低于 Tavily。保留该适配便于临时切换。
- 本次真实调用的第三方服务是 DeepSeek 与 Tavily；没有对 OpenAI、Perplexity、SearXNG 做真实调用。它们继续走上游 HelloAgents `SearchTool`，由单元测试与本机回环桩覆盖接口边界。第三方限流、地区网络、来源偏见与模型输出波动仍可能存在。

## 运行环境与重建

- 已在 Windows、Python 3.13.13、Node v24.20.0、HelloAgents 0.2.9 下验证。
- Python 依赖在 `backend/requirements.txt`。其中 `huggingface_hub<1` 是上游 HelloAgents 0.2.9 的导入缺口：它导入评估工具却未声明该运行时依赖，本项目显式补上以确保导入成功。
- 新环境从零安装：

```powershell
cd D:\deep-research-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
npm run build
cd ..
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

- 重新构建前端：在 `frontend` 目录运行 `npm run build`（先做 `vue-tsc --noEmit` 类型检查）。
- 若 8000 被占用：`.\scripts\start.ps1 -Port 8001`（前端同源托管，会自动走当前端口；开发模式 Vite 代理仍指向 8000）。
- 研究笔记实际保存在 `backend/notes/`，由 NoteTool 管理 `notes_index.json` 与 `note_*.md`。运行时产生的笔记未提交到版本控制。

## 设计取舍与已知限制

- **证据可定位 ≠ 事实正确。** 摘要抓取、模型提炼或跨来源比较依旧可能出错；页面与报告都提示回到原文核对。
- **搜索质量决定上限。** DuckDuckGo 在当前网络超时，实际配置已改为 Tavily；本次拿到 24 个不同 URL 与完整正文摘录，但来源多为百科、媒体转载、导航站及机构自述，独立性与时效层次不齐，模型报告中已逐项标出证据边界。Tavily 有额度成本，开启正文抓取也更慢；可按需降低 `MAX_RESULTS_PER_TASK` 或关闭 `FETCH_FULL_PAGE`。
- **实时模式 API 成本。** 规划一次、每个子任务一次流式总结、报告一次，另有工具轮次；TODOs 上限 5，每任务默认最多 5 条来源。演示模式不产生费用。
- **参考来源由系统重建。** 模型给出的参考链接若未被检索到会被移除；这是为了避免伪造来源，不代表模型正文中的每个事实都自动得到证明。
- **顺序执行。** 为让证据编号、笔记与日志稳定，本实现顺序运行 TODOs；代价是比官方流式线程版更慢。单任务失败会被隔离并继续。
- **只新增两项用户功能。** 没有历史记录面板，刷新页面会开始新研究；已写入的 NoteTool 文件仍保留在本机可供查看。没有用户系统、数据库或云端同步。

## 来源与致谢

- [Hello-Agents 在线章节 · 第十四章 自动化深度研究智能体](https://datawhalechina.github.io/hello-agents/#/./chapter14/%E7%AC%AC%E5%8D%81%E5%9B%9B%E7%AB%A0%20%E8%87%AA%E5%8A%A8%E5%8C%96%E6%B7%B1%E5%BA%A6%E7%A0%94%E7%A9%B6%E6%99%BA%E8%83%BD%E4%BD%93)
- [Hello-Agents 官方仓库](https://github.com/datawhalechina/hello-agents) 及 `code/chapter14/helloagents-deepresearch` 参考实现
- [英文版 Chapter 14](https://github.com/datawhalechina/hello-agents/blob/main/docs/chapter14/Chapter14-Automated-Deep-Research-Agent.md) 与 [Hello-Agents README](https://github.com/datawhalechina/hello-agents/blob/main/README.md)（内置演示资料）
- 框架：HelloAgents 0.2.9、FastAPI、Vue 3、Vite、marked、DOMPurify

本项目借鉴了 Hello-Agents 第十四章的架构、模块划分、提示词思想与工具接入方式，并参考官方示例进行独立实现与重构；证据账本、离线演示引擎、Tavily/Bing 搜索适配、中文研究界面、错误处理与测试为本项目新增实现。我们感谢原章节与官方示例提供的学习基础。
