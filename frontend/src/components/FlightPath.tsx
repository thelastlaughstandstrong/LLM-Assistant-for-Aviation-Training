import { AIRCRAFT } from "./Aircraft.tsx";

/** An invented picture for an empty chat, not a recorded flight. The path is part of a circle
    around (200, 520), so animations.css only has to turn the aircraft around that point. */
export function FlightPath() {
  return (
    <svg className="flight-path decoration" viewBox="0 0 400 64" aria-hidden="true">
      <g className="stars">
        <circle cx="46" cy="16" r="1" /><circle cx="118" cy="8" r="1.3" />
        <circle cx="168" cy="44" r="1" /><circle cx="262" cy="7" r="1" />
        <circle cx="306" cy="52" r="1.3" /><circle cx="362" cy="18" r="1" />
      </g>
      <g className="clouds">
        <path d="M44 24a7 7 0 0 1 13-3 6 6 0 0 1 9 5H41a4 4 0 0 1 3-2z" />
        <path d="M232 56a8 8 0 0 1 15-3 7 7 0 0 1 10 6h-29a4 4 0 0 1 4-3z" />
      </g>
      <path className="route" d="M20 53.5A500 500 0 0 1 380 53.5" />
      <g className="waypoints">
        {[[80, 34.6], [200, 20], [320, 34.6]].map(([x, y]) => (
          <path key={x} d={`M${x} ${y! - 4.5}l4.5 4.5-4.5 4.5-4.5-4.5z`} />
        ))}
      </g>
      <g className="flight-aircraft"><path d={AIRCRAFT} transform="translate(188 8)" /></g>
    </svg>
  );
}
