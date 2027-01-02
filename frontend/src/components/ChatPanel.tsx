import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { runKey, type Answerer, type Entry } from "../conversations.ts";
import { moment } from "../format.ts";
import type { ModelId, ModelOption, StateView, VariableInfo } from "../types.ts";
import type { Chats } from "../useConversations.ts";
import { AnswerCard } from "./AnswerCard.tsx";
import { Examples } from "./Examples.tsx";
import { FlightPath } from "./FlightPath.tsx";
import { HistoryPanel, newChat } from "./HistoryPanel.tsx";
import { SavingProblem } from "./HistorySettings.tsx";
import { Icon } from "./Icons.tsx";

interface Props {
  view: StateView | null;
  scenarioTitle: string;
  models: ModelOption[]; // empty if the backend runs one fixed model
  offline: boolean;
  variables: VariableInfo[];
  onShow: (scenarioId: string, position: number) => void;
  chats: Chats;
}

const VANILLA: Answerer = { kind: "vanilla" };
const STARTERS = [
  "What do the altitude and vertical speed tell me together?",
  "Which readings should I treat with care, and why?",
  "What has changed recently, and what does it mean?",
];
const tutor = (model?: ModelOption): Answerer =>
  ({ kind: "tutor", model: model?.id ?? null, label: model?.label ?? null });
const clock = (at: number) => new Date(at).toLocaleString(undefined,
  { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function ChatPanel({
  view, scenarioTitle, models, offline, variables, onShow, chats,
}: Props) {
  const { state, store } = chats;
  const conversation = state.conversations.find((item) => item.id === state.activeId);
  const entries = conversation?.entries ?? [];
  const waiting = state.waiting !== null;
  const [question, setQuestion] = useState("");
  const [comparing, setComparing] = useState(false);
  const [chosen, setChosen] = useState<ModelId | null>(null); // null: the default, listed first
  const model = models.find((item) => item.id === chosen) ?? models[0];
  // /chat always uses the base model, so a fair comparison needs the same one: E3.
  const base = models.find((item) => item.id === "E3");
  const newest = useRef<HTMLDivElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const started = useRef(false);

  // Bring the newest question into view: after asking, and after opening a conversation.
  useEffect(() => {
    const element = newest.current;
    if (entries.length === 0 || !element) return;
    if (started.current) element.scrollIntoView({ block: "start" });
    // When the page opens, only the conversation scrolls, so that a phone still shows the top.
    else thread.current?.scrollTo(0, element.offsetTop - thread.current.offsetTop);
  }, [state.activeId, entries.length]);
  useEffect(() => {
    started.current = true;
  }, []);

  async function start(answerers: Answerer[]) {
    const asked = question.trim();
    if (!asked || !view || waiting) return;
    // `view` is the state at this moment. The replay may move on while the model answers.
    const answered = await store.ask(
      { scenario_id: view.scenario_id, position: view.position, question: asked },
      `${moment(view)}, ${scenarioTitle}`, answerers);
    // Keep the text if the trainee has already started another question.
    if (answered) setQuestion((text) => (text.trim() === asked ? "" : text));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void start(comparing && base ? [VANILLA, tutor(base)] : [tutor(model)]);
  }

  /** Enter sends, as in other chats. Shift and Enter starts a new line. */
  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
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
      <div className="chat-bar">
        <p className="title">{conversation?.title ?? "New chat"}</p>
        <button type="button" className="with-icon" aria-label="New chat"
          onClick={() => newChat(chats)}>
          <Icon name="add" /> <span>New chat</span>
        </button>
        <button type="button" className="with-icon" aria-label="History" aria-haspopup="dialog"
          popoverTarget="history">
          <Icon name="history" /> <span>History</span>
        </button>
        <HistoryPanel chats={chats} />
      </div>
      <div ref={thread} className="thread" tabIndex={0} role="group" aria-label="Conversation">
        {entries.length === 0 && (
          <div className="welcome">
            <FlightPath />
            <h2 id="chat-title">
              {comparing ? "What does context change?" : "Ask about this moment"}
            </h2>
            <p>
              {comparing
                ? "The same base model answers twice: from the question alone, and as AeroTutor "
                  + "with flight readings and handbook passages."
                : "AeroTutor explains the readings on the screen and shows its sources. Its theory "
                  + "comes from one FAA handbook chapter, Flight Instruments. Chats are "
                  + (state.saving ? "saved in this browser" : "not saved at the moment")
                  + ", and the model does not see earlier questions."}
            </p>
            {!comparing && (
              <ul aria-label="Example questions">
                {STARTERS.map((text) => (
                  <li key={text}>
                    <button type="button" className="link" onClick={() => setQuestion(text)}>
                      <Icon name="waypoint" />{text}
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
              runs={entry.runs} variables={variables}
              origin={`Live, ${clock(entry.at)}${entry.temporary ? ", not saved" : ""}`}
              onShow={() => onShow(entry.request.scenario_id, entry.request.position)}>
              {entry.runs.some((run) => run.vanilla || run.tutor || run.error)
                && missing(entry).map(([label, answerer]) => (
                  <button key={runKey(answerer)} type="button" className="link repeat"
                    disabled={waiting}
                    onClick={() => void store.askAgain(state.activeId!, entry.id, [answerer])}>
                    {label}
                  </button>
                ))}
            </AnswerCard>
          </div>
        ))}
      </div>
      <p className="sr-only" role="status">{state.progress}</p>
      <form id="ask" onSubmit={submit}>
        {offline && (
          <p className="caution">
            The model cannot be reached, so there are no live answers. The replay and the
            recorded comparisons still work.
          </p>
        )}
        <SavingProblem problem={state.problem} />
        {state.waiting && state.waiting.conversationId !== state.activeId && (
          <p className="small">
            The model is still busy with a question from another conversation. You can ask the
            next one when it has finished.
          </p>
        )}
        <label htmlFor="question" className="small">
          {view ? `About ${moment(view)}, ${scenarioTitle}` : "Question"}
          {entries.length > 0 && ". Answered on its own, without the questions above."}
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
