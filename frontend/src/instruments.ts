// Turns a reading into the position of a small drawing. Nothing is smoothed or estimated.

import { formatNumber } from "./format.ts";
import type { StateView } from "./types.ts";

/** The value that a drawing may show. Null if the reading is missing or was not refreshed:
    the drawing then shows no state, and the text beside it says why. */
export function liveValue(view: StateView, key: string): number | null {
  if (view.current.last_updated[key] !== undefined) return null;
  return view.current.values[key] ?? null;
}

/** How far the horizon line moves, on a 24 × 24 grid. Nose up (positive) moves the horizon
    down, as in an attitude indicator. It stops at 20 degrees, near the edge of the drawing. */
export const horizonOffset = (pitch: number) => Math.max(-20, Math.min(20, pitch)) * 0.35;

/** SVG turns clockwise for positive angles. Seen from behind, a right bank (positive) lowers
    the right wing, which is clockwise too. */
export const bankAngle = (roll: number) => roll;

/** North is up, and east is a quarter turn clockwise. The backend allows 0 to 360. */
export const compassAngle = (heading: number) => heading % 360;

/** An arrow from the middle. Negative is up on the screen. Zero if the number beside it is 0.
    Its length grows up to 2,000 ft/min, so that a small rate does not look dramatic. */
export function climbArrow(rate: number): number {
  const direction = Math.sign(Number(formatNumber(rate, 0).replace("\u2212", "-")));
  return direction === 0 ? 0 : -direction * (2.5 + 5.5 * Math.min(1, Math.abs(rate) / 2000));
}
