import type { AskRequest, AskResponse, ModelOption, SourceView } from "../types.ts";

/** One question. Without a result or an error, the model is still answering. */
export interface Entry {
  id: number;
  request: AskRequest;
  askedAt: string;
  modelLabel: string | null; // the chosen model; the result says which one really answered
  result?: AskResponse;
  error?: string;
}

interface Props {
  entry: Entry;
  others: ModelOption[]; // models that have not been asked this question
  waiting: boolean;
  onRepeat: (entry: Entry, model: ModelOption) => void;
}

export function AnswerCard({ entry, others, waiting, onRepeat }: Props) {
  const { result, error } = entry;
  const label = result?.model_label ?? entry.modelLabel;
  return (
    <article className="answer">
      <p className="asked">{entry.request.question}</p>
      <p className="muted">Asked at: {entry.askedAt}</p>
      {label && <p className="model">{label}</p>}
      {!result && !error && <p className="muted">The model is answering…</p>}
      {error && <p className="error">{error}</p>}
      {result && <Result result={result} />}
      {(result || error) && others.map((model) => (
        <button key={model.id} type="button" className="repeat" disabled={waiting}
          onClick={() => onRepeat(entry, model)}>
          Same question and moment with {model.label}
        </button>
      ))}
    </article>
  );
}

function Result({ result }: { result: AskResponse }) {
  const { inference, sources } = result;
  return (
    <>
      <p className="text">{result.answer}</p>
      {result.reading_notes.length > 0 && (
        <p className="notice">
          About the readings (checked by code, not by the model): {result.reading_notes.join(" ")}
        </p>
      )}
      {result.notices.map((notice) => (
        <p key={notice.code + notice.message} className="notice">{notice.message}</p>
      ))}
      {result.omitted_passages > 0 && (
        <p className="notice">
          {result.omitted_passages} handbook passage(s) did not fit and were not used.
        </p>
      )}
      <p className="muted">
        {sources.length > 0 ? "Handbook passages given to the model:"
          : result.retrieval_enabled
            ? "No matching handbook passage was found, so this answer has no source."
            : "Handbook search is off, so this answer has no source."}
      </p>
      {sources.map((source) => <Source key={source.label} source={source} />)}
      <p className="muted">
        {result.model}, {inference.total_time_s.toFixed(1)} s, {inference.prompt_tokens} tokens
        read, {inference.output_tokens} written
      </p>
    </>
  );
}

function Source({ source }: { source: SourceView }) {
  return (
    <details>
      <summary>
        <span className="tag">[{source.label}]</span> {source.section}, {source.pages}
        {source.cited && " (cited)"}
      </summary>
      <p>{source.text}</p>
      <p className="muted">{source.document}, {source.chapter}, {source.pages}</p>
    </details>
  );
}
