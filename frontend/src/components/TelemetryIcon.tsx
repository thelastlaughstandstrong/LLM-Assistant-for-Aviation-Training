import type { ReactNode } from "react";

import { bankAngle, climbArrow, compassAngle, horizonOffset, liveValue } from "../instruments.ts";
import type { StateView } from "../types.ts";

const DIAL = <circle className="faint" cx="12" cy="12" r="9.5" />;

function horizon(pitch: number) {
  const y = 12 + horizonOffset(pitch);
  const half = Math.sqrt(81 - (y - 12) ** 2);
  return (
    <>
      <path className="ground"
        d={`M${12 - half} ${y}A9 9 0 ${y < 12 ? 1 : 0} 0 ${12 + half} ${y}z`} />
      <path d={`M${12 - half} ${y}H${12 + half}`} />
      <path className="own" d="M5.5 12H9M15 12h3.5M12 12h.01" />
    </>
  );
}

function verticalSpeed(rate: number) {
  const arrow = climbArrow(rate);
  if (arrow === 0) return <path d="M10 12h9" />;
  const tip = 12 + arrow;
  const back = tip - Math.sign(arrow) * 3;
  return <path d={`M14.5 12V${tip}M11.5 ${back}L14.5 ${tip}L17.5 ${back}`} />;
}

/** The drawings that follow a reading. */
const LIVE: Record<string, { frame: ReactNode; draw: (value: number) => ReactNode }> = {
  pitch_deg: { frame: DIAL, draw: horizon },
  roll_deg: {
    frame: <path className="faint" d="M1 12h2.5M20.5 12H23M12 1v2" />,
    draw: (roll) => (
      <g transform={`rotate(${bankAngle(roll)} 12 12)`}>
        <path d="M4.5 12h15M12 12V6M9.5 7h5" /><circle className="own" cx="12" cy="12" r="2" />
      </g>
    ),
  },
  heading_deg: {
    frame: <>{DIAL}<path d="M12 2.5v3.5" /><path className="faint" d="M21.5 12H19M12 21.5V19M2.5 12H5" /></>,
    draw: (heading) => (
      <path className="own" d="M12 6.5l3.5 9.5-3.5-2-3.5 2z"
        transform={`rotate(${compassAngle(heading)} 12 12)`} />
    ),
  },
  vertical_speed_fpm: {
    frame: <path className="faint" d="M5 4v16M5 4h3M5 12h3M5 20h3" />,
    draw: verticalSpeed,
  },
};

/** Symbols only. The speed dial has no needle, because a fixed one would look like a reading. */
const FIXED: Record<string, ReactNode> = {
  altitude_ft: <path d="M2.5 19.5L9 8l4 7 2.5-4 6 8.5zM7.2 11.2l1.8 1.3 1.8-1.3" />,
  airspeed_kt: <><path d="M5 18.5a9.5 9.5 0 1 1 14 0" />
    <path d="M12 5.5V8M6 9l1.8 1.5M18 9l-1.8 1.5" /><path className="own" d="M12 13.5h.01" /></>,
};

/** A small drawing beside a reading. Hidden from screen readers: the text says the same. */
export function TelemetryIcon({ view, name }: { view: StateView; name: string }) {
  const live = LIVE[name];
  const value = liveValue(view, name);
  return (
    <svg className={live && value === null ? "icon instrument unknown" : "icon instrument"}
      viewBox="0 0 24 24" aria-hidden="true" data-reading={name}>
      {live ? <>{live.frame}{value === null ? <path d="M7 17L17 7" /> : live.draw(value)}</>
        : FIXED[name]}
    </svg>
  );
}
