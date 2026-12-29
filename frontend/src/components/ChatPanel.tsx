import { useState, type FormEvent } from "react";

import { askQuestion, messageOf } from "../api.ts";
import { moment } from "../format.ts";
import type { AskRequest, ModelId, ModelOption, StateView } from "../types.ts";
import { AnswerCard, type Entry } from "./AnswerCard.tsx";

interface Props {
  view: StateView | null;
  scenarioTitle: string;
  models: ModelOption[]; // empty if the backend runs one fixed model
}

export function ChatPanel({ view, scenarioTitle, models }: Props) {
  const [question, setQuestion] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]); // newest first, gone after a reload
  const [waiting, setWaiting] = useState(false);
  const [chosen, setChosen] = useState<ModelId | null>(null); // null: the default, listed first
  const model = models.find((item) => item.id === chosen) ?? models[0];

  function submit(event: FormEvent) {
    event.preventDefault();
    const asked = question.trim();
    if (!asked || !view || waiting) return;
    // `view` is the state at this moment. The replay may move on while the model answers.
    void send({ scenario_id: view.scenario_id, position: view.position, question: asked,
      model: model?.id ?? null }, `${moment(view)}, ${scenarioTitle}`, model?.label ?? null);
  }

  async function send(request: AskRequest, askedAt: string, modelLabel: string | null) {
    const id = entries.length;
    const entry: Entry = { id, request, askedAt, modelLabel };
    const update = (change: Partial<Entry>) =>
      setEntries((old) => old.map((item) => (item.id === id ? { ...item, ...change } : item)));
    setEntries((old) => [entry, ...old]);
    setWaiting(true);
    try {
      update({ result: await askQuestion(request) });
      // Keep the text if the trainee has already started another question.
      setQuestion((text) => (text.trim() === request.question ? "" : text));
    } catch (problem) {
      update({ error: messageOf(problem) });
    } finally {
      setWaiting(false);
    }
  }

  // A model counts as asked about a moment once it has answered, so an error can be repeated.
  const answered = (entry: Entry, id: ModelId) => entries.some((other) => other.result
    && other.request.model === id && other.request.question === entry.request.question
    && other.request.scenario_id === entry.request.scenario_id
    && other.request.position === entry.request.position);

  return (
    <section className="panel" aria-labelledby="chat-title">
      <h2 id="chat-title">Ask about this moment</h2>
      <p className="muted">
        Each question uses the readings at the moment you ask. Earlier questions are not
        remembered.
      </p>
      <form id="ask" onSubmit={submit}>
        {model && (
          <>
            <label htmlFor="model">Model</label>
            <select id="model" value={model.id}
              onChange={(event) => setChosen(event.target.value as ModelId)}>
              {models.map((item) => (
                <option key={item.id} value={item.id} disabled={!item.available}>
                  {item.label}{!item.available && " (not available)"}
                </option>
              ))}
            </select>
          </>
        )}
        <label htmlFor="question">Question</label>
        <textarea id="question" rows={3} maxLength={4000} required value={question}
          placeholder="How has my altitude changed?"
          onChange={(event) => setQuestion(event.target.value)} />
        <button id="send" type="submit" className="primary" disabled={waiting || !view}>Ask</button>
      </form>
      <div aria-live="polite">
        {entries.map((entry) => (
          <AnswerCard key={entry.id} entry={entry} waiting={waiting}
            others={models.filter((item) => item.available && item.id !== entry.request.model
              && !answered(entry, item.id))}
            onRepeat={(old, other) => void send(
              { ...old.request, model: other.id }, old.askedAt, other.label)} />
        ))}
      </div>
    </section>
  );
}
