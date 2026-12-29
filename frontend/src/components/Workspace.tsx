import { useState } from "react";

import type { ModelOption, ScenarioList, StateView } from "../types.ts";
import { ChatPanel } from "./ChatPanel.tsx";
import { Replay } from "./Replay.tsx";

const ORIGINS = {
  recorded_flight: "Recorded flight",
  recorded_simulator: "Recorded in a flight simulator",
  synthetic: "Invented data",
  modified_recording: "Recording changed for training",
};

/** Holds what both panels need: the scenario and the state on the screen. */
export function Workspace({ list, models }: { list: ScenarioList; models: ModelOption[] }) {
  const [scenarioId, setScenarioId] = useState(list.scenarios[0]?.id ?? "");
  const [speed, setSpeed] = useState(1); // kept when the scenario changes
  const [view, setView] = useState<StateView | null>(null);
  const scenario = list.scenarios.find((item) => item.id === scenarioId);
  if (!scenario) return <p className="error" role="alert">No scenarios were found.</p>;

  return (
    <>
      <section className="panel" aria-labelledby="replay-title">
        <h2 id="replay-title">Replay</h2>
        <label htmlFor="scenario">Scenario</label>
        <select id="scenario" value={scenarioId}
          onChange={(event) => setScenarioId(event.target.value)}>
          {list.scenarios.map((item) => (
            <option key={item.id} value={item.id}>{item.title}</option>
          ))}
        </select>
        <p className="muted">
          {ORIGINS[scenario.origin]}. {scenario.aircraft_type}. Source: {scenario.attribution}.
        </p>
        {/* The key starts a new replay for each scenario. */}
        <Replay key={scenarioId} scenarioId={scenarioId} speed={speed} onSpeed={setSpeed}
          variables={list.variables} onView={setView} />
      </section>
      <ChatPanel view={view} scenarioTitle={scenario.title} models={models} />
    </>
  );
}
