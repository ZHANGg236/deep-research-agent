"""Curated offline corpus for the two built-in demonstration briefs.

The excerpts are paraphrases/short quotations from public Hello-Agents
materials fetched for this build. The offline demo never pretends to search
the live web: every source card is tagged ``demo-corpus`` and the report says
so explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DemoSource:
    title: str
    url: str
    snippet: str
    fetched: bool = True


@dataclass(frozen=True)
class DemoTask:
    title: str
    intent: str
    query: str
    summary: str
    sources: tuple[DemoSource, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class DemoScenario:
    key: str
    topic: str
    subtitle: str
    tasks: tuple[DemoTask, ...]
    report: str


_CHAPTER14 = (
    "https://datawhalechina.github.io/hello-agents/#/./chapter14/"
    "%E7%AC%AC%E5%8D%81%E5%9B%9B%E7%AB%A0%20%E8%87%AA%E5%8A%A8%E5%8C%96%E6%B7%B1%E5%BA%A6%E7%A0%94%E7%A9%B6%E6%99%BA%E8%83%BD%E4%BD%93"
)
_REPO = "https://github.com/datawhalechina/hello-agents"
_README = f"{_REPO}/blob/main/README.md"
_CODE14 = f"{_REPO}/blob/main/code/chapter14/helloagents-deepresearch/backend/src"
_EN_DOC = f"{_REPO}/blob/main/docs/chapter14/Chapter14-Automated-Deep-Research-Agent.md"


DEEP_RESEARCH = DemoScenario(
    key="deep-research",
    topic="自动化深度研究智能体如何工作？",
    subtitle="拆解 Hello-Agents 第十四章的范式、角色与工程实现",
    tasks=(
        DemoTask(
            title="为什么需要深度研究",
            intent="理解深度研究要解决的痛点，以及 TODO 驱动范式如何把开放问题变成可检查的流程。",
            query="Hello-Agents 第十四章 TODO 驱动 深度研究 规划 执行 报告",
            summary="""### 关键发现

1. **深度研究不是“把搜索结果变长”。** 它要同时处理信息过载、事实快速更新与高引用要求，因此需要问题剖析、多轮信息采集、反思与总结三类能力 [S1-1]。
2. **TODO 驱动把开放问题变成可检查的流程。** 规划器先把主题拆成 3–5 个互补子任务，执行器再逐一检索、总结并记录来源，最后统一整合；这既减少遗漏，也让每一步可追溯 [S1-1]。
3. **流程分为规划、执行、报告三个阶段。** 规划输出包含 `title`、`intent`、`query`；报告器按逻辑顺序合并重复信息，并整理引用与来源 [S1-1]。
4. **它是完整工程案例，而不是一条提示词。** 教程把 DeepResearch Agent 放在综合案例部分，用真实项目串联框架、工具与前后端交互，目标是从理解走向可运行的智能体系统 [S1-2]。

### 证据边界

以上来自教程正文与项目说明；实际研究质量仍取决于模型、搜索后端、资料时效性与主题复杂度。""",
            sources=(
                DemoSource(
                    title="第十四章 自动化深度研究智能体 · Hello-Agents",
                    url=_CHAPTER14,
                    snippet="深度研究的难点在于信息发散、事实更新快与引用要求高。本章提出 TODO 驱动范式：将研究转化为规划、执行、报告三阶段，由 TODO Planner、Task Summarizer、Report Writer 分工协作。",
                ),
                DemoSource(
                    title="Hello-Agents 官方 README：项目介绍与内容导航",
                    url=_README,
                    snippet="Hello-Agents 是 Datawhale 社区的系统性智能体学习教程，强调从零开始、理论与实战并重。内容导航把第十四章列为「自动化深度研究智能体：DeepResearch Agent 复现与解析」。",
                ),
            ),
        ),
        DemoTask(
            title="三角色如何协作",
            intent="厘清 TODO Planner、Task Summarizer、Report Writer 的职责，以及协调器如何把三者串起来。",
            query="Hello-Agents DeepResearchAgent planner summarizer reporter 三角色 协作",
            summary="""### 关键发现

1. **三个专门 Agent，按研究阶段接力。** TODO Planner 把主题拆为子任务；Task Summarizer 阅读某个子任务的检索结果并形成阶段总结；Report Writer 汇总各阶段成果，写成最终报告 [S2-1]。
2. **输入与输出被显式约束。** 规划器接收研究主题与当前日期，产出 `title`、`intent`、`query`；总结器只处理对应任务与上下文；报告器接收所有子任务总结和来源清单 [S2-1]。
3. **协调器负责编排，而不是替代专家。** `DeepResearchAgent` 初始化共享的 LLM 与工具，调用规划服务生成 TODO，随后执行任务、调用报告服务并持久化笔记或结论 [S2-2]。
4. **前端看到的是过程，而不只是答案。** 流式路径把任务状态、工具调用、来源与总结片段持续推送出去，使规划、检索和写作都能被观察 [S2-1][S2-2]。

### 证据边界

角色划分描述的是参考设计；不同模型对提示词的遵循程度不同，仍可能出现任务重复、引用遗漏或总结不完整。""",
            sources=(
                DemoSource(
                    title="Chapter 14 · Automated Deep Research Agent（英文版）",
                    url=_EN_DOC,
                    snippet="The chapter specifies three specialised roles: a TODO planner decomposes the topic into 3–5 sub-tasks with title, intent and query; a task summarizer extracts findings from search context; a report writer consolidates summaries and source citations.",
                ),
                DemoSource(
                    title="参考实现 · agent.py（DeepResearchAgent）",
                    url=f"{_CODE14}/agent.py",
                    snippet="class DeepResearchAgent 创建 Planner、Summarizer、Reporter 并共享 HelloAgentsLLM；run_stream 依次产生状态、TODO 列表、任务事件与 final_report。",
                ),
            ),
        ),
        DemoTask(
            title="工具与工程边界",
            intent="分析 SearchTool、NoteTool 与 SSE 在系统中的位置，并识别真实落地时的可靠性边界。",
            query="Hello-Agents chapter14 SearchTool NoteTool ToolRegistry SSE 工程边界",
            summary="""### 关键发现

1. **SearchTool 是采集入口，不是事实裁判。** 搜索服务按配置选择后端，以 `structured` 模式取回标题、URL、摘要与可选正文；`max_results`、`fetch_full_page` 和 token 上限共同控制进入上下文的内容量 [S3-1]。
2. **NoteTool 是跨阶段的研究记忆。** 参考实现把 `note` 注册进 ToolRegistry，通过 `ToolAwareSimpleAgent` 的回调记录工具调用，再由 `ToolCallTracker` 转换成可推送的事件 [S3-2]。
3. **工具调用可见，不等于执行一定可靠。** 若模型漏掉约定的 `[TOOL_CALL:...]` 格式，笔记就可能没有写入；因此把关键笔记持久化做成确定性兜底，比完全依赖模型自觉更稳妥 [S3-2]。
4. **前后端通过流式事件解耦。** FastAPI 的 `/research/stream` 把事件编码成 SSE；同一入口模块还提供 `/healthz` 与非流式 `/research`，方便探活、兼容调用和问题定位 [S3-3]。
5. **引用必须来自真实检索结果。** 参考实现把任务总结与来源摘要一起交给报告器；只有当来源被编号、校验并与正文绑定后，"可追溯"才不只是文末的一串链接 [S3-1][S3-3]。

### 证据边界

本节讨论的是参考实现的工程边界。搜索摘要可能过时或片面，引用可定位也不代表内容已经过独立事实核查。""",
            sources=(
                DemoSource(
                    title="参考实现 · services/search.py（SearchTool 调度）",
                    url=f"{_CODE14}/services/search.py",
                    snippet="dispatch_search 调用 HelloAgents SearchTool，传入 backend、mode=structured、fetch_full_page、max_results 与 max_tokens_per_source；prepare_research_context 再整理来源摘要与上下文。",
                ),
                DemoSource(
                    title="参考实现 · services/tool_events.py（ToolCallTracker）",
                    url=f"{_CODE14}/services/tool_events.py",
                    snippet="ToolCallTracker.record 接收 agent_name、tool_name、parsed_parameters 与 result；drain 把尚未消费的工具事件包装为 type=tool_call 的 SSE 载荷，并同步任务 note_id。",
                ),
                DemoSource(
                    title="参考实现 · main.py（FastAPI 与 SSE）",
                    url=f"{_CODE14}/main.py",
                    snippet="create_app 暴露 GET /healthz、POST /research 与 POST /research/stream；流式路由把 agent 事件写成 data: JSON 的 text/event-stream 响应。",
                ),
            ),
        ),
    ),
    report="""# 自动化深度研究智能体如何工作？

## 核心结论

自动化深度研究智能体的关键，不是一次更长的搜索，而是把开放主题变成一套**可规划、可观察、可追溯**的研究流程。它先用 TODO 拆解问题，再围绕每个子任务采集与提炼证据，最后把分散发现整合成报告 [S1-1][S2-1]。

在 Hello-Agents 第十四章的实现中，这一流程由三个专门 Agent 分工完成：TODO Planner 负责拆题，Task Summarizer 负责读材料并形成阶段发现，Report Writer 负责综合成稿 [S2-1]。SearchTool 提供外部资料，NoteTool 保存中间成果，协调器通过事件流把过程呈现给前端 [S3-1][S3-2][S3-3]。

## 分主题分析

### 1. TODO 驱动：把“研究”拆成能检查的步骤

传统搜索给出一串链接，读者仍要自己决定看什么、记什么、如何组织。深度研究的难点在于信息过载、事实更新快和引用要求高，所以系统需要问题剖析、多轮采集与反思总结能力 [S1-1]。

本章的做法是把主题拆成 3–5 个互补子任务，每个任务都有明确的标题、研究意图与检索查询。执行时逐个形成总结并保留来源，最后统一合并。这种结构既扩大了主题覆盖，也让遗漏和重复更容易被发现 [S1-1]。

### 2. 三个角色：每件事都由专门的 Agent 负责

- **研究规划专家**：把主题转成结构化 TODOs，决定研究从哪些问题入手 [S2-1]。
- **任务总结专家**：只围绕当前任务处理检索证据，提炼发现并说明价值 [S2-1]。
- **报告撰写专家**：横向比较各子任务，合并重复信息，形成有层次的最终报告 [S2-1]。

协调器 `DeepResearchAgent` 负责把这些角色接起来：规划、执行、整理任务笔记、生成最终报告并落盘 [S2-2]。角色越小、输入输出越清楚，就越容易定位质量问题。

### 3. 工具与事件：让研究过程可见、结果可回溯

SearchTool 以结构化模式取回标题、链接、摘要和可选正文，并通过结果数量与正文长度控制上下文规模 [S3-1]。NoteTool 则让阶段成果不只存在于一次模型对话中，而能成为后续报告可读取的笔记 [S3-2]。

工程上还有两个容易忽略的细节：

1. **笔记写入需要兜底。** 参考实现依赖模型输出约定的工具调用格式；本工作台保留工具监听，同时由协调器直接通过 NoteTool 持久化每个任务笔记与最终结论，降低漏调风险 [S3-2]。
2. **引用需要账本。** 本工作台为每条检索结果分配 `S任务-序号` 编号，要求总结与报告保留编号，并校验、清理无效引用；证据夹中的链接和摘要可帮助你回到原始来源 [S3-1][S3-3]。

## 风险、限制与待验证问题

- **演示语料不是实时检索。** 本报告在离线演示模式中由内置资料生成，用于体验完整流程；它不能代替对最新网页、论文或市场数据的实时调查。
- **模型综合可能出错。** 即使来源编号有效，摘要提取、跨来源比较和结论表达仍可能遗漏或误读。引用可定位是核查起点，不是正确性的保证。
- **资料本身有时效与立场。** 教程和官方仓库描述的是框架设计意图，真实效果会随模型、搜索服务、提示词和主题变化。
- **实现细节可能与正文不同。** 教程正文强调顺序协作，参考仓库的流式代码使用线程并行运行子任务；二次开发时需核对实现与期望的一致性 [S2-2]。

## 参考来源

- [S1-1] 第十四章 自动化深度研究智能体 · Hello-Agents — https://datawhalechina.github.io/hello-agents/#/./chapter14/
- [S1-2] Hello-Agents 官方 README — https://github.com/datawhalechina/hello-agents/blob/main/README.md
- [S2-1] Chapter 14 · Automated Deep Research Agent（英文版） — https://github.com/datawhalechina/hello-agents/blob/main/docs/chapter14/Chapter14-Automated-Deep-Research-Agent.md
- [S2-2] 参考实现 · agent.py — https://github.com/datawhalechina/hello-agents/blob/main/code/chapter14/helloagents-deepresearch/backend/src/agent.py
- [S3-1] 参考实现 · services/search.py — https://github.com/datawhalechina/hello-agents/blob/main/code/chapter14/helloagents-deepresearch/backend/src/services/search.py
- [S3-2] 参考实现 · services/tool_events.py — https://github.com/datawhalechina/hello-agents/blob/main/code/chapter14/helloagents-deepresearch/backend/src/services/tool_events.py
- [S3-3] 参考实现 · main.py — https://github.com/datawhalechina/hello-agents/blob/main/code/chapter14/helloagents-deepresearch/backend/src/main.py
""",
)


DATAWHALE = DemoScenario(
    key="datawhale",
    topic="Datawhale 是一个什么样的组织？",
    subtitle="从 Hello-Agents 官方材料观察社区定位、学习产品与参与方式",
    tasks=(
        DemoTask(
            title="社区定位与使命",
            intent="梳理 Datawhale 在 Hello-Agents 项目中的角色、价值主张与面向的人群。",
            query="Datawhale 社区 Hello-Agents 官方 README 定位 使命 学习者",
            summary="""### 关键发现

1. **从本项目看，Datawhale 是发起并承载 Hello-Agents 的开源学习社区。** 官方 README 称 Hello-Agents 为“Datawhale 社区的系统性智能体学习教程” [S1-1]。
2. **价值主张围绕开源、免费与共同成长。** README 把“开源免费”列为学习者的直接收益，并写明希望与社区共同成长 [S1-1]。
3. **它强调从使用者到构建者的转变。** 教程面向希望深入理解并亲手构建 AI Native Agent 的学习者，重点不是只调用现成工具，而是掌握设计与实现 [S1-1]。
4. **GitHub 组织主页是公开成果的入口。** `datawhalechina` 组织下可以找到 Hello-Agents 仓库及其代码、教程和共创内容 [S1-2]。

### 证据边界

这是 Hello-Agents 项目材料呈现出的 Datawhale 画像。成立年份、注册主体、成员规模、治理结构等组织全貌不能由此推出，需要查阅组织自身的正式资料。""",
            sources=(
                DemoSource(
                    title="Hello-Agents 官方 README · 项目介绍与开源理念",
                    url=_README,
                    snippet="Hello-Agents 是 Datawhale 社区的系统性智能体学习教程。项目希望帮助读者从大语言模型的“使用者”蜕变为智能体系统的“构建者”，并强调 Datawhale 开源免费、与社区共同成长。",
                ),
                DemoSource(
                    title="datawhalechina · GitHub 组织主页",
                    url="https://github.com/datawhalechina",
                    snippet="Datawhale 的 GitHub 组织主页，集中展示 hello-agents 等公开仓库。此条为演示语料对来源入口的说明，未抓取组织成员或仓库统计。",
                    fetched=False,
                ),
            ),
        ),
        DemoTask(
            title="教程地图与特色",
            intent="了解 Hello-Agents 作为社区学习产品的知识结构、方法特色与实战跨度。",
            query="Hello-Agents README 五大部分 学习路线 理论 实战 HelloAgents 框架",
            summary="""### 关键发现

1. **五大部分形成由浅入深的学习阶梯。** README 把内容分为：智能体与语言模型基础；构建智能体；记忆、上下文、协议、强化学习与评估等进阶知识；综合案例；毕业设计 [S2-1]。
2. **强调理论与实战并重。** 教程既解释智能体概念、历史与经典范式，也让学习者上手低代码平台、主流框架和自研框架，而不是停留在概念介绍 [S2-1]。
3. **自研 HelloAgents 框架贯穿实践。** README 说明课程基于 OpenAI 原生 API 从零构建自己的智能体框架，让学习者兼具“用轮子”和“造轮子”的体验 [S2-1]。
4. **综合案例连接知识与交付。** 第十四章自动化深度研究、第十五章赛博小镇等实战，把前面学的规划、工具、记忆与协作放进完整项目 [S2-1]。

### 证据边界

课程目录可能继续更新；这里只概括演示资料获取时的公开 README。""",
            sources=(
                DemoSource(
                    title="Hello-Agents 官方 README · 内容导航与学习路线",
                    url=_README,
                    snippet="你将收获：理解核心原理、亲手实现、自研 HelloAgents 框架、掌握高级技能、模型训练、驱动真实案例。内容导航列出五大部分，第十四章为自动化深度研究智能体的复现与解析。",
                ),
                DemoSource(
                    title="Hello-Agents 在线阅读站",
                    url="https://datawhalechina.github.io/hello-agents/",
                    snippet="Hello-Agents 在线阅读入口，可用于按章节阅读教程。此条为演示语料对官方导航入口的说明，未抓取页面统计信息。",
                    fetched=False,
                ),
            ),
        ),
        DemoTask(
            title="如何参与和验证",
            intent="找出公开的学习、反馈与共创渠道，并说明使用这些材料时如何核验信息。",
            query="Hello-Agents GitHub issues discussions 在线学习 贡献 共创项目",
            summary="""### 关键发现

1. **先读在线教程，再回到仓库看实现。** README 提供在线阅读入口；对于技术细节，可以直接对照 `docs` 中的章节和 `code` 中的配套源码，避免只凭二手摘要下结论 [S3-1]。
2. **GitHub Issues 和 Discussions 是公开交流入口。** 教程正文与仓库社区链接指向 Issues、Discussions 等渠道，可用于反馈勘误、提问和参与习题讨论 [S3-1][S3-2]。
3. **参与不止是提问题，也包括共创。** 仓库包含 `Co-creation-projects` 社区共创项目，README 也欢迎以 PR 贡献学习笔记、案例或社区精选内容 [S3-1][S3-3]。
4. **组织画像应交叉核验。** 若要了解成立时间、运营主体或最新活动，应优先查 Datawhale 官方渠道；本演示只反映项目文档能支持的部分 [S3-1]。

### 证据边界

仓库的参与方式与栏目可能变化，具体流程以 GitHub 页面和官方公告为准。""",
            sources=(
                DemoSource(
                    title="datawhalechina/hello-agents · GitHub 仓库",
                    url=_REPO,
                    snippet="Hello-Agents 公开仓库，包含教程文档、配套代码、社区共创项目与贡献入口。README 建议把理论与实践结合，并欢迎反馈与 PR。",
                    fetched=False,
                ),
                DemoSource(
                    title="Hello-Agents Discussions · 习题讨论与问答",
                    url=f"{_REPO}/discussions",
                    snippet="仓库的 GitHub Discussions 入口；教程中「讨论与交流」链接到此，用于习题讨论和问答。",
                    fetched=False,
                ),
                DemoSource(
                    title="Hello-Agents · Co-creation-projects",
                    url=f"{_REPO}/tree/main/Co-creation-projects",
                    snippet="仓库的社区共创项目目录；README 的社区贡献精选栏目指向这里，展示学习者共同完成的实践项目。",
                    fetched=False,
                ),
            ),
        ),
    ),
    report="""# Datawhale 是一个什么样的组织？

## 核心结论

从 Hello-Agents 的官方材料出发，可以确认的是：**Datawhale 是一个以开源、免费和共同学习为鲜明主张的社区，Hello-Agents 是它发起并承载的系统性智能体学习教程** [S1-1]。它重视把学习者从大模型的使用者培养成智能体系统的构建者，并以理论结合实战的课程结构来落实这一目标 [S1-1][S2-1]。

本报告只回答“从 Hello-Agents 项目能看到怎样的 Datawhale”。它不是对组织成立时间、人数规模或治理结构的完整画像；这些问题需要补充组织自身的正式资料。

## 分主题分析

### 1. 社区角色：开源学习项目的发起者与承载者

Hello-Agents README 直接把项目归为 Datawhale 社区的系统性智能体学习教程，并把“Datawhale 开源免费、完全免费学习所有内容、与社区共同成长”列为学习者的收益 [S1-1]。这说明在该项目中，社区的定位不是单纯的分发渠道，而是开源教育内容和共同学习的组织载体。

项目还明确希望读者从大语言模型的“使用者”转变为“构建者”，面向的是愿意理解原理并亲手实现的 AI 开发者、软件工程师、学生和自学者 [S1-1]。GitHub 的 `datawhalechina` 组织主页则提供了观察其公开成果的窗口 [S1-2]。

### 2. 学习产品：从基础原理到完整项目

Hello-Agents 的课程设计体现出两个特点：

- **体系化。** 内容从智能体与语言模型基础，走到经典范式、框架开发、记忆与上下文、通信协议、强化学习与性能评估，再进入综合案例和毕业设计 [S2-1]。
- **重实践。** 除了理论，学习者还会接触低代码平台与主流框架，并基于从零构建的 HelloAgents 框架完成真实项目；自动化深度研究智能体就是其中的综合案例 [S2-1][S3-1]。

因此，从学习产品看，Datawhale 在这套材料中体现的是一种“开源教程 + 自研框架 + 真实项目”的学习路径，而非只提供零散文章 [S2-1]。

### 3. 参与方式：公开阅读、反馈与共创

公开仓库把教程文档、章节代码与社区共创项目放在一起，便于读者边读边验证 [S3-1]。想提问或讨论习题，可以通过 GitHub Discussions；想贡献内容，README 欢迎 PR [S3-1][S3-2]。`Co-creation-projects` 目录则展示了学习者共同完成的项目，说明参与不仅限于消费教程，也包括共建案例 [S3-1][S3-3]。

## 风险、限制与待验证问题

- **这是一份项目视角的社区画像。** 当前演示只使用 Hello-Agents 官方文档与仓库入口，未独立核实成立年份、注册主体、成员规模或商业关系。
- **信息有时效性。** 课程目录、贡献流程和社区活动可能更新，应以官方最新页面为准。
- **官方材料天然带有自我描述。** “开源免费、共同成长”是 README 的明确主张；若要评估实际开放程度或影响力，还需要检查许可证、提交记录、社区讨论与第三方资料。

## 参考来源

- [S1-1] Hello-Agents 官方 README · 项目介绍与开源理念 — https://github.com/datawhalechina/hello-agents/blob/main/README.md
- [S1-2] datawhalechina · GitHub 组织主页 — https://github.com/datawhalechina
- [S2-1] Hello-Agents 官方 README · 内容导航与学习路线 — https://github.com/datawhalechina/hello-agents/blob/main/README.md
- [S2-2] Hello-Agents 在线阅读站 — https://datawhalechina.github.io/hello-agents/
- [S3-1] datawhalechina/hello-agents · GitHub 仓库 — https://github.com/datawhalechina/hello-agents
- [S3-2] Hello-Agents Discussions — https://github.com/datawhalechina/hello-agents/discussions
- [S3-3] Hello-Agents · Co-creation-projects — https://github.com/datawhalechina/hello-agents/tree/main/Co-creation-projects
""",
)


SCENARIOS = (DEEP_RESEARCH, DATAWHALE)


def select_scenario(topic: str) -> DemoScenario:
    """Resolve a demo topic; unsupported questions are rejected honestly."""
    normalised = topic.strip().lower()
    if "datawhale" in normalised:
        return DATAWHALE
    if any(token in normalised for token in ("深度研究", "deepresearch", "deep research", "研究智能体", "自动化研究")):
        return DEEP_RESEARCH
    raise ValueError(
        "离线演示目前只内置了两个示范选题。请点击页面上的示例选题，"
        "或切换到「实时研究」并配置模型与搜索服务。"
    )
