import { useEffect, useState } from "react";

import { getHealth, getScenarios, healthText, messageOf } from "./api.ts";
import { Workspace } from "./components/Workspace.tsx";
import type { ModelOption, ScenarioList } from "./types.ts";

/** The state of the model, and the models that can be chosen. */
function useHealth() {
  const [text, setText] = useState("Checking the model…");
  const [models, setModels] = useState<ModelOption[]>([]);
  useEffect(() => {
    let active = true;
    const check = async () => {
      const health = await getHealth();
      if (!active) return;
      setText(healthText(health));
      if (health) setModels(health.models); // without a backend, keep the last known list
    };
    void check();
    const timer = setInterval(check, 15_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  return { text, models };
}

export function App() {
  const health = useHealth();
  const [list, setList] = useState<ScenarioList | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getScenarios(controller.signal).then(setList, (problem) => {
      if (!controller.signal.aborted) setError(messageOf(problem));
    });
    return () => controller.abort();
  }, []);

  return (
    <>
      <header>
        <h1>AeroTutor</h1>
        <p className="disclaimer">
          For education with simulated and recorded data only. Not for real flight. Answers can
          be wrong.
        </p>
        <p id="health" className="health" role="status">{health.text}</p>
      </header>
      <main>
        {list && <Workspace list={list} models={health.models} />}
        {error && <p className="error" role="alert">{error}</p>}
      </main>
    </>
  );
}
