import { useCallback, useEffect, useState } from "react";

import { getHealth, getScenarios, healthText, messageOf } from "./api.ts";
import { AppearanceSettings } from "./components/AppearanceSettings.tsx";
import { Workspace } from "./components/Workspace.tsx";
import type { ModelOption, ScenarioList } from "./types.ts";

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

export function App() {
  const health = useHealth();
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
      <a className="skip" href="#question">Skip to the question</a>
      <header>
        <h1>AeroTutor</h1>
        <p className="disclaimer">
          For education with simulated and recorded data only. Not for real flight. Answers can
          be wrong.
        </p>
        <p id="health" className={`health ${health.status}`} role="status">{health.text}</p>
        <AppearanceSettings />
      </header>
      <main>
        {list && (
          <Workspace list={list} models={health.models} offline={health.status === "unavailable"} />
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
