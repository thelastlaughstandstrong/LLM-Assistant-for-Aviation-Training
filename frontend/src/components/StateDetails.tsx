import { describeChange, describeReading, spanLabel } from "../format.ts";
import { trendPoints } from "../trend.ts";
import type { EventView, ObservationView, StateView, VariableInfo } from "../types.ts";
import { Sparkline } from "./Sparkline.tsx";
import { TelemetryIcon } from "./TelemetryIcon.tsx";

interface Props {
  view: StateView;
  variables: VariableInfo[];
}

const when = (item: ObservationView) =>
  item.time_s === null ? `Obs. ${item.index}` : `${Number(item.time_s.toFixed(1))} s`;

export function Readings({ view, variables }: Props) {
  return (
    <dl className="readings">
      {variables.map((variable) => {
        const value = view.current.values[variable.key] ?? null;
        const updated = view.current.last_updated[variable.key];
        const [number, unit] = value === null ? ["–", ""] : describeReading(variable, value);
        const note = value === null ? "Not available"
          : updated !== undefined ? `Last updated at observation ${updated}` : null;
        return (
          <div key={variable.key} className="reading">
            <dt><TelemetryIcon view={view} name={variable.key} />{variable.label}</dt>
            <dd>
              <span className="value">{number}</span> <span className="small">{unit}</span>
              {note && <span className="caution">{note}</span>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

export function Trends({ view, variables }: Props) {
  const longest = view.changes.at(-1);
  if (!longest) return <p>No earlier observations yet.</p>;
  return (
    <>
      <div className="scroll" tabIndex={0} role="group" aria-label="Trends and changes">
        <table>
          <thead>
            <tr>
              <th scope="col">Change over the last</th>
              <th scope="col"><span className="sr-only">Trend</span></th>
              {view.changes.map((span) => (
                <th key={span.start_index} scope="col">{spanLabel(span)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {variables.map((variable) => (
              <tr key={variable.key}>
                <th scope="row">{variable.label} <span className="small">{variable.unit}</span></th>
                <td><Sparkline points={trendPoints(view, variable)} /></td>
                {view.changes.map((span) => {
                  const change = span.changes.find((item) => item.variable === variable.key);
                  return (
                    <td key={span.start_index}
                      title={change?.reason ? `Not calculated: ${change.reason}` : undefined}>
                      {change ? describeChange(variable, change) : "–"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Trend lines cover the last {spanLabel(longest)}. Dashed means not refreshed, a gap means
        missing.
      </p>
    </>
  );
}

/** The readings of the trend lines, which are also the ones in the model's prompt. */
export function ReadingsTable({ view, variables }: Props) {
  return (
    <div className="scroll" tabIndex={0} role="group" aria-label="Readings">
      <table>
        <thead>
          <tr>
            <th scope="col">At</th>
            {variables.map((variable) => (
              <th key={variable.key} scope="col">{variable.label} ({variable.unit})</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...view.history, view.current].map((item) => (
            <tr key={item.index}>
              <th scope="row">{when(item)}</th>
              {variables.map((variable) => {
                const value = item.values[variable.key] ?? null;
                const side = value === null ? "" : describeReading(variable, value)[1]
                  .replace(variable.unit, "");
                return (
                  <td key={variable.key}>
                    {value === null ? "–" : describeReading(variable, value)[0] + side}
                    {variable.key in item.last_updated && " (old)"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Shown only if there is something to discuss. */
export function Events({ events, onGo }: {
  events: EventView[]; onGo: (position: number) => void;
}) {
  if (events.length === 0) return null;
  return (
    <div className="events">
      <h3>Moments to discuss</h3>
      <ul>
        {events.map((event) => (
          <li key={`${event.title}-${event.index}`}>
            <button type="button" className="link" onClick={() => onGo(event.index)}>
              {event.title}, observation {event.index}
            </button>
            <p className="small">{event.description}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
