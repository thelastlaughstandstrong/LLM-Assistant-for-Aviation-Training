// What a conversation is, and how it becomes text for storage and export.
// No React and no storage access here; conversationStore.ts does the saving.

import type {
  AskRequest, AskResponse, ChatResponse, InferenceInfo, ModelId, ObservationView, SourceView,
} from "./types.ts";

/** Who answers: the base model without context, or AeroTutor with one of its models. */
export type Answerer =
  | { kind: "vanilla" }
  | { kind: "tutor"; model: ModelId | null; label: string | null };

/** One answer. Without a result or an error, it is still to come. */
export interface Run {
  answerer: Answerer;
  running?: boolean;
  vanilla?: ChatResponse;
  tutor?: AskResponse;
  error?: { message: string; stopped: boolean };
  temporary?: boolean; // asked for while saving was off: never stored
}

/** One question about one moment, with every answer to it. */
export interface Entry {
  id: string;
  at: number; // when it was asked, in milliseconds
  request: Omit<AskRequest, "model">;
  askedAt: string; // the moment in the replay and the scenario, as text
  runs: Run[];
  temporary?: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number; // the last question
  entries: Entry[]; // oldest first
}

export const TITLE_LENGTH = 80;
export const INTERRUPTED = "No answer was saved. The page was closed or reloaded while the model "
  + "was answering, or another window is still waiting for it. You can ask again.";

export const runKey = (answerer: Answerer) =>
  answerer.kind === "vanilla" ? "vanilla" : `tutor-${answerer.model}`;

export const answererName = (answerer: Answerer, result?: AskResponse) =>
  answerer.kind === "vanilla" ? "Vanilla Qwen, question only"
    : `AeroTutor, ${result?.model_label ?? answerer.label ?? "configured model"}`;

/** The first question, shortened at a word. */
export function titleFrom(question: string): string {
  const text = question.trim().replace(/\s+/g, " ");
  if (text.length <= 60) return text;
  return `${text.slice(0, 60).replace(/\s+\S*$/, "")}…`;
}

/** Conversations in which the title, a question or an answer contains the text. */
export function search(conversations: Conversation[], query: string): Conversation[] {
  const wanted = query.trim().toLowerCase();
  if (!wanted) return conversations;
  return conversations.filter((item) => [
    item.title,
    ...item.entries.flatMap((entry) => [entry.request.question, entry.askedAt,
      ...entry.runs.map((run) => run.tutor?.answer ?? run.vanilla?.answer ?? "")]),
  ].some((text) => text.toLowerCase().includes(wanted)));
}

/** Newest first, by calendar day in the local time zone. Empty groups are left out. */
export function groupByDay(
  conversations: Conversation[], now: number,
): { title: string; items: Conversation[] }[] {
  const midnight = (daysAgo: number) => {
    const day = new Date(now);
    return new Date(day.getFullYear(), day.getMonth(), day.getDate() - daysAgo).getTime();
  };
  const groups = [
    { title: "Today", from: midnight(0) },
    { title: "Yesterday", from: midnight(1) },
    { title: "Previous 7 days", from: midnight(7) },
    { title: "Older", from: -Infinity },
  ].map(({ title, from }) => ({ title, from, items: [] as Conversation[] }));
  for (const item of [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)) {
    groups.find((group) => item.updatedAt >= group.from)?.items.push(item);
  }
  return groups.filter((group) => group.items.length > 0)
    .map(({ title, items }) => ({ title, items }));
}

// --- Storage format ---

/** The parts that may be stored. Null if nothing is left, because all of it is temporary. */
export function storable(conversation: Conversation): Conversation | null {
  const entries = conversation.entries.filter((entry) => !entry.temporary).map((entry) => ({
    ...entry,
    runs: entry.runs.filter((run) => !run.temporary).map((run) => {
      const { running: _, ...kept } = run;
      if (!kept.tutor) return kept;
      // The table of changes and the events belong to the replay, which can show them again.
      return { ...kept, tutor: { ...kept.tutor,
        snapshot: { ...kept.tutor.snapshot, changes: [], events: [] } } };
    }),
  }));
  return entries.length > 0 ? { ...conversation, entries } : null;
}

/** As JSON. A handbook passage that several answers used is stored only once. */
export function toStored(conversation: Conversation): string | null {
  const kept = storable(conversation);
  if (!kept) return null;
  const passages: string[] = [];
  const place = (text: string) => {
    const found = passages.indexOf(text);
    return found >= 0 ? found : passages.push(text) - 1;
  };
  const entries = kept.entries.map((entry) => ({ ...entry, runs: entry.runs.map((run) =>
    run.tutor ? { ...run, tutor: { ...run.tutor, sources: run.tutor.sources.map((source) =>
      ({ ...source, text: place(source.text) })) } } : run) }));
  return JSON.stringify({ ...kept, entries, passages });
}

type Loose = Record<string, unknown>;
const isObject = (value: unknown): value is Loose => typeof value === "object" && value !== null;
const isText = (value: unknown) => typeof value === "string";
const isNumber = (value: unknown) => typeof value === "number" && Number.isFinite(value);
const has = (value: Loose, check: (field: unknown) => boolean, ...keys: string[]) =>
  keys.every((key) => check(value[key]));
const isList = <T>(value: unknown, check: (item: unknown) => item is T): value is T[] =>
  Array.isArray(value) && value.every(check);

const isInference = (value: unknown): value is InferenceInfo =>
  isObject(value) && has(value, isNumber, "prompt_tokens", "output_tokens", "total_time_s");
const isObservation = (value: unknown): value is ObservationView =>
  isObject(value) && isNumber(value.index) && (value.time_s === null || isNumber(value.time_s))
  && isObject(value.values)
  && Object.values(value.values).every((reading) => reading === null || isNumber(reading))
  && isObject(value.last_updated);
const isSource = (value: unknown): value is SourceView =>
  isObject(value) && has(value, isText, "label", "document", "chapter", "section", "pages", "text");
const isNotice = (value: unknown): value is { code: string; message: string } =>
  isObject(value) && has(value, isText, "code", "message");
const isString = (value: unknown): value is string => typeof value === "string";

const isChat = (value: unknown): value is ChatResponse =>
  isObject(value) && has(value, isText, "answer", "model", "finish_reason")
  && isInference(value.inference);
const isAsk = (value: unknown): value is AskResponse =>
  isChat(value) && isObject(value)
  && has(value, isText, "model_label", "telemetry_context") && isNumber(value.omitted_passages)
  && isList(value.sources, isSource) && isList(value.notices, isNotice)
  && isList(value.reading_notes, isString)
  && isObject(value.snapshot) && isObservation(value.snapshot.current)
  && isList(value.snapshot.history, isObservation);

const isAnswerer = (value: unknown): value is Answerer =>
  isObject(value) && (value.kind === "vanilla" || (value.kind === "tutor"
    && [null, "E3", "E8"].includes(value.model as null)
    && (value.label === null || isText(value.label))));
const isRun = (value: unknown): value is Run =>
  isObject(value) && isAnswerer(value.answerer)
  && (value.vanilla === undefined || isChat(value.vanilla))
  && (value.tutor === undefined || isAsk(value.tutor))
  && (value.error === undefined || (isObject(value.error) && isText(value.error.message)));
const isEntry = (value: unknown): value is Entry =>
  isObject(value) && isText(value.id) && isNumber(value.at) && isText(value.askedAt)
  && isObject(value.request) && has(value.request, isText, "scenario_id", "question")
  && isNumber(value.request.position) && isList(value.runs, isRun);
const isConversation = (value: unknown): value is Conversation =>
  isObject(value) && has(value, isText, "id", "title")
  && has(value, isNumber, "createdAt", "updatedAt") && isList(value.entries, isEntry);

/** Null if the text is damaged. An answer that never arrived becomes an error, so that it
    can be asked for again instead of waiting for ever. */
export function fromStored(text: string): Conversation | null {
  try {
    const { passages, ...saved } = JSON.parse(text);
    for (const entry of saved.entries) {
      for (const run of entry.runs) {
        for (const source of run.tutor?.sources ?? []) source.text = passages[source.text];
        if (!run.vanilla && !run.tutor && !run.error) {
          run.error = { message: INTERRUPTED, stopped: false };
        }
      }
    }
    return isConversation(saved) ? saved : null;
  } catch {
    return null;
  }
}

// --- Export ---

export function cautionsOf(result: AskResponse): string[] {
  return [
    ...result.reading_notes,
    ...result.notices.map((notice) => notice.message),
    ...(result.omitted_passages > 0
      ? [`${result.omitted_passages} handbook passage(s) did not fit and were not used.`] : []),
  ];
}

const DISCLAIMER = "For education with simulated and recorded data only. Not for real flight. "
  + "Answers can be wrong. Each question was answered on its own, without the earlier ones.";
const date = (time: number) => new Date(time).toLocaleString();

function runToMarkdown(run: Run): string[] {
  const { tutor, vanilla, error, answerer } = run;
  const result = tutor ?? vanilla;
  const lines = [`### ${answererName(answerer, tutor)}`, ""];
  if (!result) return [...lines, `*${error?.message ?? "Not answered yet."}*`, ""];
  lines.push(result.answer, "");
  if (result.finish_reason === "length") lines.push("*The answer was cut off at the length limit.*", "");
  if (tutor) {
    const cautions = cautionsOf(tutor);
    if (cautions.length > 0) lines.push("**Take care:**", "", ...cautions.map((text) => `- ${text}`), "");
    if (tutor.sources.length > 0) {
      lines.push("**Sources:**", "", ...tutor.sources.map((source) => `- [${source.label}] `
        + `${source.document}, ${source.chapter}, ${source.section}, ${source.pages}`
        + (source.cited ? " (cited)" : " (not cited)")), "");
    }
  }
  return [...lines, `*Model: ${result.model}*`, ""];
}

export function toMarkdown(conversation: Conversation): string {
  return [
    `# ${conversation.title}`, "",
    `AeroTutor conversation, started ${date(conversation.createdAt)}.`, "",
    `> ${DISCLAIMER}`, "",
    ...conversation.entries.flatMap((entry) => [
      `## ${entry.request.question.replace(/\s*\n\s*/g, " ")}`, "",
      `*About ${entry.askedAt}. Asked ${date(entry.at)}.*`, "",
      ...entry.runs.flatMap(runToMarkdown),
    ]),
  ].join("\n");
}

export const toJson = (conversations: Conversation[], now: number) => JSON.stringify({
  application: "AeroTutor", format: 1, exported_at: new Date(now).toISOString(),
  note: DISCLAIMER, conversations,
}, null, 2);

/** A title as a safe file name. */
export const fileName = (title: string) =>
  title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 50)
  || "conversation";
