import { useEffect } from "react";

import { moment } from "../format.ts";
import type { StateView, VariableInfo } from "../types.ts";
import { useReplay } from "../useReplay.ts";
import { Changes, Events, Readings } from "./StateDetails.tsx";

interface Props {
  scenarioId: string;
  speed: number;
  onSpeed: (speed: number) => void;
  variables: VariableInfo[];
  onView: (view: StateView | null) => void;
}

export function Replay({ scenarioId, speed, onSpeed, variables, onView }: Props) {
  const { view, position, playing, error, moveTo, togglePlay } = useReplay(scenarioId, speed);

  // The question panel needs the state that is on the screen.
  useEffect(() => onView(view), [view, onView]);

  const last = view?.last_position ?? 0;
  return (
    <>
      <div className="controls">
        <button id="play" type="button" className="primary" disabled={!view} onClick={togglePlay}>
          {playing ? "Pause" : "Play"}
        </button>
        <button id="back" type="button" aria-label="One observation back"
          disabled={position <= 0} onClick={() => moveTo(position - 1)}>− 1</button>
        <button id="forward" type="button" aria-label="One observation forward"
          disabled={position >= last} onClick={() => moveTo(position + 1)}>+ 1</button>
        <button id="reset" type="button" onClick={() => moveTo(0)}>Reset</button>
        <label htmlFor="speed">Speed</label>
        <select id="speed" value={speed} onChange={(event) => onSpeed(Number(event.target.value))}>
          {[1, 5, 10].map((value) => <option key={value} value={value}>{value}×</option>)}
        </select>
      </div>
      <input id="position" type="range" min={0} max={last} value={position}
        aria-label="Position in the replay" disabled={!view}
        onChange={(event) => moveTo(Number(event.target.value))} />
      {error && <p className="error" role="alert">{error}</p>}
      {view && (
        <>
          <p className="clock">
            <strong id="clock">{moment(view)}</strong>{" "}
            <span className="muted">
              {view.timed
                ? `Observation ${view.position} of ${view.last_position}`
                : `of ${view.last_position}. The time between observations is not known.`}
            </span>
          </p>
          <Readings view={view} variables={variables} />
          <Changes view={view} variables={variables} />
          <Events events={view.events} />
        </>
      )}
    </>
  );
}
