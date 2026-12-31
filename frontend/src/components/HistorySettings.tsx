import { useState } from "react";

import { downloadJson } from "../download.ts";
import type { Chats } from "../useConversations.ts";
import { Confirm } from "./Confirm.tsx";
import { ConversationList } from "./ConversationList.tsx";
import { newChat } from "./HistoryPanel.tsx";
import { Icon } from "./Icons.tsx";
import { focusPanel } from "./Panel.tsx";

/** What to do if a conversation cannot be saved. Also shown above the question box. */
export function SavingProblem({ problem }: { problem: Chats["state"]["problem"] }) {
  if (!problem) return null;
  return (
    <p className="caution" role="status">
      {problem === "full"
        ? "The browser’s storage is full, so the newest messages are not saved. Export or delete "
          + "older conversations."
        : "The browser does not allow saving, so this conversation is lost when the page closes."}
    </p>
  );
}

export function HistorySettings({ chats, onClose }: { chats: Chats; onClose: () => void }) {
  const { state, store } = chats;
  const [clearing, setClearing] = useState(false);
  const count = state.conversations.filter((item) => store.isStored(item.id)).length;
  const nothing = state.conversations.length === 0;
  return (
    <div className="history-settings">
      <label className="switch">
        <input type="checkbox" checked={state.saving}
          onChange={(event) => store.setSaving(event.target.checked)} />
        Save chat history
      </label>
      <p className="small">
        {state.saving
          ? "Conversations are stored in this browser and open again after a restart."
          : "New questions and answers stay on this page only, and are lost when it closes or "
            + "reloads. Conversations saved earlier are kept until you delete them."}
      </p>
      <SavingProblem problem={state.problem} />
      <p id="stored-count">
        <strong>{count}</strong> stored {count === 1 ? "conversation" : "conversations"}
      </p>
      {state.unreadable > 0 && (
        <p className="caution">
          {state.unreadable} more could not be read. “Clear all” removes them too.
        </p>
      )}
      <div className="actions">
        <button type="button" className="with-icon"
          onClick={() => { onClose(); newChat(chats); }}>
          <Icon name="add" /> New chat
        </button>
        <button type="button" className="with-icon" disabled={nothing}
          onClick={() => downloadJson(state.conversations)}>
          <Icon name="export" /> Export all (JSON)
        </button>
        <button type="button" className="with-icon" disabled={nothing && state.unreadable === 0}
          onClick={() => setClearing(true)}>
          <Icon name="remove" /> Clear all
        </button>
      </div>
      {clearing && (
        <Confirm question="Delete all conversations? This cannot be undone. Your settings stay."
          action="Delete all" onNo={() => { setClearing(false); focusPanel(); }}
          onYes={() => { store.clear(); setClearing(false); focusPanel(); }} />
      )}
      <ConversationList chats={chats} onOpen={onClose} />
    </div>
  );
}
