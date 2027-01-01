import { useState } from "react";

import type { ModelOption, ScenarioList, StateView } from "../types.ts";
import type { Chats } from "../useConversations.ts";
import { ChatPanel } from "./ChatPanel.tsx";
import { Replay } from "./Replay.tsx";

const ORIGINS = {
  recorded_flight: "Recorded flight",
  recorded_simulator: "Recorded in a flight simulator",
  synthetic: "Invented data",
  modified_recording: "Recording changed for training",
};

interface Props {
  list: ScenarioList;
  models: ModelOption[];
  offline: boolean;
  chats: Chats;
}

/** Holds what both panels need: the scenario and the state on the screen. */
export function Workspace({ list, models, offline, chats }: Props) {
  // A new visit starts the replay again, at the start or at the moment of an answer.
  const [visit, setVisit] = useState({ id: 0, scenarioId: list.scenarios[0]?.id ?? "", start: 0 });
  const [speed, setSpeed] = useState(1); // kept when the scenario changes
  const [view, setView] = useState<StateView | null>(null);
  const scenario = list.scenarios.find((item) => item.id === visit.scenarioId);
  if (!scenario) return <p className="error" role="alert">No scenarios were found.</p>;

  const show = (scenarioId: string, start: number) => {
    // A saved conversation can name a scenario that no longer exists.
    if (!list.scenarios.some((item) => item.id === scenarioId)) return;
    setVisit((old) => ({ id: old.id + 1, scenarioId, start }));
  };

  return (
    <>
      <section className="replay" aria-labelledby="replay-title">
        <h2 id="replay-title" className="sr-only">Flight replay</h2>
        <div>
          <select id="scenario" aria-label="Scenario" value={visit.scenarioId}
            onChange={(event) => show(event.target.value, 0)}>
            {list.scenarios.map((item) => (
              <option key={item.id} value={item.id}>{item.title}</option>
            ))}
          </select>
          <p className="small">{scenario.aircraft_type}. {ORIGINS[scenario.origin]}.</p>
        </div>
        {/* The key starts a new replay for each visit. */}
        <Replay key={visit.id} scenarioId={visit.scenarioId} start={visit.start} speed={speed}
          onSpeed={setSpeed} variables={list.variables} onView={setView}
          source={scenario.attribution} />
      </section>
      <ChatPanel view={view} scenarioTitle={scenario.title} models={models} offline={offline}
        variables={list.variables} onShow={show} chats={chats} />
    </>
  );
}
