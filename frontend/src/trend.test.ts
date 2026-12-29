import assert from "node:assert/strict";
import { test } from "node:test";

import { trendPoints } from "./trend.ts";
import type { ObservationView, StateView, VariableInfo } from "./types.ts";

const variable = (key: string): VariableInfo => ({ key, label: key, unit: "", decimals: 0 });
const view = (key: string, values: (number | null)[], times?: number[], old: number[] = []) => {
  const all: ObservationView[] = values.map((value, index) => ({
    index, time_s: times?.[index] ?? null, values: { [key]: value },
    last_updated: old.includes(index) ? { [key]: 0 } : {},
  }));
  return { history: all.slice(0, -1), current: all.at(-1)! } as StateView;
};

test("points are placed by recorded time, or by observation without times", () => {
  const xs = (times?: number[]) =>
    trendPoints(view("altitude_ft", [0, 100, 200], times), variable("altitude_ft"))
      .map((point) => point!.x);
  assert.deepEqual(xs([0, 30, 40]), [0, 0.75, 1]);
  assert.deepEqual(xs(), [0, 0.5, 1]);
});

test("small changes stay small", () => {
  const [first, last] = trendPoints(view("altitude_ft", [1000, 1010]), variable("altitude_ft"));
  assert.ok(Math.abs(last!.y - first!.y - 0.1) < 1e-9);
});

test("a turn through north has no jump and keeps the real values", () => {
  const points = trendPoints(view("heading_deg", [340, 350, 10, 20]), variable("heading_deg"));
  const ys = points.map((point) => point!.y);
  assert.deepEqual(ys, [...ys].sort((a, b) => a - b));
  assert.deepEqual(points.map((point) => point!.value), [340, 350, 10, 20]);
});

test("missing readings stay missing and old ones are marked", () => {
  const points = trendPoints(view("airspeed_kt", [90, null, 92], undefined, [2]),
    variable("airspeed_kt"));
  assert.equal(points[1], null);
  assert.deepEqual([points[0]!.old, points[2]!.old], [false, true]);
  assert.deepEqual(trendPoints(view("airspeed_kt", [null]), variable("airspeed_kt")), [null]);
});
