import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

import {
  ALLOWED, DEFAULTS, STORAGE_KEY, loadPreferences, parsePreferences, resolve,
  savePreferences, type Preferences, type SystemSettings,
} from "./preferences.ts";

const changed: Preferences =
  { theme: "light", palette: "colourblind", contrast: "high", motion: "off", fontSize: "large" };

function memory(start: Record<string, string> = {}) {
  const items = new Map(Object.entries(start));
  return {
    items,
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
  };
}
const blocked = (): never => { throw new Error("storage is blocked"); };

test("saved preferences are restored and other data is left alone", () => {
  const storage = memory({ "aerotutor.conversations.v1": "chats" });
  assert.equal(savePreferences(() => storage, changed), true);
  assert.deepEqual(loadPreferences(() => storage), changed);
  assert.equal(storage.items.get("aerotutor.conversations.v1"), "chats");
  assert.equal(storage.items.size, 2);
});

test("missing or damaged preferences become the defaults", () => {
  for (const text of [null, "", "{", "null", "7", '"dark"', "[]", "{}"]) {
    assert.deepEqual(parsePreferences(text), DEFAULTS, String(text));
  }
});

test("an unsupported value is replaced without losing the others", () => {
  const text = JSON.stringify({ ...changed, theme: "sepia", motion: 3, extra: true });
  assert.deepEqual(parsePreferences(text), { ...changed, theme: "dark", motion: "standard" });
});

test("blocked storage does not stop the page", () => {
  assert.deepEqual(loadPreferences(blocked), DEFAULTS);
  assert.equal(savePreferences(blocked, changed), false);
  assert.equal(savePreferences(() => ({ setItem: blocked }), changed), false);
});

test("the system decides the theme only for System Default", () => {
  const theme = (choice: Preferences["theme"], dark: boolean) =>
    resolve({ ...DEFAULTS, theme: choice }, { dark, reducedMotion: false }).theme;
  assert.equal(theme("system", true), "dark");
  assert.equal(theme("system", false), "light");
  assert.equal(theme("dark", false), "dark");
  assert.equal(theme("light", true), "light");
});

test("the system can reduce motion but never add it", () => {
  const motion = (choice: Preferences["motion"], reducedMotion: boolean) =>
    resolve({ ...DEFAULTS, motion: choice }, { dark: true, reducedMotion }).motion;
  assert.equal(motion("standard", false), "standard");
  assert.equal(motion("standard", true), "reduced");
  assert.equal(motion("reduced", false), "reduced");
  assert.equal(motion("off", true), "off");
});

test("a background saved by an earlier version is dropped, and everything else is kept", () => {
  for (const background of ["photo", "illustrated"]) {
    const storage = memory({ [STORAGE_KEY]: JSON.stringify({ ...changed, background }),
      "aerotutor.conversations.v1": "chats" });
    const loaded = loadPreferences(() => storage);
    assert.deepEqual(loaded, changed);
    savePreferences(() => storage, loaded);
    assert.deepEqual(JSON.parse(storage.items.get(STORAGE_KEY)!), changed);
    assert.equal(storage.items.get("aerotutor.conversations.v1"), "chats");
  }
});

test("the early script in index.html gives the same result as preferences.ts", () => {
  const page = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const script = /<script>([\s\S]*?)<\/script>/.exec(page)![1]!;
  function early(text: string | null, system: SystemSettings) {
    const dataset = {};
    runInNewContext(script, {
      localStorage: { getItem: (key: string) => (key === STORAGE_KEY ? text : null) },
      matchMedia: (query: string) => ({
        matches: query.includes("color-scheme: dark") ? system.dark : system.reducedMotion }),
      document: { documentElement: { dataset } },
    });
    return dataset;
  }
  const texts: (string | null)[] = [null, "{", "null", "7", JSON.stringify(changed)];
  for (const [key, values] of Object.entries(ALLOWED)) {
    for (const value of [...values, "unknown"]) texts.push(JSON.stringify({ [key]: value }));
  }
  for (const text of texts) {
    for (const dark of [true, false]) {
      for (const reducedMotion of [true, false]) {
        const system = { dark, reducedMotion };
        assert.deepEqual(early(text, system), resolve(parsePreferences(text), system), String(text));
      }
    }
  }
});
