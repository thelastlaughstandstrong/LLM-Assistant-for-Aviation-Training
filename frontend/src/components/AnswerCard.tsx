import { useRef, type ReactNode } from "react";

import { cautionsOf, runKey, type Run } from "../conversations.ts";
import { splitCitations } from "../format.ts";
import type { AskResponse, ChatResponse, DiagnosticsView, VariableInfo } from "../types.ts";
import { AircraftIcon } from "./Aircraft.tsx";
import { Icon } from "./Icons.tsx";
import { RadarIndicator } from "./RadarIndicator.tsx";
import { ReadingsTable } from "./StateDetails.tsx";

interface Props {
  question: string;
  askedAt: string;
  runs: Run[]; // side by side
  variables: VariableInfo[];
  origin: string; // live or recorded
  onShow: () => void;
  children?: ReactNode; // more actions
}

export function AnswerCard({
  question, askedAt, runs, variables, origin, onShow, children,
}: Props) {
  return (
    <article className="exchange">
      <div className="asked">
        <h3><Icon name="user" />{question}</h3>
        <p className="small">{askedAt}</p>
      </div>
      <div className="runs">
        {runs.map((run) => (
          <RunView key={runKey(run.answerer)} run={run} variables={variables} />
        ))}
      </div>
      <div className="more">
        <span className="small origin">{origin}</span>
        <button type="button" className="link" onClick={onShow}>Show in replay</button>
        {children}
      </div>
    </article>
  );
}

function RunView({ run, variables }: { run: Run; variables: VariableInfo[] }) {
  const { answerer, vanilla, tutor, error } = run;
  const isVanilla = answerer.kind === "vanilla";
  const name = isVanilla ? "Vanilla Qwen" : "AeroTutor";
  const detail = isVanilla ? "Question only, cannot see the flight"
    : tutor?.model_label ?? answerer.label;
  return (
    <div className={isVanilla ? "run vanilla" : "run tutor"} role="group"
      aria-label={isVanilla ? name : `${name} ${detail ?? ""}`.trim()}>
      <h4>
        {isVanilla ? <Icon name="model" /> : <AircraftIcon />}{name}{" "}
        <span className="small model">{detail}</span>
      </h4>
      {!vanilla && !tutor && !error && (
        <p className={run.running ? "small pending running" : "small pending"}>
          {run.running && <RadarIndicator />}
          {run.running ? "The model is answering…" : "Waiting…"}
        </p>
      )}
      {error && (
        <p className={error.stopped ? "caution" : "error"}>
          {error.stopped && <strong>Stopped before any model was asked. </strong>}
          {error.message}
        </p>
      )}
      {vanilla && <VanillaResult result={vanilla} />}
      {tutor && <TutorResult result={tutor} variables={variables} />}
    </div>
  );
}

function VanillaResult({ result }: { result: ChatResponse }) {
  return (
    <>
      <p className="text">{result.answer}</p>
      {result.finish_reason === "length" && (
        <p className="caution">The answer reached the length limit and is cut off.</p>
      )}
      <p className="small">No sources, not checked. A flight reading that is not in the question is a guess.</p>
      <details>
        <summary>Details</summary>
        <Technical model={result.model} inference={result.inference} />
      </details>
    </>
  );
}

function TutorResult({ result, variables }: { result: AskResponse; variables: VariableInfo[] }) {
  const { sources } = result;
  const evidence = useRef<HTMLDetailsElement>(null);
  const cautions = cautionsOf(result);

  function open(label: string) {
    const source = evidence.current?.querySelector<HTMLDetailsElement>(`[data-label="${label}"]`);
    if (!evidence.current || !source) return;
    evidence.current.open = true;
    source.open = true;
    source.querySelector("summary")?.focus();
  }

  return (
    <>
      <p className="text">
        {splitCitations(result.answer).map((part, place) => {
          if (part.text !== undefined) return part.text;
          const source = sources.find((item) => item.label === part.label);
          return source ? (
            <button key={place} type="button" className="cite" title={source.section}
              aria-label={`Open source ${part.label}`} onClick={() => open(source.label)}>
              {part.label}
            </button>
          ) : `[${part.label}]`;
        })}
      </p>
      {cautions.length > 0 ? (
        <div className="caution">
          <strong>Take care</strong> (found by code, not by the model)
          <ul>{cautions.map((text) => <li key={text}>{text}</li>)}</ul>
        </div>
      ) : (
        <p className="small">
          Automatic checks found nothing to point out. The answer can still be wrong.
        </p>
      )}
      {sources.length === 0 && (
        <p className="small">
          {result.finish_reason === "abstained" ? "This reply has no source."
            : result.diagnostics?.route === "telemetry"
            ? "This question is about the readings, so the handbook was not searched."
            : result.retrieval_enabled
            ? "No matching handbook passage was found, so this answer has no source."
            : "Handbook search is off, so this answer has no source."}
        </p>
      )}
      <details ref={evidence}>
        <summary><Icon name="evidence" />Sources and evidence</summary>
        {sources.map((source) => (
          <details key={source.label} data-label={source.label}>
            <summary>
              <span className="tag">{source.label}</span> {source.section}, {source.pages}
              {source.cited ? ", cited" : ", not cited"}
            </summary>
            <p>{source.text}</p>
            <p className="small">{source.document}, {source.chapter}, {source.pages}</p>
          </details>
        ))}
        {result.telemetry_context !== "none" && result.finish_reason !== "abstained" && (
          <details>
            <summary>Flight readings given to the model</summary>
            <ReadingsTable variables={variables} view={result.telemetry_context === "history"
              ? result.snapshot : { ...result.snapshot, history: [] }} />
          </details>
        )}
        {result.diagnostics && <Search diagnostics={result.diagnostics} />}
        {result.finish_reason !== "abstained"
          && <Technical model={result.model} inference={result.inference} />}
      </details>
    </>
  );
}

const METHODS = { hybrid: "words and meaning", bm25: "words only", none: "not searched" };

function Search({ diagnostics: d }: { diagnostics: DiagnosticsView }) {
  return (
    <p className="small technical">
      Handbook search (Chapter 8 only): {METHODS[d.search_method]}
      {d.search_problem && ` because ${d.search_problem}`}
      {d.evidence && `. Evidence: ${d.evidence.replace("_", " ")}, checked by ${d.evidence_method}`}
      {d.evidence_problem && ` because ${d.evidence_problem}`}
    </p>
  );
}

function Technical({ model, inference }: Pick<ChatResponse, "model" | "inference">) {
  return (
    <p className="small technical">
      {model}, {inference.total_time_s.toFixed(1)} s, {inference.prompt_tokens} tokens
      read, {inference.output_tokens} written
    </p>
  );
}
