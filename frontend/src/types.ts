// The parts of the API that the page uses. Names and fields match
// backend/app/schemas/; tests/test_frontend_types.py checks this.

export type Origin =
  | "recorded_flight"
  | "recorded_simulator"
  | "synthetic"
  | "modified_recording";

export interface VariableInfo {
  key: string;
  label: string;
  unit: string;
  decimals: number;
}

export interface ScenarioInfo {
  id: string;
  title: string;
  origin: Origin;
  aircraft_type: string;
  timed: boolean;
  observations: number;
  attribution: string;
}

export interface ScenarioList {
  variables: VariableInfo[];
  scenarios: ScenarioInfo[];
}

export interface ObservationView {
  index: number;
  time_s: number | null;
  values: Record<string, number | null>;
  last_updated: Record<string, number>;
}

export interface ChangeView {
  variable: string;
  difference: number | null;
  direction: string | null;
  reason: string | null;
}

export interface SpanView {
  start_index: number;
  end_index: number;
  elapsed_s: number | null;
  average_altitude_rate_fpm: number | null;
  changes: ChangeView[];
}

export interface EventView {
  title: string;
  description: string;
  index: number;
}

export interface StateView {
  scenario_id: string;
  position: number;
  last_position: number;
  timed: boolean;
  seconds_to_next: number | null;
  current: ObservationView;
  history: ObservationView[];
  changes: SpanView[];
  events: EventView[];
}

export type ModelId = "E3" | "E8";

export interface AskRequest {
  scenario_id: string;
  position: number;
  question: string;
  model: ModelId | null;
}

export interface SourceView {
  label: string;
  cited: boolean;
  document: string;
  chapter: string;
  section: string;
  pages: string;
  text: string;
  score: number;
}

export interface NoticeView {
  code: string;
  message: string;
}

export interface InferenceInfo {
  prompt_tokens: number;
  output_tokens: number;
  time_to_first_token_s: number | null;
  total_time_s: number;
}

export interface DiagnosticsView {
  route: "telemetry" | "handbook" | "combined" | "outside" | null;
  search_method: "hybrid" | "bm25" | "none";
  search_problem: string | null;
  evidence: "supported" | "partial" | "conflicting" | "related_only" | "missing" | null;
  evidence_method: "search" | "rules" | "model" | null;
  evidence_problem: string | null;
  evidence_time_s: number;
}

// Answers that an earlier version saved have no diagnostics.
export interface AskResponse {
  answer: string;
  model: string;
  model_label: string;
  finish_reason: string;
  snapshot: StateView;
  retrieval_enabled: boolean;
  telemetry_context: "none" | "current" | "history";
  sources: SourceView[];
  omitted_passages: number;
  notices: NoticeView[];
  reading_notes: string[];
  retrieval_time_s: number;
  diagnostics: DiagnosticsView;
  inference: InferenceInfo;
}

export interface ChatContext {
  observations: string | null;
  passages: string[];
}

export interface ChatRequest {
  question: string;
  context: ChatContext | null;
}

export interface ChatResponse {
  answer: string;
  model: string;
  finish_reason: string;
  inference: InferenceInfo;
}

export interface ModelOption {
  id: ModelId;
  label: string;
  available: boolean;
}

export interface HealthResponse {
  status: "ok" | "unavailable";
  model: string;
  context_size: number | null;
  problem: string | null;
  message: string | null;
  installation: string;
  models: ModelOption[];
}
