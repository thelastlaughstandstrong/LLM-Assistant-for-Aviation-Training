import type {
  AskRequest, AskResponse, ChatRequest, ChatResponse, HealthResponse, ScenarioList, StateView,
} from "./types.ts";

const UNREACHABLE = "The AeroTutor backend cannot be reached.";

/** The code tells a question that was stopped on purpose from a fault. */
export class ApiError extends Error {
  readonly code: string | null;
  constructor(message: string, code: string | null) {
    super(message);
    this.code = code;
  }
}

/** Send a request. Every failure becomes an Error with a message that can be shown. */
async function request<T>(url: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (options?.signal?.aborted) throw error;
    throw new Error(UNREACHABLE);
  }
  const body = await response.json().catch(() => null);
  options?.signal?.throwIfAborted();
  if (!response.ok || body === null) {
    throw new ApiError(
      body?.error?.message ?? `The server returned an error (${response.status}).`,
      body?.error?.code ?? null);
  }
  return body as T;
}

export const getScenarios = (signal: AbortSignal) =>
  request<ScenarioList>("/scenarios", { signal });

export const getState = (scenarioId: string, position: number, signal: AbortSignal) =>
  request<StateView>(`/scenarios/${scenarioId}/state?position=${position}`, { signal });

const post = <T>(url: string, body: unknown) =>
  request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const askQuestion = (body: AskRequest) => post<AskResponse>("/ask", body);

/** The same base model with the question only: no readings, changes or handbook passages. */
export const askVanilla = (question: string) =>
  post<ChatResponse>("/chat", { question, context: null } satisfies ChatRequest);

/** /health also returns a body when the model is not ready. Null: no backend. */
export async function getHealth(): Promise<HealthResponse | null> {
  try {
    return (await (await fetch("/health")).json()) as HealthResponse;
  } catch {
    return null;
  }
}

export function healthText(health: HealthResponse | null): string {
  if (!health) return UNREACHABLE;
  return health.status === "ok"
    ? `Model ready: ${health.model}`
    : `Model not ready. ${health.message ?? ""}`;
}

export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : String(error);
