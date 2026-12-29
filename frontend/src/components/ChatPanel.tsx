import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError, askQuestion, askVanilla, messageOf } from "../api.ts";
import { moment } from "../format.ts";
import type { AskRequest, ModelId, ModelOption, StateView, VariableInfo } from "../types.ts";
import { AnswerCard, runKey, type Answerer, type Run } from "./AnswerCard.tsx";
import { Examples } from "./Examples.tsx";

/** One question about one moment, with every answer to it. */
interface Entry {
  id: number;
  request: Omit<AskRequest, "model">;
  askedAt: string;
  runs: Run[];
}

interface Props {
  view: StateView | null;
  scenarioTitle: string;
  models: ModelOption[]; // empty if the backend runs one fixed model
  offline: boolean;
  variables: VariableInfo[];
  onShow: (scenarioId: string, position: number) => void;
}

const VANILLA: Answerer = { kind: "vanilla" };
const STARTERS = [
  "What do the altitude and vertical speed tell me together?",
  "Which readings should I treat with care, and why?",
  "What has changed recently, and what does it mean?",
];
const tutor = (model?: ModelOption): Answerer =>
  ({ kind: "tutor", model: model?.id ?? null, label: model?.label ?? null });

export function ChatPanel({ view, scenarioTitle, models, offline, variables, onShow }: Props) {
  const [question, setQuestion] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]); // oldest first, gone after a reload
  const [comparing, setComparing] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [progress, setProgress] = useState(""); // for screen readers
  const [chosen, setChosen] = useState<ModelId | null>(null); // null: the default, listed first
  const model = models.find((item) => item.id === chosen) ?? models[0];
  // /chat always uses the base model, so a fair comparison needs the same one: E3.
  const base = models.find((item) => item.id === "E3");
  const newest = useRef<HTMLDivElement>(null);

  // Bring a new question into view. Its answer then appears below it.
  useEffect(() => {
    if (entries.length > 0) newest.current?.scrollIntoView({ block: "start" });
  }, [entries.length]);

  function start(answerers: Answerer[]) {
    const asked = question.trim();
    if (!asked || !view || waiting) return;
    // `view` is the state at this moment. The replay may move on while the model answers.
    const entry: Entry = {
      id: entries.length,
      request: { scenario_id: view.scenario_id, position: view.position, question: asked },
      askedAt: `${moment(view)}, ${scenarioTitle}`,
      runs: [],
    };
    setEntries((old) => [...old, entry]);
    void send(entry, answerers);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    start(comparing && base ? [VANILLA, tutor(base)] : [tutor(model)]);
  }

  /** Enter sends, as in other chats. Shift and Enter starts a new line. */
  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  /** The local model answers one question at a time, so the answers are asked for in turn. */
  async function send({ id, request }: Entry, answerers: Answerer[]) {
    const keys = answerers.map(runKey);
    const change = (update: (runs: Run[]) => Run[]) => setEntries((old) => old.map((item) =>
      item.id === id ? { ...item, runs: update(item.runs) } : item));
    // A repeated answer replaces the failed one.
    change((runs) => [...runs.filter((run) => !keys.includes(runKey(run.answerer))),
      ...answerers.map((answerer) => ({ answerer }))]);
    setWaiting(true);
    setProgress("The model is answering.");
    let answered = 0;
    for (const answerer of answerers) {
      const set = (run: Partial<Run>) => change((runs) => runs.map((old) =>
        runKey(old.answerer) === runKey(answerer) ? { answerer, ...run } : old));
      set({ running: true });
      try {
        set(answerer.kind === "vanilla"
          ? { vanilla: await askVanilla(request.question) }
          : { tutor: await askQuestion({ ...request, model: answerer.model }) });
        answered += 1;
      } catch (problem) {
        set({ error: { message: messageOf(problem),
          stopped: problem instanceof ApiError && problem.code === "out_of_scope" } });
      }
    }
    // Keep the text if the trainee has already started another question.
    if (answered > 0) setQuestion((text) => (text.trim() === request.question ? "" : text));
    setWaiting(false);
    setProgress(answered === answerers.length ? "The answer is ready."
      : "The question was not fully answered. See the message below it.");
  }

  /** Answers that this question does not have yet. A failed one can be repeated. */
  function missing(entry: Entry): [string, Answerer][] {
    const lacks = (answerer: Answerer) => {
      const run = entry.runs.find((item) => runKey(item.answerer) === runKey(answerer));
      return !run || run.error !== undefined;
    };
    const options: [string, Answerer][] = models.filter((item) => item.available)
      .map((item) => [`Ask ${item.label}`, tutor(item)]);
    if (base) options.push(["Ask vanilla Qwen", VANILLA]);
    if (models.length === 0) options.push(["Ask again", tutor()]);
    return options.filter(([, answerer]) => lacks(answerer));
  }

  return (
    <section className="chat" aria-labelledby="chat-title">
      <div className="thread" tabIndex={0} role="group" aria-label="Conversation">
        {entries.length === 0 && (
          <div className="welcome">
            <h2 id="chat-title">
              {comparing ? "What does context change?" : "Ask about this moment"}
            </h2>
            <p>
              {comparing
                ? "The same base model answers twice: from the question alone, and as AeroTutor "
                  + "with flight readings and handbook passages."
                : "AeroTutor explains the readings on the screen and shows its sources. Earlier "
                  + "questions are not remembered."}
            </p>
            {!comparing && (
              <ul aria-label="Example questions">
                {STARTERS.map((text) => (
                  <li key={text}>
                    <button type="button" className="link" onClick={() => setQuestion(text)}>
                      {text}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {entries.length > 0 && <h2 id="chat-title" className="sr-only">Conversation</h2>}
        {comparing && (
          <details className="recorded" open={entries.length === 0}>
            <summary>Recorded comparisons</summary>
            <Examples variables={variables} onShow={onShow} />
          </details>
        )}
        {entries.map((entry, place) => (
          <div key={entry.id} {...(place === entries.length - 1
            && { ref: newest, className: "newest" })}>
            <AnswerCard question={entry.request.question} askedAt={entry.askedAt}
              runs={entry.runs} variables={variables} origin="Live"
              onShow={() => onShow(entry.request.scenario_id, entry.request.position)}>
              {entry.runs.some((run) => run.vanilla || run.tutor || run.error)
                && missing(entry).map(([label, answerer]) => (
                  <button key={runKey(answerer)} type="button" className="link repeat"
                    disabled={waiting} onClick={() => void send(entry, [answerer])}>
                    {label}
                  </button>
                ))}
            </AnswerCard>
          </div>
        ))}
      </div>
      <p className="sr-only" role="status">{progress}</p>
      <form id="ask" onSubmit={submit}>
        {offline && (
          <p className="caution">
            The model cannot be reached, so there are no live answers. The replay and the
            recorded comparisons still work.
          </p>
        )}
        <label htmlFor="question" className="small">
          {view ? `About ${moment(view)}, ${scenarioTitle}` : "Question"}
        </label>
        <div className="composer">
          <textarea id="question" rows={2} maxLength={4000} required value={question}
            placeholder="Ask a question" onKeyDown={keyDown}
            onChange={(event) => setQuestion(event.target.value)} />
          <button id="send" type="submit" className="primary" disabled={waiting || !view}>
            Ask
          </button>
        </div>
        <div className="options">
          {(base || offline) && (
            <label>
              <input id="compare" type="checkbox" checked={comparing}
                onChange={(event) => setComparing(event.target.checked)} />
              Compare with vanilla Qwen
            </label>
          )}
          {comparing ? <span className="small">Same base model</span> : model && (
            <select id="model" aria-label="Model" value={model.id}
              onChange={(event) => setChosen(event.target.value as ModelId)}>
              {models.map((item) => (
                <option key={item.id} value={item.id} disabled={!item.available}>
                  {item.label}{!item.available && " (not available)"}
                </option>
              ))}
            </select>
          )}
        </div>
      </form>
    </section>
  );
}
