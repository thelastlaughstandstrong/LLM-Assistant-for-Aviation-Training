import { useCallback, useEffect, useState } from "react";

import { getHealth, getScenarios, healthText, messageOf } from "./api.ts";
import { AeroTutorLogo } from "./components/Aircraft.tsx";
import { Backdrop } from "./components/Backdrop.tsx";
import { Settings } from "./components/Settings.tsx";
import { Workspace } from "./components/Workspace.tsx";
import type { ModelOption, ScenarioList } from "./types.ts";
import { useConversations } from "./useConversations.ts";

type Status = "checking" | "ready" | "unavailable";

/** The state of the model, and the models that can be chosen. */
function useHealth() {
  const [text, setText] = useState("Checking the model…");
  const [status, setStatus] = useState<Status>("checking");
  const [models, setModels] = useState<ModelOption[]>([]);
  useEffect(() => {
    let active = true;
    const check = async () => {
      const health = await getHealth();
      if (!active) return;
      setText(healthText(health));
      setStatus(health?.status === "ok" ? "ready" : "unavailable");
      if (health) setModels(health.models); // without a backend, keep the last known list
    };
    void check();
    const timer = setInterval(check, 15_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  return { text, status, models };
}

/** A different shape for each state, so that it does not depend on the colour. */
function StatusLight({ status }: { status: Status }) {
  return (
    <svg className="light" viewBox="0 0 16 16" aria-hidden="true">
      {status === "ready" && <><circle className="halo" cx="8" cy="8" r="5" /><circle cx="8" cy="8" r="5" /></>}
      {status === "checking" && <circle className="ring" cx="8" cy="8" r="5" />}
      {status === "unavailable" && <path d="M8 1.5L15 14H1zM8 6v3.5M8 11.7v.1" />}
    </svg>
  );
}

export function App() {
  const health = useHealth();
  const chats = useConversations();
  const [list, setList] = useState<ScenarioList | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const controller = new AbortController();
    setError(null);
    getScenarios(controller.signal).then(setList, (problem) => {
      if (!controller.signal.aborted) setError(messageOf(problem));
    });
    return () => controller.abort();
  }, []);
  useEffect(load, [load]);

  return (
    <>
      <Backdrop />
      <a className="skip" href="#question">Skip to the question</a>
      <header>
        <h1><AeroTutorLogo />AeroTutor</h1>
        <p className="disclaimer">
          For education with simulated and recorded data only. Not for real flight. Answers can
          be wrong.
        </p>
        <p id="health" className={`health ${health.status}`} role="status">
          <StatusLight status={health.status} />
          <span>{health.text}</span>
        </p>
        <Settings chats={chats} />
      </header>
      <main>
        {list && (
          <Workspace list={list} models={health.models} chats={chats}
            offline={health.status === "unavailable"} />
        )}
        {!list && !error && <p className="muted">Loading the scenarios…</p>}
        {error && (
          <div className="error" role="alert">
            <p>{error}</p>
            <button type="button" onClick={load}>Try again</button>
          </div>
        )}
      </main>
    </>
  );
}
