import { useEffect, type CSSProperties } from "react";

import { moment } from "../format.ts";
import type { StateView, VariableInfo } from "../types.ts";
import { useReplay } from "../useReplay.ts";
import { Events, Readings, ReadingsTable, Trends } from "./StateDetails.tsx";

interface Props {
  scenarioId: string;
  start: number;
  speed: number;
  onSpeed: (speed: number) => void;
  variables: VariableInfo[];
  onView: (view: StateView | null) => void;
  source: string;
}

export function Replay({
  scenarioId, start, speed, onSpeed, variables, onView, source,
}: Props) {
  const { view, position, playing, error, moveTo, togglePlay } =
    useReplay(scenarioId, speed, start);

  // The question panel needs the state that is on the screen.
  useEffect(() => onView(view), [view, onView]);

  const last = view?.last_position ?? 0;
  const state = playing ? "Playing" : view && position >= last ? "End of replay" : "Paused";
  return (
    <>
      <div className="transport">
        <p className="clock">
          <strong id="clock">{view ? moment(view) : "–"}</strong>
          <span className="small">
            {view && (view.timed
              ? `Observation ${view.position} of ${view.last_position}`
              : `of ${view.last_position}. Time between observations not known.`)}
          </span>
          <span className="small state">{state}</span>
        </p>
        <div className="timeline" style={{ "--progress": last ? position / last : 0 } as CSSProperties}>
          <input id="position" type="range" min={0} max={last} value={position}
            aria-label="Position in the replay" disabled={!view}
            aria-valuetext={`Observation ${position} of ${last}`}
            onChange={(event) => moveTo(Number(event.target.value))} />
          {view?.events.map((event) => (
            <span key={`${event.title}-${event.index}`} className="mark" aria-hidden="true"
              style={{ "--at": event.index / last } as CSSProperties} />
          ))}
        </div>
        <div className="controls">
          <button id="play" type="button" className="primary" disabled={!view}
            onClick={togglePlay}>
            {playing ? "Pause" : "Play"}
          </button>
          <button id="back" type="button" aria-label="− 1 observation"
            disabled={position <= 0} onClick={() => moveTo(position - 1)}>− 1</button>
          <button id="forward" type="button" aria-label="+ 1 observation"
            disabled={position >= last} onClick={() => moveTo(position + 1)}>+ 1</button>
          <button id="reset" type="button" onClick={() => moveTo(0)}>Reset</button>
          <select id="speed" aria-label="Speed" value={speed}
            onChange={(event) => onSpeed(Number(event.target.value))}>
            {[1, 5, 10].map((value) => <option key={value} value={value}>{value}×</option>)}
          </select>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {view && (
        <>
          <Readings view={view} variables={variables} />
          <Events events={view.events} onGo={moveTo} />
          <a className="to-question" href="#question">Ask about this moment</a>
          <div className="disclosures">
            <details>
              <summary>Trends and changes</summary>
              <Trends view={view} variables={variables} />
            </details>
            <details>
              <summary>Earlier readings</summary>
              <ReadingsTable view={view} variables={variables} />
            </details>
            <details>
              <summary>About this data</summary>
              <p>Source: {source}.</p>
              <p>
                Moments to discuss, such as a level-off, are found by two simple rules. They are
                not warnings or fault detection, and the model does not see them.
              </p>
            </details>
          </div>
        </>
      )}
    </>
  );
}
