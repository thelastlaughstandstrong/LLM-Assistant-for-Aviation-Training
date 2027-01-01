import type { CSSProperties } from "react";

import { cockpitPhoto } from "../photo.ts";
import { AIRCRAFT } from "./Aircraft.tsx";

const style = (values: Record<string, string | number>) => values as CSSProperties;

/** Stars at fixed places that look random. Each group twinkles as one layer. There are none
    behind the readings, and none is round: a dot beside a number would look like a decimal
    point. */
const STARS = [0, 1, 2].map((group) => Array.from({ length: 26 }, (_, n) => {
  const k = n * 3 + group + 1;
  return { x: (k * 611.8) % 1600, y: ((k * 377.3) % 1000) ** 1.05 * 0.42, r: 2.6 + ((k * 7) % 5) * 0.6 };
}).filter(({ x, y }) => x > 660 || y < 190));

/** Runway lights in perspective: two edges and the centre line. Below the readings, where the
    page is empty. */
const LIGHTS = Array.from({ length: 9 }, (_, n) => (n / 8) ** 1.7).flatMap((near) =>
  [-1, 0, 1].map((side) => ({ x: 390 + side * (9 + near * 150), y: 808 + near * 88,
    r: (side === 0 ? 0.8 : 1.1) + near * 2 })));

const CLOUDS = [ // place and width in vw, height in %, seconds for one crossing
  { x: 4, top: 9, width: 24, time: 150 }, { x: 40, top: 27, width: 17, time: 190 },
  { x: 72, top: 7, width: 28, time: 130 }, { x: 88, top: 40, width: 15, time: 210 },
];

/** Behind the whole page: an illustrated sky, or the photograph if it exists and is chosen.
    backdrop.css shows one of them. Moving parts are layers of their own, so that the browser
    only shifts or fades them and does not draw them again. */
export function Backdrop() {
  return (
    <div className="backdrop decoration" aria-hidden="true">
      {cockpitPhoto && (
        <div className="cockpit">
          <div className="photo" style={style({ "--photo": `url("${cockpitPhoto}")` })} />
          <div className="ambient" />
        </div>
      )}
      <div className="sky">
        <div className="ambient" />
        {STARS.map((stars, group) => (
          <svg key={group} className="night twinkle" viewBox="0 0 1600 900"
            style={style({ "--group": group })}>
            {stars.map(({ x, y, r }) => (
              <path key={x} d={`M${x} ${y - r}Q${x} ${y} ${x + r} ${y}Q${x} ${y} ${x} ${y + r}`
                + `Q${x} ${y} ${x - r} ${y}Q${x} ${y} ${x} ${y - r}`} />
            ))}
          </svg>
        ))}
        {CLOUDS.map(({ x, top, width, time }) => (
          <svg key={x} className="day cloud" viewBox="0 0 200 72"
            style={style({ "--x": x, "--time": time, top: `${top}%`, width: `${width}vw` })}>
            <path d="M28 66a22 22 0 0 1 3-43 34 34 0 0 1 62-8 27 27 0 0 1 43 12 20 20 0 0 1 36 39z" />
          </svg>
        ))}
        <svg viewBox="0 0 1600 900">
          <linearGradient id="cloud-fill" x2="0" y2="1">
            <stop offset="0.35" stopColor="#FFF" /><stop offset="1" stopColor="#FFF" stopOpacity="0" />
          </linearGradient>
          <path className="sky-route" d="M0 624A2300 2300 0 0 1 1600 624" />
          <path className="sky-route" d="M-40 210Q700 20 1640 250" />
          <path className="ridge far" d="M0 650L120 592 210 618 340 540 450 602 560 566 690 622 820 560 930 606 1060 530 1190 602 1310 560 1440 612 1600 570V900H0z" />
          <path className="ridge middle" d="M0 724L160 652 290 702 430 642 600 716 760 668 900 722 1080 652 1240 712 1400 666 1600 716V900H0z" />
          <path className="ridge near" d="M0 806Q210 742 430 792T860 792T1270 784T1600 794V900H0z" />
          <g className="night runway">
            {LIGHTS.map(({ x, y, r }) => <circle key={`${x} ${y}`} cx={x} cy={y} r={r} />)}
          </g>
        </svg>
        {/* The first route is part of a circle around (800, 2780), so the aircraft only turns.
            It crosses the emptiest part of the page, not the readings. */}
        <svg className="sky-aircraft" viewBox="0 0 1600 900">
          <path d={AIRCRAFT} transform="translate(800 480) scale(2.8) translate(-12 -12)" />
        </svg>
      </div>
    </div>
  );
}
