import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { ACTIVE_KEY, PREFIX, SAVING_KEY, createStore } from "./conversationStore.ts";
import {
  INTERRUPTED, cautionsOf, fileName, fromStored, groupByDay, search, titleFrom, toJson,
  toMarkdown, toStored, type Answerer, type Conversation, type Run,
} from "./conversations.ts";
import { STORAGE_KEY as PREFERENCES_KEY } from "./preferences.ts";

// Real answers, recorded by scripts/record_examples.py. A recording may have no passages,
// so these tests add two, whatever was recorded last.
const { examples } = JSON.parse(readFileSync(new URL("./recorded.json", import.meta.url), "utf8"));
const { vanilla } = examples[0];
const passage = (label: string, cited: boolean, section: string, text: string) => ({
  label, cited, section, text, pages: "p. 8-22", score: 5.1,
  document: "Pilot's Handbook of Aeronautical Knowledge (FAA-H-8083-25C)",
  chapter: "Chapter 8: Flight Instruments",
});
const aerotutor = { ...examples[0].aerotutor, sources: [
  passage("P1", true, "Gyroscopic Flight Instruments > Remote Indicating Compass",
    "Heading indicators that do not have this automatic northseeking capability are called “free” gyros."),
  passage("P2", false, "Compass Systems > The Vertical Card Magnetic Compass",
    "The vertical card magnetic compass eliminates some of the errors of the magnetic compass."),
] };
const VANILLA: Answerer = { kind: "vanilla" };
const E3: Answerer = { kind: "tutor", model: "E3", label: "E3, base model" };
const E8: Answerer = { kind: "tutor", model: "E8", label: "E8, aviation fine-tuned" };
const request = (question: string) => ({ scenario_id: "heading-not-refreshed", position: 90, question });

class Memory {
  items = new Map<string, string>();
  room = Infinity;
  get length() { return this.items.size; }
  key(place: number) { return [...this.items.keys()][place] ?? null; }
  getItem(key: string) { return this.items.get(key) ?? null; }
  removeItem(key: string) { this.items.delete(key); }
  setItem(key: string, value: string) {
    if (value.length > this.room) throw new DOMException("full", "QuotaExceededError");
    this.items.set(key, value);
  }
  conversations() { return [...this.items.keys()].filter((key) => key.startsWith(PREFIX)); }
}

/** A page whose answers arrive only when the test says so. */
function page(memory = new Memory()) {
  const waiting: { answerer: Answerer; arrive: (result?: Omit<Run, "answerer">) => Promise<void> }[] = [];
  const store = createStore({
    storage: () => memory,
    answer: (_, answerer) => new Promise((resolve) => {
      waiting.push({ answerer, arrive: async (result) => {
        resolve(result ?? (answerer.kind === "vanilla" ? { vanilla }
          : { tutor: { ...aerotutor, model_label: answerer.label } }));
        await new Promise((done) => setTimeout(done));
      } });
    }),
  });
  const ask = (question: string, answerers = [E3]) =>
    store.ask(request(question), "98 s, Heading", answerers);
  const active = () => store.getState().conversations
    .find((item) => item.id === store.getState().activeId);
  return { memory, store, waiting, ask, active };
}
async function answered(question = "Can I trust the heading?", memory = new Memory()) {
  const p = page(memory);
  void p.ask(question);
  await p.waiting[0]!.arrive();
  return p;
}

test("a conversation is restored after a reload, with evidence and cautions", async () => {
  const { memory, active } = await answered();
  const before = active()!;
  const after = page(memory).active()!;
  assert.equal(after.title, "Can I trust the heading?");
  assert.deepEqual({ ...after, entries: [] }, { ...before, entries: [] });
  const saved = after.entries[0]!.runs[0]!.tutor!;
  assert.deepEqual(saved.sources, aerotutor.sources);
  assert.deepEqual(cautionsOf(saved), cautionsOf(aerotutor));
  assert.deepEqual(saved.snapshot.current, aerotutor.snapshot.current);
  assert.deepEqual(saved.snapshot.history, aerotutor.snapshot.history);
  assert.deepEqual(after.entries[0]!.request, request("Can I trust the heading?"));
});

test("comparisons keep every model, and a shared passage is stored once", async () => {
  const p = page();
  void p.ask("Compare", [VANILLA, E3]);
  await p.waiting[0]!.arrive();
  await p.waiting[1]!.arrive();
  const { id, entries } = p.active()!;
  void p.store.askAgain(id, entries[0]!.id, [E8]);
  await p.waiting[2]!.arrive();
  const runs = page(p.memory).active()!.entries[0]!.runs;
  assert.deepEqual(runs.map((run) => run.answerer), [VANILLA, E3, E8]);
  assert.equal(runs[0]!.vanilla!.answer, vanilla.answer);
  assert.equal(runs[2]!.tutor!.model_label, "E8, aviation fine-tuned");
  assert.deepEqual(runs[2]!.tutor!.sources, aerotutor.sources);
  const text = p.memory.getItem(p.memory.conversations()[0]!)!;
  assert.equal(text.split(JSON.stringify(aerotutor.sources[0].text)).length - 1, 1);
});

test("renaming and deleting are saved", async () => {
  const p = await answered();
  const { id } = p.active()!;
  p.store.rename(id, "  Heading   check ");
  p.store.rename(id, "   "); // ignored
  assert.equal(page(p.memory).active()!.title, "Heading check");
  p.store.remove(id);
  assert.equal(p.store.getState().activeId, null);
  assert.deepEqual(page(p.memory).store.getState().conversations, []);
});

test("clearing removes every conversation and nothing else", async () => {
  const memory = new Memory();
  memory.setItem(PREFERENCES_KEY, "preferences");
  memory.setItem("another-application", "data");
  memory.setItem(`${PREFIX}damaged`, "{");
  const p = await answered("One", memory);
  p.store.open(null);
  void p.ask("Two");
  await p.waiting[1]!.arrive();
  assert.equal(memory.conversations().length, 3);
  p.store.clear();
  assert.deepEqual([...memory.items.keys()].sort(), ["another-application", PREFERENCES_KEY].sort());
  assert.deepEqual(p.store.getState().conversations, []);
  assert.equal(p.store.getState().unreadable, 0);
});

test("with saving off nothing new is stored, and nothing old is deleted", async () => {
  const p = await answered("Saved question");
  const stored = p.memory.getItem(p.memory.conversations()[0]!);
  p.store.setSaving(false);
  void p.ask("Private question");
  await p.waiting[1]!.arrive();
  p.store.open(null);
  void p.ask("Another private question");
  await p.waiting[2]!.arrive();
  assert.equal(p.store.getState().conversations.length, 2); // visible on this page
  assert.equal(p.memory.getItem(p.memory.conversations()[0]!), stored);

  // Turning it on again must not store what was asked meanwhile.
  p.store.setSaving(true);
  p.store.rename(p.store.getState().conversations[0]!.id, "New name");
  assert.ok(![...p.memory.items.values()].join().toLowerCase().includes("private"));
  assert.equal(page(p.memory).store.getState().conversations[0]!.title, "New name");
  assert.equal(page(p.memory).store.getState().saving, true);
});

test("the choice not to save is remembered", () => {
  const p = page();
  p.store.setSaving(false);
  assert.equal(p.memory.getItem(SAVING_KEY), "off");
  assert.equal(page(p.memory).store.getState().saving, false);
});

test("damaged conversations are skipped and the others still open", async () => {
  const { memory, active } = await answered();
  const good = memory.getItem(memory.conversations()[0]!)!;
  const broken = (change: (item: any) => void) => {
    const item = JSON.parse(good);
    change(item);
    return JSON.stringify(item);
  };
  const damaged = ["", "null", "7", "[]", "{}", good.slice(0, 500),
    broken((item) => { item.entries[0].runs[0].tutor.sources = null; }),
    broken((item) => { item.entries[0].runs[0].tutor.snapshot.current.values.roll_deg = "1"; }),
    broken((item) => { delete item.entries[0].runs[0].tutor.inference; }),
    broken((item) => { item.passages = []; }),
    broken((item) => { item.updatedAt = "today"; })];
  damaged.forEach((text, place) => {
    assert.equal(fromStored(text), null, String(place));
    memory.setItem(`${PREFIX}damaged-${place}`, text);
  });
  memory.setItem(`${PREFIX}wrong-id`, good);
  const { conversations, unreadable } = page(memory).store.getState();
  assert.deepEqual(conversations.map((item) => item.id), [active()!.id]);
  assert.equal(unreadable, damaged.length + 1);
});

test("a full storage is reported, keeps the old version and recovers", async () => {
  const p = await answered();
  const key = p.memory.conversations()[0]!;
  const old = p.memory.getItem(key);
  p.memory.room = old!.length;
  void p.ask("One more");
  await p.waiting[1]!.arrive();
  assert.equal(p.store.getState().problem, "full");
  assert.equal(p.memory.getItem(key), old);
  assert.equal(p.active()!.entries.length, 2); // still on the page
  p.memory.room = Infinity;
  p.store.open(null);
  void p.ask("Another chat");
  await p.waiting[2]!.arrive();
  p.store.remove(p.active()!.id); // makes room, so the rest is saved
  assert.equal(p.store.getState().problem, null);
  assert.equal(page(p.memory).store.getState().conversations[0]!.entries.length, 2);
});

test("blocked storage does not stop the chat", async () => {
  const store = createStore({ storage: () => { throw new Error("blocked"); },
    answer: async () => ({ tutor: aerotutor }) });
  assert.equal(store.getState().problem, "blocked");
  assert.equal(await store.ask(request("Hello?"), "98 s", [E3]), true);
  assert.equal(store.getState().conversations.length, 1);
  store.rename(store.getState().activeId!, "Name");
  store.setSaving(false);
  store.clear();
  assert.equal(store.getState().conversations.length, 0);
});

test("a reload during an answer leaves a question that can be asked again", async () => {
  const p = page();
  void p.ask("Interrupted", [VANILLA, E3]);
  await p.waiting[0]!.arrive();
  const again = page(p.memory);
  const [first, second] = again.active()!.entries[0]!.runs;
  assert.equal(first!.vanilla!.answer, vanilla.answer);
  assert.deepEqual(second!.error, { message: INTERRUPTED, stopped: false });
  assert.equal(second!.running, undefined);
});

test("an answer goes to its own conversation after switching", async () => {
  const p = await answered("First");
  const first = p.active()!.id;
  p.store.open(null);
  void p.ask("Second");
  const second = p.active()!.id;
  p.store.open(first);
  assert.equal(await p.ask("Too early"), false); // one question at a time
  await p.waiting[1]!.arrive();
  const { conversations, activeId, progress, waiting } = p.store.getState();
  assert.equal(activeId, first);
  assert.equal(waiting, null);
  assert.match(progress, /another conversation/);
  assert.equal(conversations.find((item) => item.id === first)!.entries.length, 1);
  assert.ok(conversations.find((item) => item.id === second)!.entries[0]!.runs[0]!.tutor);
});

for (const [name, action] of [
  ["deleted", (p: ReturnType<typeof page>, id: string) => p.store.remove(id)],
  ["cleared", (p: ReturnType<typeof page>) => p.store.clear()],
] as const) {
  test(`a late answer does not bring back a ${name} conversation`, async () => {
    const p = page();
    const asked = p.ask("Delete me", [VANILLA, E3]);
    action(p, p.active()!.id);
    assert.notEqual(p.store.getState().waiting, null); // the model is still busy
    await p.waiting[0]!.arrive();
    await asked;
    assert.equal(p.waiting.length, 1); // the second model was not asked
    assert.deepEqual(p.store.getState().conversations, []);
    assert.deepEqual(p.memory.conversations(), []);
    assert.equal(p.store.getState().waiting, null);
  });
}

test("a conversation deleted in another tab stays deleted", async () => {
  const p = page();
  void p.ask("Two tabs");
  const key = p.memory.conversations()[0]!;
  p.memory.removeItem(key); // the storage event has not arrived yet
  await p.waiting[0]!.arrive();
  assert.deepEqual(p.memory.conversations(), []);
  assert.deepEqual(p.store.getState().conversations, []);
});

test("changes of another tab appear without losing an awaited answer", async () => {
  const p = page();
  void p.ask("Two tabs");
  const { id } = p.active()!;
  const other = page(p.memory);
  other.store.rename(id, "Renamed there");
  p.store.storageChanged({ key: PREFIX + id, newValue: p.memory.getItem(PREFIX + id) });
  await p.waiting[0]!.arrive();
  assert.equal(p.active()!.title, "Renamed there");
  assert.ok(p.active()!.entries[0]!.runs[0]!.tutor);
  other.store.storageChanged({ key: PREFIX + id, newValue: p.memory.getItem(PREFIX + id) });
  assert.ok(other.active()!.entries[0]!.runs[0]!.tutor);
  p.store.storageChanged({ key: SAVING_KEY, newValue: "off" });
  assert.equal(p.store.getState().saving, false);
  p.store.storageChanged({ key: null, newValue: null });
  assert.deepEqual(p.store.getState().conversations, []);
});

test("the last open conversation is opened again, or a new chat", async () => {
  const p = await answered("First");
  const first = p.active()!.id;
  p.store.open(null);
  void p.ask("Second");
  await p.waiting[1]!.arrive();
  p.store.open(first);
  assert.equal(page(p.memory).store.getState().activeId, first);
  p.store.open(null);
  assert.equal(page(p.memory).store.getState().activeId, null);
  p.memory.setItem(ACTIVE_KEY, "gone");
  assert.equal(page(p.memory).store.getState().activeId, null);
});

test("titles, search, days and exports", async () => {
  assert.equal(titleFrom("  Short\n one "), "Short one");
  const long = titleFrom("What do the altitude and the vertical speed tell me together at this moment?");
  assert.ok(long.length <= 61 && long.endsWith("…"));
  assert.equal(fileName("Pitch / roll?  ÄÖ"), "pitch-roll-äö");
  assert.equal(fileName("???"), "conversation");

  const conversation = (await answered()).active()!;
  const word = aerotutor.answer.split(" ")[4]!;
  assert.equal(search([conversation], word.toUpperCase()).length, 1);
  assert.equal(search([conversation], "trust the").length, 1);
  assert.equal(search([conversation], "no such text").length, 0);

  const now = new Date(2026, 2, 10, 0, 30).getTime(); // half an hour after midnight
  const at = (day: number, hour: number): Conversation => ({ ...conversation,
    id: `${day}`, updatedAt: new Date(2026, 2, day, hour).getTime() });
  assert.deepEqual(groupByDay([at(1, 9), at(3, 0), at(9, 23), at(10, 0)], now)
    .map((group) => [group.title, group.items.map((item) => item.id)]),
  [["Today", ["10"]], ["Yesterday", ["9"]], ["Previous 7 days", ["3"]], ["Older", ["1"]]]);

  const markdown = toMarkdown(conversation);
  for (const part of ["# Can I trust the heading?", "AeroTutor, E3, base model", aerotutor.answer,
    "98 s, Heading", aerotutor.sources[0].section, "Take care", "Not for real flight"]) {
    assert.ok(markdown.includes(part), part);
  }
  assert.deepEqual(JSON.parse(toJson([conversation], now)).conversations[0].entries[0].request,
    conversation.entries[0]!.request);
  console.log(`stored size of one answer: ${toStored(conversation)!.length} characters`);
});
