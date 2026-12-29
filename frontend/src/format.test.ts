import assert from "node:assert/strict";
import { test } from "node:test";

import {
  describeChange, describeReading, formatNumber, moment, signed, spanLabel, splitCitations,
} from "./format.ts";
import type { StateView, VariableInfo } from "./types.ts";

const variable = (key: string, unit: string, decimals: number): VariableInfo =>
  ({ key, label: key, unit, decimals });
const heading = variable("heading_deg", "deg", 0);
const roll = variable("roll_deg", "deg", 1);
const pitch = variable("pitch_deg", "deg", 1);
const speed = variable("vertical_speed_fpm", "ft/min", 0);
const change = (difference: number | null, direction: string | null = null) =>
  ({ variable: "", difference, direction, reason: null });

test("signs are clear and zero has none", () => {
  assert.equal(formatNumber(-0.04, 1), "0.0");
  assert.equal(signed(-0.4, 0), "0");
  assert.equal(signed(48, 0), "+48");
  assert.equal(signed(-48, 0), "\u221248");
});

test("readings say which way", () => {
  assert.deepEqual(describeReading(heading, 5), ["005", "deg"]);
  assert.deepEqual(describeReading(heading, 359.7), ["000", "deg"]);
  assert.deepEqual(describeReading(roll, -15.4), ["15.4", "deg left"]);
  assert.deepEqual(describeReading(pitch, 1.9), ["1.9", "deg nose up"]);
  assert.deepEqual(describeReading(roll, -0.01), ["0.0", "deg"]);
  assert.deepEqual(describeReading(speed, 516), ["+516", "ft/min"]);
});

test("changes use the server's direction and never invent a value", () => {
  assert.equal(describeChange(heading, change(-104, "left")), "104 left");
  assert.equal(describeChange(heading, change(0, null)), "0");
  assert.equal(describeChange(roll, change(8.3)), "8.3 right");
  assert.equal(describeChange(speed, change(null)), "–");
});

test("seconds appear only where time was recorded", () => {
  const view = (time_s: number | null) => ({ position: 7, current: { time_s } }) as StateView;
  assert.equal(moment(view(74.04)), "74 s");
  assert.equal(moment(view(0)), "0 s");
  assert.equal(moment(view(null)), "Observation 7");
  const span = { start_index: 10, end_index: 40, average_altitude_rate_fpm: null, changes: [] };
  assert.equal(spanLabel({ ...span, elapsed_s: null }), "30 obs.");
  assert.equal(spanLabel({ ...span, elapsed_s: 29.96 }), "30 s");
});

test("citations are separated from the text, which stays unchanged", () => {
  assert.deepEqual(splitCitations("It climbs [P1, p2]. Not [V1]."),
    [{ text: "It climbs " }, { label: "P1" }, { label: "P2" }, { text: ". Not [V1]." }]);
  assert.deepEqual(splitCitations("No source."), [{ text: "No source." }]);
});
