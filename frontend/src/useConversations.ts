import { useEffect, useState, useSyncExternalStore } from "react";

import { ApiError, askQuestion, askVanilla, messageOf } from "./api.ts";
import { createStore, type ChatState, type ConversationStore } from "./conversationStore.ts";
import type { Answerer, Entry, Run } from "./conversations.ts";

/** Questions that the server answers with a fixed text, without asking a model. */
const STOPPED = ["out_of_scope", "procedure_not_covered"];

/** Each request holds one question. Earlier questions and answers are never sent. */
async function answer(request: Entry["request"], answerer: Answerer): Promise<Omit<Run, "answerer">> {
  try {
    return answerer.kind === "vanilla"
      ? { vanilla: await askVanilla(request.question) }
      : { tutor: await askQuestion({ ...request, model: answerer.model }) };
  } catch (problem) {
    return { error: { message: messageOf(problem),
      stopped: problem instanceof ApiError && STOPPED.includes(problem.code ?? "") } };
  }
}

/** The conversations and the functions that change them. */
export interface Chats {
  state: ChatState;
  store: ConversationStore;
}

export function useConversations(): Chats {
  const [store] = useState(() => createStore({ storage: () => window.localStorage, answer }));
  const state = useSyncExternalStore(store.subscribe, store.getState);
  useEffect(() => {
    window.addEventListener("storage", store.storageChanged);
    return () => window.removeEventListener("storage", store.storageChanged);
  }, [store]);
  return { state, store };
}
