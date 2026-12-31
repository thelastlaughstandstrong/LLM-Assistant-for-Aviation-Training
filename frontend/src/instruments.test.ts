import assert from "node:assert/strict";
import { test } from "node:test";

import { bankAngle, climbArrow, compassAngle, horizonOffset, liveValue } from "./instruments.ts";
import type { StateView } from "./types.ts";

test("nose up shows more sky, and extreme pitch stays inside the drawing", () => {
  assert.ok(horizonOffset(5) > 0); // down on the screen
  assert.ok(horizonOffset(-5) < 0);
  assert.equal(horizonOffset(0), 0);
  assert.equal(horizonOffset(90), horizonOffset(20));
  assert.ok(horizonOffset(90) < 9);
});

test("a right bank turns clockwise and headings turn from north through east", () => {
  assert.equal(bankAngle(15), 15);
  assert.equal(bankAngle(-15), -15);
  assert.deepEqual([0, 90, 197.1, 360].map(compassAngle), [0, 90, 197.1, 0]);
});

test("the arrow shows the direction of the number beside it", () => {
  assert.ok(climbArrow(500) < 0); // up on the screen
  assert.ok(climbArrow(-500) > 0);
  assert.equal(climbArrow(0.3), 0); // shown as 0
  assert.equal(climbArrow(-0.3), 0);
  assert.ok(Math.abs(climbArrow(2000)) > Math.abs(climbArrow(100)));
  assert.equal(climbArrow(9000), climbArrow(2000));
});

test("a missing or old reading is never drawn as a state", () => {
  const view = { current: { index: 9, time_s: 9,
    values: { pitch_deg: 0, roll_deg: null, heading_deg: 270 },
    last_updated: { heading_deg: 3 } } } as unknown as StateView;
  assert.equal(liveValue(view, "pitch_deg"), 0); // zero is a reading
  assert.equal(liveValue(view, "roll_deg"), null);
  assert.equal(liveValue(view, "heading_deg"), null);
  assert.equal(liveValue(view, "airspeed_kt"), null);
});
