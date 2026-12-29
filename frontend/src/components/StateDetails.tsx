import { describeChange, describeReading, spanLabel } from "../format.ts";
import type { EventView, StateView, VariableInfo } from "../types.ts";

interface Props {
  view: StateView;
  variables: VariableInfo[];
}

export function Readings({ view, variables }: Props) {
  return (
    <div className="readings">
      {variables.map((variable) => {
        const value = view.current.values[variable.key] ?? null;
        const updated = view.current.last_updated[variable.key];
        const [number, unit] = value === null ? ["–", ""] : describeReading(variable, value);
        const note = value === null ? "Not available"
          : updated !== undefined ? `Last updated at observation ${updated}` : null;
        return (
          <div key={variable.key} className={note ? "reading attention" : "reading"}>
            <div className="name">{variable.label}</div>
            <div>
              <span className="value">{number}</span> <span className="unit">{unit}</span>
            </div>
            {note && <div className="note">{note}</div>}
          </div>
        );
      })}
    </div>
  );
}

export function Changes({ view, variables }: Props) {
  return (
    <>
      <h3>Calculated changes up to now</h3>
      {view.changes.length === 0 ? <p className="muted">No earlier observations yet.</p> : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Over the last</th>
                {view.changes.map((span) => (
                  <th key={span.start_index} scope="col">{spanLabel(span)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {variables.map((variable) => (
                <tr key={variable.key}>
                  <th scope="row">{variable.label} ({variable.unit})</th>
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
      )}
    </>
  );
}

export function Events({ events }: { events: EventView[] }) {
  return (
    <>
      <h3>Moments to discuss</h3>
      <p className="muted">
        Found by two simple rules. They are not warnings or fault detection, and the model does
        not see them.
      </p>
      <ul className="events">
        {events.length === 0 && <li className="muted">None so far.</li>}
        {events.map((event) => (
          <li key={`${event.title}-${event.index}`}>
            {event.title} (observation {event.index}). {event.description}
          </li>
        ))}
      </ul>
    </>
  );
}
