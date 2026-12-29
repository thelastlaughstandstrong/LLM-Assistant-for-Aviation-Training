import type { TrendPoint } from "../trend.ts";

const WIDTH = 100;
const HEIGHT = 24;
const EDGE = 4; // room for the end dot
const px = (point: TrendPoint) => EDGE + point.x * (WIDTH - 2 * EDGE);
const py = (point: TrendPoint) => HEIGHT - EDGE - point.y * (HEIGHT - 2 * EDGE);

/** A shape for the eye. The values are in the table of earlier readings. */
export function Sparkline({ points }: { points: (TrendPoint | null)[] }) {
  const now = points.at(-1);
  return (
    <svg className="trend" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-hidden="true">
      {points.map((point, place) => {
        const before = points[place - 1];
        return point && before && (
          <line key={place} x1={px(before)} y1={py(before)} x2={px(point)} y2={py(point)}
            className={point.old ? "old" : undefined} />
        );
      })}
      {now && <circle cx={px(now)} cy={py(now)} r={2.5} />}
    </svg>
  );
}
