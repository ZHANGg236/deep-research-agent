export type ResearchMode = "demo" | "live";
export type ResearchStatus =
  | "idle"
  | "planning"
  | "researching"
  | "reporting"
  | "completed"
  | "error"
  | "cancelled";
export type TaskStatus = "pending" | "in_progress" | "completed" | "skipped" | "failed";

export interface DemoOption {
  key: string;
  topic: string;
  subtitle: string;
}

export interface Meta {
  mode: ResearchMode;
  live_ready: boolean;
  llm_provider: string;
  llm_model: string | null;
  search_api: string;
  search_options: string[];
  max_results_per_task: number;
  fetch_full_page: boolean;
  notes_enabled: boolean;
  demos: DemoOption[];
  chapter: {
    book: string;
    part: string;
    chapter: number;
    title: string;
  };
}

export interface EvidenceSource {
  id: string;
  task_id: number;
  title: string;
  url: string;
  snippet: string;
  backend: string;
  fetched_full_text: boolean;
}

export interface ResearchTask {
  id: number;
  title: string;
  intent: string;
  query: string;
  status: TaskStatus;
  summary: string | null;
  liveSummary: string;
  sources_summary: string;
  evidence: EvidenceSource[];
  citations: string[];
  backend: string;
  note_id: string | null;
  note_path: string | null;
  stream_token?: string | null;
}

export interface ResearchStats {
  mode: ResearchMode;
  tasks_total: number;
  tasks_completed: number;
  tasks_skipped: number;
  sources_total: number;
  cited_sources: number;
  elapsed_ms: number;
}

export interface LogEntry {
  id: number;
  at: number;
  kind: "phase" | "search" | "note" | "task" | "report" | "system" | "error";
  text: string;
  taskId?: number;
}

export interface ResearchPayload {
  topic: string;
  mode: ResearchMode;
  search_api?: string;
}

export interface StreamEvent {
  type: string;
  [key: string]: unknown;
}

export interface TaskEventPayload {
  task_id: number;
  status?: TaskStatus;
  title?: string;
  intent?: string;
  summary?: string;
  sources_summary?: string;
  evidence?: EvidenceSource[];
  citations?: string[];
  detail?: string;
  note_id?: string | null;
  note_path?: string | null;
  content?: string;
  backend?: string;
}
