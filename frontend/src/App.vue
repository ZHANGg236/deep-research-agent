<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import MarkdownView from "./components/MarkdownView.vue";
import { fetchMeta, streamResearch } from "./services/api";
import type {
  DemoOption,
  EvidenceSource,
  LogEntry,
  Meta,
  ResearchMode,
  ResearchPayload,
  ResearchStats,
  ResearchStatus,
  ResearchTask,
  StreamEvent,
  TaskEventPayload,
  TaskStatus,
} from "./types";

const FALLBACK_DEMOS: DemoOption[] = [
  { key: "deep-research", topic: "自动化深度研究智能体如何工作？", subtitle: "拆解 Hello-Agents 第十四章" },
  { key: "datawhale", topic: "Datawhale 是一个什么样的组织？", subtitle: "从官方项目材料观察社区" },
];

const view = ref<"landing" | "workspace">("landing");
const meta = ref<Meta | null>(null);
const metaLoading = ref(true);
const metaError = ref("");
const form = reactive<{ topic: string; mode: ResearchMode; searchApi: string }>({
  topic: "自动化深度研究智能体如何工作？",
  mode: "demo",
  searchApi: "duckduckgo",
});
const formError = ref("");
const selectedEvidenceId = ref<string | null>(null);
const logsEl = ref<HTMLElement | null>(null);
let controller: AbortController | null = null;
let clock: ReturnType<typeof setInterval> | null = null;
let lastPayload: ResearchPayload | null = null;
let logSequence = 0;

const demos = computed(() => (meta.value?.demos?.length ? meta.value.demos : FALLBACK_DEMOS));
const liveReady = computed(() => Boolean(meta.value?.live_ready));

const research = reactive({
  status: "idle" as ResearchStatus,
  phase: "idle",
  topic: "",
  mode: "demo" as ResearchMode,
  tasks: [] as ResearchTask[],
  evidence: [] as EvidenceSource[],
  logs: [] as LogEntry[],
  report: "",
  error: "",
  stats: null as ResearchStats | null,
  startedAt: 0,
  elapsedMs: 0,
  finalNoteId: "" as string | null,
  finalNotePath: "" as string | null,
});

const isActive = computed(() =>
  ["planning", "researching", "reporting"].includes(research.status),
);
const isDemo = computed(() => research.mode === "demo");
const completedTasks = computed(() => research.tasks.filter((task) => task.status === "completed").length);
const hasTodos = computed(() => research.tasks.length > 0);
const progress = computed(() => {
  if (research.status === "completed") return 100;
  let value = research.status === "planning" || !hasTodos.value ? 6 : 15;
  if (hasTodos.value) {
    const n = research.tasks.length;
    for (const task of research.tasks) {
      if (["completed", "skipped", "failed"].includes(task.status)) value += 65 / n;
      else if (task.status === "in_progress") value += 16 / n;
    }
  }
  if (research.status === "reporting") value = Math.max(value, 82);
  return Math.min(96, Math.round(value));
});
const ringOffset = computed(() => 201.06 - (201.06 * progress.value) / 100);

const citedIds = computed(() => {
  const found = new Set<string>();
  const pattern = /[\[【]\s*(S\d+-\d+)\s*[\]】]/g;
  const texts = [research.report, ...research.tasks.map((task) => task.summary || "")];
  for (const text of texts) {
    for (const match of text.matchAll(pattern)) found.add(match[1]);
  }
  return found;
});

const activeHeadline = computed(() => {
  if (research.status === "planning") return "正在拆解研究主题";
  if (research.status === "reporting") return "正在把发现写成报告";
  if (research.status === "completed") return "研究已经完成";
  if (research.status === "error") return "研究在途中遇到了问题";
  if (research.status === "cancelled") return "已停止本次研究";
  if (research.status === "researching") return "正在逐项检索、提炼证据";
  return "准备开始研究";
});

const headlineDetail = computed(() => {
  if (research.status === "planning") return "规划专家正在分析主题，拆出互补、可检索的子任务。";
  if (research.status === "reporting") return `整合 ${completedTasks.value} 份任务发现，对齐引用编号并生成结构化报告。`;
  if (research.status === "completed") return "所有结论与引用已就绪，可在右侧证据夹回溯来源。";
  if (research.status === "error") return research.error || "请检查模型或搜索服务配置后重试。";
  if (research.status === "cancelled") return "已保留当前进度与部分内容，你可以重新开始同一研究。";
  if (research.status === "researching") return hasTodos.value ? `已完成 ${completedTasks.value} / ${research.tasks.length} 个子任务。` : "正在准备第一批子任务。";
  return "研究任务将按规划、执行、报告三阶段推进。";
});

function phaseClass(phase: "planning" | "researching" | "reporting") {
  if (research.status === "completed") return "done";
  const order = { planning: 0, researching: 1, reporting: 2 } as const;
  const current =
    research.status === "planning" ? 0 : research.status === "researching" ? 1 : research.status === "reporting" ? 2 : research.status === "error" || research.status === "cancelled" ? -1 : 0;
  if (current > order[phase]) return "done";
  if (current === order[phase]) return "active";
  return "pending";
}

function formatClock(ms: number) {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}
function formatSeconds(ms: number) {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}
function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}
function taskNumber(id: number) {
  return String(id).padStart(2, "0");
}
function statusLabel(status: TaskStatus) {
  return { pending: "待开始", in_progress: "进行中", completed: "已完成", skipped: "已跳过", failed: "失败" }[status];
}
function logKindLabel(kind: LogEntry["kind"]) {
  return { phase: "阶段", search: "检索", note: "笔记", task: "任务", report: "报告", system: "系统", error: "异常" }[kind];
}

async function loadMeta() {
  metaLoading.value = true;
  metaError.value = "";
  try {
    const payload = await fetchMeta();
    meta.value = payload;
    if (!form.topic) form.topic = payload.demos?.[0]?.topic || FALLBACK_DEMOS[0].topic;
    form.mode = payload.mode;
    form.searchApi = payload.search_api;
  } catch (error) {
    metaError.value = error instanceof Error ? error.message : "无法加载服务配置";
  } finally {
    metaLoading.value = false;
  }
}

function chooseDemo(demo: DemoOption) {
  form.topic = demo.topic;
  form.mode = "demo";
  formError.value = "";
}

function submitResearch() {
  formError.value = "";
  const topic = form.topic.trim();
  if (!topic) {
    formError.value = "请先写下你想研究的问题。";
    return;
  }
  if (form.mode === "live" && meta.value && !liveReady.value) {
    formError.value = "实时模式尚未配置模型。请先填写 backend/.env，或切换到离线演示。";
    return;
  }
  if (metaError.value) {
    loadMeta();
    formError.value = "尚未连接到研究服务，正在尝试重连……";
    return;
  }
  const payload: ResearchPayload = { topic, mode: form.mode };
  if (form.mode === "live" && form.searchApi) payload.search_api = form.searchApi;
  void startResearch(payload);
}

function resetState(payload: ResearchPayload) {
  stopClock();
  research.status = "planning";
  research.phase = "planning";
  research.topic = payload.topic;
  research.mode = payload.mode;
  research.tasks = [];
  research.evidence = [];
  research.logs = [];
  research.report = "";
  research.error = "";
  research.stats = null;
  research.startedAt = Date.now();
  research.elapsedMs = 0;
  research.finalNoteId = null;
  research.finalNotePath = null;
  selectedEvidenceId.value = null;
  logSequence = 0;
}

async function startResearch(payload: ResearchPayload) {
  controller?.abort();
  controller = new AbortController();
  const activeController = controller;
  lastPayload = payload;
  resetState(payload);
  view.value = "workspace";
  addLog("phase", "研究任务已创建，正在初始化三阶段流程");
  startClock();
  try {
    await streamResearch(payload, handleEvent, activeController.signal);
    if (controller === activeController && isActive.value) {
      failResearch("研究连接已中断，未收到最终报告。你可以重新开始本次研究。");
    }
  } catch (error) {
    if (activeController.signal.aborted) return;
    if (controller === activeController) {
      failResearch(error instanceof Error ? error.message : "与后端的连接异常中断，请确认服务仍在运行。");
    }
  }
}

function startClock() {
  stopClock();
  clock = setInterval(() => {
    if (isActive.value) research.elapsedMs = Date.now() - research.startedAt;
  }, 100);
}
function stopClock() {
  if (clock !== null) {
    clearInterval(clock);
    clock = null;
  }
}
function addLog(kind: LogEntry["kind"], text: string, taskId?: number) {
  if (!text) return;
  const last = research.logs[research.logs.length - 1];
  if (last && last.kind === kind && last.text === text) return;
  research.logs.push({ id: ++logSequence, at: Math.max(0, Date.now() - research.startedAt), kind, text, taskId });
  if (research.logs.length > 160) research.logs.splice(0, research.logs.length - 160);
}
function failResearch(message: string) {
  if (research.status === "completed" || research.status === "cancelled") return;
  research.status = "error";
  research.error = message;
  stopClock();
  addLog("error", message);
}
function cancelResearch() {
  if (!isActive.value) return;
  research.status = "cancelled";
  stopClock();
  addLog("system", "已按你的要求停止本次研究");
  controller?.abort();
  controller = null;
}
function backToLanding() {
  controller?.abort();
  controller = null;
  stopClock();
  research.status = "idle";
  view.value = "landing";
}
function retryResearch() {
  if (lastPayload) void startResearch(lastPayload);
}

function emptyTask(id: number, payload: Partial<TaskEventPayload> = {}): ResearchTask {
  return {
    id,
    title: payload.title || `研究任务 ${id}`,
    intent: payload.intent || "",
    query: "",
    status: (payload.status || "pending") as TaskStatus,
    summary: payload.summary || null,
    liveSummary: "",
    sources_summary: payload.sources_summary || "",
    evidence: payload.evidence || [],
    citations: payload.citations || [],
    backend: payload.backend || "",
    note_id: payload.note_id || null,
    note_path: payload.note_path || null,
  };
}
function findTask(id: number, payload: Partial<TaskEventPayload> = {}) {
  let task = research.tasks.find((item) => item.id === id);
  if (!task) {
    task = emptyTask(id, payload);
    research.tasks.push(task);
    research.tasks.sort((a, b) => a.id - b.id);
  }
  return task;
}
function mergeEvidence(items: EvidenceSource[] | undefined) {
  if (!items?.length) return;
  for (const source of items) {
    if (!source || !/^https?:\/\//i.test(source.url || "")) continue;
    const index = research.evidence.findIndex((item) => item.id === source.id);
    if (index >= 0) research.evidence[index] = source;
    else research.evidence.push(source);
  }
  if (!selectedEvidenceId.value) selectedEvidenceId.value = items[0].id;
}

function handleEvent(event: StreamEvent) {
  switch (event.type) {
    case "phase": {
      const phase = String(event.phase || "");
      if (phase) {
        research.phase = phase;
        if (phase === "planning" || phase === "researching" || phase === "reporting") {
          research.status = phase;
        }
      }
      if (["planning", "reporting", "researching"].includes(phase)) addLog("phase", String(event.message || activeHeadline.value));
      break;
    }
    case "status":
      addLog("system", String(event.message || ""), typeof event.task_id === "number" ? event.task_id : undefined);
      break;
    case "todo_list": {
      const tasks = Array.isArray(event.tasks) ? (event.tasks as Partial<ResearchTask>[]) : [];
      research.tasks = tasks.map((item) => {
        const base = emptyTask(Number(item.id), item as Partial<TaskEventPayload>);
        return {
          ...base,
          query: String(item.query || ""),
          stream_token: item.stream_token,
          liveSummary: "",
        } as ResearchTask;
      });
      addLog("task", `研究规划完成，共 ${research.tasks.length} 个子任务`);
      break;
    }
    case "task_status": {
      const payload = event as unknown as TaskEventPayload;
      const task = findTask(Number(payload.task_id), payload);
      if (payload.title) task.title = payload.title;
      if (payload.intent) task.intent = payload.intent;
      if (payload.note_id !== undefined) task.note_id = payload.note_id;
      if (payload.note_path !== undefined) task.note_path = payload.note_path;
      if (payload.status) task.status = payload.status;
      if (payload.evidence) {
        task.evidence = payload.evidence;
        mergeEvidence(payload.evidence);
      }
      if (payload.sources_summary !== undefined) task.sources_summary = payload.sources_summary;
      if (payload.citations) task.citations = payload.citations;
      if (payload.backend) task.backend = payload.backend;
      if (payload.status === "in_progress") {
        addLog("task", `开始处理「${task.title}」`, task.id);
      } else if (payload.status === "completed") {
        task.summary = payload.summary || task.liveSummary || "暂无可用信息";
        task.liveSummary = task.summary;
        addLog("task", `完成「${task.title}」 · ${task.evidence.length} 条证据 / ${task.citations.length} 个引用`, task.id);
      } else if (payload.status === "skipped") {
        task.summary = payload.summary || task.liveSummary || "本轮未获得可用证据。";
        task.liveSummary = task.summary;
        addLog("task", `跳过「${task.title}」 · 未取得有效来源`, task.id);
      } else if (payload.status === "failed") {
        task.summary = payload.summary || task.liveSummary || null;
        addLog("error", `「${task.title}」执行失败：${payload.detail || "请检查服务日志"}`, task.id);
      }
      break;
    }
    case "sources": {
      const payload = event as unknown as TaskEventPayload;
      const task = findTask(Number(payload.task_id), payload);
      if (payload.evidence) {
        task.evidence = payload.evidence;
        mergeEvidence(payload.evidence);
      }
      if (payload.sources_summary !== undefined) task.sources_summary = payload.sources_summary;
      if (typeof event.latest_sources === "string") task.sources_summary = event.latest_sources;
      if (typeof event.backend === "string") task.backend = event.backend;
      break;
    }
    case "task_summary_chunk": {
      const task = findTask(Number(event.task_id));
      task.liveSummary += String(event.content || "");
      if (task.status === "pending") task.status = "in_progress";
      break;
    }
    case "tool_call": {
      const tool = String(event.tool || "tool");
      const agent = String(event.agent || "研究智能体");
      const taskId = typeof event.task_id === "number" ? event.task_id : undefined;
      const params = (event.parameters || {}) as Record<string, unknown>;
      if (tool === "note") {
        const action = String(params.action || "update");
        const what = action === "create" ? "创建任务笔记" : action === "update" ? "写回阶段成果" : `执行 ${action}`;
        addLog("note", `NoteTool · ${what}`, taskId);
      } else if (tool === "demo_corpus") {
        addLog("search", `${agent} · 内置示范语料命中来源`, taskId);
      } else if (tool === "search") {
        addLog("search", `${agent} · 网页检索`, taskId);
      } else {
        addLog("search", `${agent} 调用工具 ${tool}`, taskId);
      }
      break;
    }
    case "report_note":
      research.finalNoteId = typeof event.note_id === "string" ? event.note_id : null;
      research.finalNotePath = typeof event.note_path === "string" ? event.note_path : null;
      addLog("report", "最终结论已写入 NoteTool 研究报告笔记");
      break;
    case "final_report": {
      research.report = String(event.report || "");
      research.status = "completed";
      research.phase = "completed";
      const stats = event.stats as ResearchStats | undefined;
      if (stats) {
        research.stats = stats;
        research.elapsedMs = Number(stats.elapsed_ms || research.elapsedMs);
      } else {
        research.elapsedMs = Date.now() - research.startedAt;
      }
      if (Array.isArray(event.evidence)) {
        research.evidence = (event.evidence as EvidenceSource[]).filter((item) => item && /^https?:\/\//i.test(item.url || ""));
      }
      if (Array.isArray(event.todo_items)) {
        for (const raw of event.todo_items as Partial<ResearchTask>[]) {
          const task = findTask(Number(raw.id), raw as Partial<TaskEventPayload>);
          Object.assign(task, raw);
          task.liveSummary = String(raw.summary || task.liveSummary || "");
        }
      }
      stopClock();
      addLog("report", `最终报告已生成 · ${research.evidence.length} 条证据入库`);
      break;
    }
    case "error":
      failResearch(String(event.detail || "研究执行失败，请稍后重试。"));
      break;
    case "done":
      if (isActive.value && research.report) research.status = "completed";
      break;
  }
}

function selectEvidence(id: string) {
  if (!research.evidence.some((item) => item.id === id)) return;
  selectedEvidenceId.value = id;
  nextTick(() => {
    document.getElementById(`evidence-${id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
}

watch(
  () => research.logs.length,
  () => nextTick(() => {
    if (logsEl.value) logsEl.value.scrollTop = logsEl.value.scrollHeight;
  }),
);

onMounted(() => void loadMeta());
onBeforeUnmount(() => {
  controller?.abort();
  stopClock();
});
</script>

<template>
  <div v-if="view === 'landing'" class="landing">
    <div class="landing-grid" aria-hidden="true"></div>
    <div class="landing-orb orb-one" aria-hidden="true"></div>
    <div class="landing-orb orb-two" aria-hidden="true"></div>

    <header class="landing-nav">
      <a class="brand" href="#" aria-label="DeepScope 首页" @click.prevent>
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 44 44">
            <circle cx="22" cy="22" r="13.5" fill="none" stroke="currentColor" stroke-width="2.4" />
            <ellipse cx="22" cy="22" rx="19" ry="7" fill="none" stroke="currentColor" stroke-width="2.4" transform="rotate(-32 22 22)" />
            <circle cx="22" cy="22" r="4.2" fill="var(--accent)" />
          </svg>
        </span>
        <span class="brand-word">DeepScope<small>深度研究台</small></span>
      </a>
      <div class="edition">
        <span class="edition-dot"></span>
        HELLO-AGENTS <i>/</i> CHAPTER 14
      </div>
    </header>

    <main class="landing-main">
      <section class="hero">
        <div class="hero-kicker"><span></span>AUTONOMOUS RESEARCH WORKBENCH</div>
        <h1>让每一个结论，<br /><em>都有迹可循。</em></h1>
        <p class="hero-lead">
          把一个问题交给研究智能体：自主规划子任务，持续检索与提炼，再把分散的信息写成一份<strong>可读、可追溯</strong>的研究报告。
        </p>
        <div class="pipeline" aria-label="研究三阶段">
          <div class="pipeline-node"><b>01</b><span>规划<small>拆解主题为 TODOs</small></span></div>
          <i></i>
          <div class="pipeline-node"><b>02</b><span>执行<small>检索、总结、记笔记</small></span></div>
          <i></i>
          <div class="pipeline-node"><b>03</b><span>报告<small>整合证据并标注引用</small></span></div>
        </div>
        <div class="hero-enhancements">
          <span><i>＋</i> 可核验证据链</span>
          <span><i>＋</i> 零配置离线演示</span>
          <small>基于 Hello-Agents 第十四章复现与增强</small>
        </div>
      </section>

      <section class="composer-shell">
        <div class="orbit-decor" aria-hidden="true"><span></span><span></span><b>14</b></div>
        <form class="composer" @submit.prevent="submitResearch">
          <header class="composer-head">
            <div>
              <span class="overline">RESEARCH BRIEF</span>
              <h2>今天，想研究什么？</h2>
            </div>
            <span class="ready-pill" :class="{ offline: metaError }"><i></i>{{ metaError ? "服务离线" : metaLoading ? "连接中" : "READY" }}</span>
          </header>

          <div class="field-group">
            <label for="research-topic">研究主题</label>
            <div class="textarea-wrap">
              <textarea
                id="research-topic"
                v-model="form.topic"
                rows="4"
                maxlength="4000"
                placeholder="例如：自动化深度研究智能体如何工作？"
                @keydown.ctrl.enter.prevent="submitResearch"
                @keydown.meta.enter.prevent="submitResearch"
              ></textarea>
              <span class="char-count">{{ form.topic.length }} / 4000</span>
            </div>
          </div>

          <div class="sample-block">
            <span>没有灵感？试试示范选题</span>
            <div class="sample-list">
              <button v-for="demo in demos" :key="demo.key" type="button" class="sample-chip" :title="demo.subtitle" @click="chooseDemo(demo)">
                {{ demo.topic }} <span>↗</span>
              </button>
            </div>
          </div>

          <div class="mode-block">
            <div class="mode-label-row">
              <span>研究模式</span>
              <small v-if="metaLoading">正在读取后端能力…</small>
            </div>
            <div class="mode-switch" role="radiogroup" aria-label="研究模式">
              <button type="button" role="radio" :aria-checked="form.mode === 'demo'" :class="{ active: form.mode === 'demo' }" @click="form.mode = 'demo'; formError = ''">
                <span class="radio-dot"></span><span><b>离线演示</b><small>零配置 · 内置语料</small></span>
              </button>
              <button type="button" role="radio" :aria-checked="form.mode === 'live'" :class="{ active: form.mode === 'live' }" @click="form.mode = 'live'; formError = ''">
                <span class="radio-dot"></span><span><b>实时研究</b><small>真实模型 · 实时检索</small></span>
                <i v-if="meta && !liveReady" class="tiny-lock" title="需要后端配置模型密钥">需配置</i>
              </button>
            </div>
            <div v-if="form.mode === 'live'" class="live-options">
              <label for="search-api">搜索后端</label>
              <select id="search-api" v-model="form.searchApi">
                <option v-for="option in meta?.search_options || ['duckduckgo','tavily','perplexity','searxng','advanced']" :key="option" :value="option">{{ option }}</option>
              </select>
              <p v-if="meta && !liveReady" class="mode-hint warn">实时研究尚未配置模型。复制 <code>backend/.env.example</code> 为 <code>backend/.env</code>，填写模型凭据后重启后端。</p>
              <p v-else class="mode-hint">将调用 {{ meta?.llm_provider || "已配置的" }} · {{ meta?.llm_model || "模型" }} 与 {{ form.searchApi }} 搜索，把你的主题与检索词发送给对应服务。</p>
            </div>
            <p v-else class="mode-hint">演示模式使用内置示范资料，不访问网络、不调用模型，也不会消耗任何 API 额度。</p>
          </div>

          <div v-if="metaError" class="connection-alert">
            <span><b>无法连接研究服务</b><small>请确认后端已在 8000 端口启动。{{ metaError }}</small></span>
            <button type="button" @click="loadMeta">重试连接</button>
          </div>
          <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>

          <button type="submit" class="start-button" :disabled="metaLoading || !form.topic.trim()">
            <span class="start-label"><i class="spark-icon">✦</i>{{ form.mode === "demo" ? "开始演示研究" : "开始实时研究" }}</span>
            <span class="start-arrow" aria-hidden="true">→</span>
          </button>
          <footer class="composer-foot">
            <span>预计生成 3–5 项子任务，让证据先于结论。</span>
            <span><kbd>Ctrl</kbd><kbd>↵</kbd> 开始</span>
          </footer>
        </form>
        <div class="composer-note"><span class="note-dot"></span>来源可定位，不代表已独立核实；请对关键结论回到原文。</div>
      </section>
    </main>
    <footer class="landing-footer"><span>DeepScope / An open research notebook</span><span>规划 · 检索 · 证据 · 成稿</span></footer>
  </div>

  <div v-else class="workspace">
    <header class="workspace-top">
      <div class="top-left">
        <button class="brand brand-compact" type="button" aria-label="返回首页" @click="backToLanding">
          <span class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 44 44"><circle cx="22" cy="22" r="13.5" fill="none" stroke="currentColor" stroke-width="2.4"/><ellipse cx="22" cy="22" rx="19" ry="7" fill="none" stroke="currentColor" stroke-width="2.4" transform="rotate(-32 22 22)"/><circle cx="22" cy="22" r="4.2" fill="var(--accent)"/></svg>
          </span>
          <span class="brand-word">DeepScope</span>
        </button>
        <span class="top-divider"></span>
        <span class="top-crumb">研究台 <i>/</i> {{ isDemo ? "离线演示" : "实时研究" }}</span>
      </div>
      <div class="top-right">
        <span class="mode-badge" :class="{ demo: isDemo }"><i></i>{{ isDemo ? "DEMO · 内置示范语料" : "LIVE · 实时检索" }}</span>
        <span class="run-clock"><i></i>{{ formatClock(research.elapsedMs) }}</span>
        <button type="button" class="new-research" @click="backToLanding"><span>＋</span> 新研究</button>
      </div>
    </header>

    <div class="workspace-grid">
      <aside class="rail" aria-label="研究进度与任务">
        <div class="rail-head">
          <span class="overline">RESEARCH BLUEPRINT</span>
          <h1>{{ research.topic }}</h1>
        </div>

        <div class="progress-card">
          <div class="ring">
            <svg viewBox="0 0 80 80" aria-hidden="true">
              <circle cx="40" cy="40" r="32" class="ring-track" />
              <circle cx="40" cy="40" r="32" class="ring-value" :stroke-dashoffset="ringOffset" />
            </svg>
            <span><b>{{ progress }}</b><small>%</small></span>
          </div>
          <div class="progress-copy">
            <span class="progress-label">{{ isActive ? "进行中" : research.status === "completed" ? "已完成" : research.status === "cancelled" ? "已取消" : research.status === "error" ? "已中断" : "准备中" }}</span>
            <strong>{{ activeHeadline }}</strong>
            <small>{{ isDemo ? "离线演示 · 不联网" : "实时研究 · 证据驱动" }}</small>
          </div>
        </div>

        <div class="phase-list">
          <div class="phase-item" :class="phaseClass('planning')">
            <span class="phase-dot"><i></i></span>
            <div><b>规划</b><small>拆解为互补的 TODOs</small></div>
            <span class="phase-state">{{ phaseClass("planning") === "done" ? "完成" : phaseClass("planning") === "active" ? "进行中" : "等待" }}</span>
          </div>
          <div class="phase-item" :class="phaseClass('researching')">
            <span class="phase-dot"><i></i></span>
            <div><b>执行</b><small>检索、总结并记录证据</small></div>
            <span class="phase-state">{{ phaseClass("researching") === "done" ? "完成" : phaseClass("researching") === "active" ? "进行中" : "等待" }}</span>
          </div>
          <div class="phase-item" :class="phaseClass('reporting')">
            <span class="phase-dot"><i></i></span>
            <div><b>报告</b><small>整合发现、校验引用</small></div>
            <span class="phase-state">{{ phaseClass("reporting") === "done" ? "完成" : phaseClass("reporting") === "active" ? "进行中" : "等待" }}</span>
          </div>
        </div>

        <section class="todo-section">
          <header class="rail-section-head"><span>TODOS</span><b>{{ research.tasks.length || "—" }}</b><small>{{ completedTasks }} / {{ research.tasks.length || "…" }} 完成</small></header>
          <div v-if="!research.tasks.length" class="todo-skeleton">
            <div class="skeleton-row"><i></i><span></span></div>
            <div class="skeleton-row"><i></i><span></span></div>
            <div class="skeleton-row"><i></i><span></span></div>
            <p>规划专家正在梳理研究路径…</p>
          </div>
          <div v-else class="todo-list">
            <article v-for="task in research.tasks" :key="task.id" class="todo-card" :class="task.status">
              <div class="todo-index"><span v-if="task.status === 'completed'">✓</span><span v-else-if="task.status === 'failed'">!</span><span v-else>{{ taskNumber(task.id) }}</span></div>
              <div class="todo-copy">
                <h3>{{ task.title }}</h3>
                <p>{{ task.intent }}</p>
                <span class="todo-status"><i></i>{{ statusLabel(task.status) }}<template v-if="task.evidence.length"> · {{ task.evidence.length }} 来源</template></span>
              </div>
            </article>
          </div>
        </section>

        <section class="log-section">
          <header class="rail-section-head"><span>ACTIVITY</span><small>研究日志</small></header>
          <div ref="logsEl" class="log-feed" aria-live="polite">
            <div v-for="log in research.logs" :key="log.id" class="log-row" :class="log.kind">
              <time>{{ formatClock(log.at) }}</time>
              <span class="log-kind">{{ logKindLabel(log.kind) }}</span>
              <p>{{ log.text }}</p>
            </div>
            <div v-if="isActive" class="log-typing"><i></i><i></i><i></i></div>
          </div>
        </section>
      </aside>

      <main class="research-main">
        <div class="main-scroll">
          <template v-if="research.report">
            <header class="report-meta">
              <div>
                <span class="overline">RESEARCH REPORT <i>/</i> 最终报告</span>
                <h2>{{ activeHeadline }}</h2>
              </div>
              <span class="complete-seal"><i>✓</i> COMPLETE</span>
            </header>
            <div class="report-stats">
              <div><small>用时</small><b>{{ formatSeconds(research.stats?.elapsed_ms ?? research.elapsedMs) }}</b></div>
              <div><small>子任务</small><b>{{ completedTasks }}<i>/{{ research.tasks.length }}</i></b></div>
              <div><small>证据来源</small><b>{{ research.evidence.length }}</b></div>
              <div class="accent"><small>已引用编号</small><b>{{ citedIds.size }}</b></div>
              <span class="report-mode">{{ isDemo ? "离线演示生成" : "实时检索生成" }}</span>
            </div>
            <article class="report-prose">
              <MarkdownView :source="research.report" @evidence="selectEvidence" />
            </article>
            <footer class="report-foot">
              <div class="report-foot-mark">✦</div>
              <div><b>证据优先于语气。</b><span>报告由 DeepScope 研究智能体生成。点击蓝色编号可定位右侧来源；重要结论请打开原文核对。</span></div>
              <span v-if="research.finalNotePath" class="note-file" :title="research.finalNotePath">笔记已归档 · {{ research.finalNoteId }}</span>
            </footer>
          </template>

          <template v-else>
            <header class="working-head">
              <div>
                <span class="overline">{{ research.status === "planning" ? "PLANNING" : research.status === "reporting" ? "SYNTHESIS" : research.status === "error" || research.status === "cancelled" ? "PAUSED" : "LIVE RESEARCH" }} <i>/</i> 实时研究台</span>
                <h2>{{ activeHeadline }}</h2>
                <p>{{ headlineDetail }}</p>
              </div>
              <div class="working-signal" :class="{ stopped: research.status === 'error' || research.status === 'cancelled' }">
                <span></span><span></span><span></span>
              </div>
            </header>

            <div v-if="research.status === 'error' || research.status === 'cancelled'" class="state-banner" :class="research.status">
              <div class="state-icon">{{ research.status === "error" ? "!" : "Ⅱ" }}</div>
              <div>
                <b>{{ research.status === "error" ? "研究未能继续" : "研究已停止，进度已保留" }}</b>
                <p>{{ research.status === "error" ? research.error : "你可以重新运行同一主题，或回到首页换一个问题。" }}</p>
              </div>
              <button v-if="lastPayload" type="button" @click="retryResearch">{{ research.status === "cancelled" ? "重新开始" : "重试研究" }} <span>↗</span></button>
            </div>

            <div v-if="research.status === 'planning' && !research.tasks.length" class="planning-stage">
              <div class="planning-visual" aria-hidden="true">
                <div class="orbit-ring ring-a"><i></i><i></i><i></i></div>
                <div class="orbit-ring ring-b"></div>
                <div class="orbit-core">✦</div>
              </div>
              <b>规划专家正在阅读主题…</b>
              <p>把大问题拆成互补的小问题，是深度研究的第一步。</p>
              <div class="planning-lines"><span></span><span></span><span></span></div>
            </div>

            <div v-else class="live-findings">
              <article v-for="task in research.tasks" :key="task.id" class="finding-card" :class="task.status">
                <header class="finding-head">
                  <span class="finding-index">{{ taskNumber(task.id) }}</span>
                  <div><h3>{{ task.title }}</h3><p>{{ task.intent }}</p></div>
                  <span class="finding-state"><i></i>{{ statusLabel(task.status) }}</span>
                </header>
                <div v-if="task.query" class="finding-query"><span>QUERY</span><code>{{ task.query }}</code></div>
                <div v-if="task.status === 'pending'" class="finding-wait"><span></span><span></span></div>
                <div v-else-if="task.liveSummary || task.summary" class="finding-body">
                  <MarkdownView :source="task.liveSummary || task.summary || ''" @evidence="selectEvidence" />
                  <i v-if="task.status === 'in_progress'" class="typing-caret"></i>
                </div>
                <div v-else-if="task.status === 'in_progress'" class="finding-searching">
                  <span class="mini-spinner"></span>
                  <div><b>{{ task.evidence.length ? "正在提炼证据与结论" : "正在检索资料" }}</b><small>{{ task.evidence.length ? `已找到 ${task.evidence.length} 条来源，准备生成回答…` : "搜索工具正在查找可用来源…" }}</small></div>
                </div>
                <div v-else-if="task.status === 'failed'" class="finding-failed">该子任务执行失败，其余任务仍会继续。</div>
                <footer v-if="task.evidence.length" class="finding-foot"><span>证据 {{ task.evidence.length }}</span><span>引用 {{ task.citations.length || "生成中" }}</span><span v-if="task.note_id">笔记已同步</span></footer>
              </article>

              <div v-if="research.status === 'reporting'" class="synthesis-card">
                <div class="synthesis-orbit"><i></i><i></i><span>✦</span></div>
                <div><b>正在整合所有发现，写成最终报告</b><p>保留引用编号 · 合并重复信息 · 检查证据边界</p></div>
                <div class="synthesis-dots"><i></i><i></i><i></i></div>
              </div>
            </div>
          </template>
        </div>
        <footer class="main-statusbar">
          <span><i :class="{ pulsing: isActive }"></i>{{ isActive ? activeHeadline : research.status === "completed" ? "研究已完成" : research.status === "cancelled" ? "研究已取消" : research.status === "error" ? "研究已中断" : "等待开始" }}</span>
          <span class="statusbar-center">{{ research.tasks.length ? `${completedTasks} / ${research.tasks.length} 子任务` : "尚未生成 TODOs" }} <i>·</i> {{ research.evidence.length }} 条证据</span>
          <button v-if="isActive" type="button" class="stop-button" @click="cancelResearch">停止研究 <span>■</span></button>
          <span v-else class="statusbar-mode">{{ isDemo ? "内置示范语料 · 非实时检索" : "真实检索 · 请核对原文" }}</span>
        </footer>
      </main>

      <aside class="evidence-panel" aria-label="证据夹">
        <header class="evidence-head">
          <div>
            <span class="overline">EVIDENCE LEDGER</span>
            <h2>证据夹 <sup>{{ research.evidence.length }}</sup></h2>
          </div>
          <span class="ledger-stamp" aria-hidden="true">VERIFIED IDs</span>
          <p>点击报告或总结里的蓝色编号，可定位到对应来源。可定位不等于已独立核实。</p>
          <div v-if="research.evidence.length" class="ledger-meter">
            <span>已入库 {{ research.evidence.length }}</span>
            <span>被引用 {{ citedIds.size }}</span>
          </div>
        </header>
        <div class="evidence-body">
          <div v-if="!research.evidence.length" class="evidence-empty">
            <div class="empty-orbit"><span></span><i></i><b>⌕</b></div>
            <h3>证据正在路上</h3>
            <p>每完成一次检索，来源会被自动去重、编号并汇集到这里。</p>
            <div class="empty-format"><span>S1-1</span><small>任务编号</small><i>·</i><span>01</span><small>来源序号</small></div>
          </div>
          <TransitionGroup v-else name="evidence" tag="div" class="evidence-list">
            <article v-for="source in research.evidence" :id="`evidence-${source.id}`" :key="source.id" class="evidence-card" :class="{ selected: selectedEvidenceId === source.id, cited: citedIds.has(source.id) }" @click="selectEvidence(source.id)">
              <div class="evidence-top">
                <span class="evidence-id">{{ source.id }}</span>
                <span class="evidence-kind">{{ source.fetched_full_text ? "已摘录正文" : "来源入口" }}</span>
                <span v-if="citedIds.has(source.id)" class="cited-mark"><i>✓</i> 已引用</span>
              </div>
              <h3>{{ source.title }}</h3>
              <p class="evidence-snippet">{{ source.snippet || "搜索服务未返回摘要，请打开原文查看。" }}</p>
              <a class="evidence-link" :href="source.url" target="_blank" rel="noopener noreferrer" @click.stop>
                <span class="domain-icon">{{ hostOf(source.url).charAt(0).toUpperCase() }}</span>
                <span class="domain-copy"><b>{{ hostOf(source.url) }}</b><small>打开原始来源</small></span>
                <span class="external-arrow">↗</span>
              </a>
            </article>
          </TransitionGroup>
        </div>
        <footer class="evidence-foot">
          <span class="legend"><i></i>已入库</span><span class="legend cited"><i></i>已在正文引用</span>
          <span class="evidence-source-tag">{{ isDemo ? "embedded demo corpus" : "hello_agents · search" }}</span>
        </footer>
      </aside>
    </div>
  </div>
</template>
