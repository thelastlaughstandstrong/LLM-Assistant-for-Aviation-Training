// Turns the readings the server sent into points of a small trend line. This is drawing
// only: no reading is filled in, smoothed or estimated.

import type { StateView, VariableInfo } from "./types.ts";

export interface TrendPoint {
  index: number; // observation
  x: number; // 0 to 1, oldest to now
  y: number; // 0 to 1, lowest to highest of the visible range
  value: number;
  old: boolean; // the instrument had not refreshed this value
}

// The smallest range that fills the height, so that small wobbles do not look dramatic.
const SMALLEST_RANGE: Record<string, number> = {
  altitude_ft: 100,
  airspeed_kt: 10,
  vertical_speed_fpm: 300,
  pitch_deg: 5,
  roll_deg: 10,
  heading_deg: 10,
};

/** One entry for each observation, oldest first. Null where the reading is missing. */
export function trendPoints(view: StateView, variable: VariableInfo): (TrendPoint | null)[] {
  const all = [...view.history, view.current];
  const place = (item: (typeof all)[number]) => item.time_s ?? item.index;
  const start = place(all[0]!);
  const length = place(view.current) - start || 1;

  let previous: number | null = null;
  const drawn = all.map((item) => {
    const value = item.values[variable.key] ?? null;
    if (value === null) return null;
    // A heading from 350 to 10 continues to 370, so a turn through north has no jump.
    const height: number = variable.key === "heading_deg" && previous !== null
      ? previous + ((((value - previous) % 360) + 540) % 360) - 180
      : value;
    previous = height;
    return height;
  });
  const known = drawn.filter((height) => height !== null);
  const low = Math.min(...known);
  const high = Math.max(...known);
  const range = Math.max(high - low, SMALLEST_RANGE[variable.key] ?? 1);
  const bottom = (low + high - range) / 2;

  return all.map((item, number) => {
    const height = drawn[number] ?? null;
    return height === null ? null : {
      index: item.index,
      x: (place(item) - start) / length,
      y: (height - bottom) / range,
      value: item.values[variable.key]!,
      old: variable.key in item.last_updated,
    };
  });
}
