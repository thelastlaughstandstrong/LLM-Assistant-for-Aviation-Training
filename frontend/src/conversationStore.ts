// Keeps the conversations, saves them and asks for answers. Independent of React, so that the
// tests can decide when an answer arrives.
//
// Each conversation has its own key. Two tabs therefore never overwrite each other's list, and
// an answer that arrives late can only change a conversation that still exists.

import {
  TITLE_LENGTH, fromStored, runKey, titleFrom, toStored,
  type Answerer, type Conversation, type Entry, type Run,
} from "./conversations.ts";

export const PREFIX = "aerotutor.conversations.v1.";
export const SAVING_KEY = "aerotutor.chat-saving.v1";
export const ACTIVE_KEY = "aerotutor.active-chat.v1";

export interface ChatState {
  conversations: Conversation[];
  activeId: string | null; // null: a new chat without a question
  saving: boolean;
  waiting: { conversationId: string; entryId: string } | null; // the model answers one at a time
  progress: string; // for screen readers
  problem: "full" | "blocked" | null; // the last attempt to save failed
  unreadable: number; // damaged conversations, left in storage until all are cleared
}

interface Options {
  /** A function, because even reading `localStorage` can throw. */
  storage: () => Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;
  /** Returns a result or an error, and never throws. */
  answer: (request: Entry["request"], answerer: Answerer) => Promise<Omit<Run, "answerer">>;
  now?: () => number;
}

export type ConversationStore = ReturnType<typeof createStore>;

export function createStore({ storage, answer, now = Date.now }: Options) {
  const listeners = new Set<() => void>();
  const stored = new Set<string>(); // ids that this tab knows to be in storage
  const unsaved = new Set<string>(); // ids with changes that are not in storage
  let state: ChatState = load();

  function set(change: Partial<ChatState>) {
    state = { ...state, ...change };
    for (const listener of listeners) listener();
  }
  const find = (id: string | null) => state.conversations.find((item) => item.id === id);
  const newId = () => now().toString(36) + Math.random().toString(36).slice(2, 10);

  function keys(): string[] {
    const area = storage();
    return Array.from({ length: area.length }, (_, place) => area.key(place))
      .filter((key) => key !== null).filter((key) => key.startsWith(PREFIX));
  }

  function load(): ChatState {
    const empty: ChatState = { conversations: [], activeId: null, saving: true, waiting: null,
      progress: "", problem: null, unreadable: 0 };
    try {
      const found = keys().map((key) => {
        const item = fromStored(storage().getItem(key) ?? "");
        return item?.id === key.slice(PREFIX.length) ? item : null;
      });
      const conversations = found.filter((item) => item !== null);
      for (const { id } of conversations) stored.add(id);
      const active = storage().getItem(ACTIVE_KEY);
      return { ...empty, conversations,
        activeId: conversations.some((item) => item.id === active) ? active : null,
        saving: storage().getItem(SAVING_KEY) !== "off",
        unreadable: found.length - conversations.length };
    } catch {
      return { ...empty, problem: "blocked" };
    }
  }

  // --- Saving ---

  /** Remove from the page only. */
  function forget(ids: string[]) {
    for (const id of ids) {
      stored.delete(id);
      unsaved.delete(id);
    }
    set({ conversations: state.conversations.filter((item) => !ids.includes(item.id)),
      activeId: state.activeId !== null && ids.includes(state.activeId) ? null : state.activeId });
  }

  function rememberActive() {
    try {
      const id = state.activeId;
      if (id !== null && stored.has(id)) storage().setItem(ACTIVE_KEY, id);
      else storage().removeItem(ACTIVE_KEY);
    } catch {
      // Only the choice of the open conversation is lost.
    }
  }

  function save(id: string, evenIfOff = false) {
    const conversation = find(id);
    const text = conversation ? toStored(conversation) : null;
    if (text === null) return;
    unsaved.add(id);
    if (!state.saving && !evenIfOff) return;
    try {
      if (stored.has(id) && storage().getItem(PREFIX + id) === null) {
        forget([id]); // deleted in another tab: do not bring it back
        return;
      }
      storage().setItem(PREFIX + id, text);
      stored.add(id);
      unsaved.delete(id);
      set({ problem: null }); // also shows the new number of saved conversations
      if (id === state.activeId) rememberActive();
    } catch (error) {
      // setItem changes nothing when it fails, so an earlier saved version is still there.
      set({ problem: /quota/i.test((error as Error).name) ? "full" : "blocked" });
    }
  }
  const saveRest = () => [...unsaved].forEach((id) => save(id));

  function replace(id: string, update: (old: Conversation) => Conversation) {
    set({ conversations: state.conversations.map((item) => (item.id === id ? update(item) : item)) });
  }

  // --- Questions ---

  const entryOf = (conversationId: string, entryId: string) =>
    find(conversationId)?.entries.find((entry) => entry.id === entryId);

  /** Changes an existing question only. After a deletion this does nothing. */
  function changeRuns(conversationId: string, entryId: string, update: (runs: Run[]) => Run[]) {
    if (!entryOf(conversationId, entryId)) return;
    replace(conversationId, (old) => ({ ...old, entries: old.entries.map((entry) =>
      (entry.id === entryId ? { ...entry, runs: update(entry.runs) } : entry)) }));
  }

  /** The local model answers one question at a time, so the answers are asked for in turn. */
  async function send(conversationId: string, entryId: string, answerers: Answerer[]) {
    const wanted = answerers.map(runKey);
    const temporary = !state.saving || undefined;
    // A repeated answer replaces the failed one.
    changeRuns(conversationId, entryId, (runs) => [
      ...runs.filter((run) => !wanted.includes(runKey(run.answerer))),
      ...answerers.map((answerer) => ({ answerer, temporary }))]);
    set({ waiting: { conversationId, entryId }, progress: "The model is answering." });
    save(conversationId); // the question survives, even if the page closes now
    let answered = 0;
    for (const answerer of answerers) {
      const entry = entryOf(conversationId, entryId);
      if (!entry) break; // deleted while waiting: do not ask the next model
      const put = (run: Omit<Run, "answerer">) => changeRuns(conversationId, entryId, (runs) =>
        runs.map((old) => (runKey(old.answerer) === runKey(answerer)
          ? { answerer, temporary, ...run } : old)));
      put({ running: true });
      const result = await answer(entry.request, answerer);
      put(result);
      save(conversationId);
      if (!result.error) answered += 1;
    }
    set({ waiting: null, progress: !entryOf(conversationId, entryId) ? ""
      : answered < answerers.length
        ? "The question was not fully answered. See the message below it."
        : conversationId === state.activeId ? "The answer is ready."
          : "The answer is ready in another conversation." });
    return answered > 0;
  }

  return {
    getState: () => state,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },

    /** Ask in the open conversation, or start one. True if at least one answer came. */
    async ask(request: Entry["request"], askedAt: string, answerers: Answerer[]) {
      if (state.waiting) return false;
      const at = now();
      const entry: Entry = { id: newId(), at, request, askedAt, runs: [],
        ...(!state.saving && { temporary: true }) };
      const open = find(state.activeId);
      const id = open?.id ?? newId();
      if (open) {
        replace(id, (old) => ({ ...old, updatedAt: at, entries: [...old.entries, entry] }));
      } else {
        set({ activeId: id, conversations: [...state.conversations, { id, createdAt: at,
          updatedAt: at, title: titleFrom(request.question), entries: [entry] }] });
      }
      return send(id, entry.id, answerers);
    },

    /** Ask for more answers to an earlier question. */
    async askAgain(conversationId: string, entryId: string, answerers: Answerer[]) {
      return state.waiting ? false : send(conversationId, entryId, answerers);
    },

    /** Null starts a new chat. It is saved with its first question. */
    open(id: string | null) {
      set({ activeId: find(id) ? id : null });
      rememberActive();
    },

    rename(id: string, title: string) {
      const text = title.trim().replace(/\s+/g, " ").slice(0, TITLE_LENGTH);
      if (!text || !find(id)) return;
      replace(id, (old) => ({ ...old, title: text }));
      save(id, stored.has(id)); // renaming a saved conversation works while saving is off
    },

    remove(id: string) {
      try {
        storage().removeItem(PREFIX + id);
      } catch {
        set({ problem: "blocked" });
      }
      forget([id]);
      rememberActive();
      saveRest(); // there may be room now
    },

    /** All conversations, also damaged ones. Preferences have other keys and stay. */
    clear() {
      try {
        for (const key of keys()) storage().removeItem(key);
        set({ unreadable: 0 });
      } catch {
        set({ problem: "blocked" });
      }
      forget(state.conversations.map((item) => item.id));
      rememberActive();
    },

    /** Turning it off deletes nothing. What is asked meanwhile is never stored. */
    setSaving(saving: boolean) {
      set({ saving });
      try {
        storage().setItem(SAVING_KEY, saving ? "on" : "off");
      } catch {
        set({ problem: "blocked" });
      }
      if (saving) saveRest();
    },

    /** False for a conversation that exists only on this page. */
    isStored: (id: string) => stored.has(id),

    /** Another tab changed the storage. */
    storageChanged({ key, newValue }: Pick<StorageEvent, "key" | "newValue">) {
      if (key === null) return forget([...stored]); // the browser's data was cleared
      if (key === SAVING_KEY) return set({ saving: newValue !== "off" });
      if (!key.startsWith(PREFIX)) return;
      const id = key.slice(PREFIX.length);
      if (newValue === null) return forget([id]);
      const incoming = fromStored(newValue);
      if (!incoming || incoming.id !== id) return;
      stored.add(id);
      const mine = find(id);
      if (!mine) return set({ conversations: [...state.conversations, incoming] });
      replace(id, () => merge(incoming, mine));
    },
  };
}

/** The other tab's version, plus what only this tab has: temporary parts and awaited answers. */
function merge(incoming: Conversation, mine: Conversation): Conversation {
  const entries = incoming.entries.map((entry) => {
    const local = mine.entries.find((item) => item.id === entry.id)?.runs
      .filter((run) => run.temporary || (!run.vanilla && !run.tutor && !run.error)) ?? [];
    const keep = local.map((run) => runKey(run.answerer));
    return { ...entry,
      runs: [...entry.runs.filter((run) => !keep.includes(runKey(run.answerer))), ...local] };
  });
  return { ...incoming, entries: [...entries, ...mine.entries.filter((entry) => entry.temporary)] };
}
