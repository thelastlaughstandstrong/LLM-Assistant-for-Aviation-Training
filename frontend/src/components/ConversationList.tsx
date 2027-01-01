import { useRef, useState, type FormEvent } from "react";

import { TITLE_LENGTH, groupByDay, search, type Conversation } from "../conversations.ts";
import { downloadMarkdown } from "../download.ts";
import type { Chats } from "../useConversations.ts";
import { Confirm } from "./Confirm.tsx";
import { Icon } from "./Icons.tsx";
import { focusPanel } from "./Panel.tsx";

const time = (at: number) => new Date(at).toLocaleString(undefined,
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Earlier conversations with search. Used in the history panel and in the settings. */
export function ConversationList({ chats: { state, store }, onOpen }: {
  chats: Chats; onOpen: () => void;
}) {
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState<{ id: string; mode: "rename" | "remove" } | null>(null);
  const searchBox = useRef<HTMLInputElement>(null);
  if (state.conversations.length === 0) return <p className="small">No conversations yet.</p>;
  const found = search(state.conversations, query);

  function done() {
    setEditing(null);
    // The button that had the focus is gone. With the last conversation, the search goes too.
    if (store.getState().conversations.length > 0) searchBox.current?.focus();
    else focusPanel();
  }

  function rename(event: FormEvent<HTMLFormElement>, id: string) {
    event.preventDefault();
    store.rename(id, String(new FormData(event.currentTarget).get("title")));
    done();
  }

  function row(item: Conversation) {
    const { id, title } = item;
    const mode = editing?.id === id ? editing.mode : null;
    if (mode === "remove") {
      return <Confirm question={`Delete “${title}”? This cannot be undone.`} action="Delete"
        onNo={done} onYes={() => { store.remove(id); done(); }} />;
    }
    if (mode === "rename") {
      return (
        <form className="rename" onSubmit={(event) => rename(event, id)}>
          <input name="title" aria-label="Conversation name" defaultValue={title} autoFocus
            required maxLength={TITLE_LENGTH} onFocus={(event) => event.target.select()} />
          <button type="submit" className="primary">Save</button>
          <button type="button" onClick={done}>Cancel</button>
        </form>
      );
    }
    const questions = item.entries.length;
    return (
      <>
        <button type="button" className="open" aria-current={id === state.activeId || undefined}
          onClick={() => { store.open(id); onOpen(); }}>
          <span className="title">{title}</span>
          <span className="small">
            {time(item.updatedAt)}, {questions} {questions === 1 ? "question" : "questions"}
            {state.waiting?.conversationId === id && ", waiting for an answer"}
            {!store.isStored(id) && ", not saved"}
          </span>
        </button>
        <button type="button" className="icon-button" title="Rename" aria-label={`Rename ${title}`}
          onClick={() => setEditing({ id, mode: "rename" })}><Icon name="rename" /></button>
        <button type="button" className="icon-button" title="Export as Markdown"
          aria-label={`Export ${title} as Markdown`}
          onClick={() => downloadMarkdown(item)}><Icon name="export" /></button>
        <button type="button" className="icon-button" title="Delete" aria-label={`Delete ${title}`}
          onClick={() => setEditing({ id, mode: "remove" })}><Icon name="remove" /></button>
      </>
    );
  }

  return (
    <div className="conversations">
      <input ref={searchBox} type="search" value={query} placeholder="Search titles and messages"
        aria-label="Search conversations" onChange={(event) => setQuery(event.target.value)} />
      <p className="sr-only" role="status">{query && `${found.length} found`}</p>
      {found.length === 0 && <p className="small">Nothing contains “{query}”.</p>}
      {groupByDay(found, Date.now()).map((group) => (
        <section key={group.title}>
          <h3>{group.title}</h3>
          <ul>{group.items.map((item) => <li key={item.id}>{row(item)}</li>)}</ul>
        </section>
      ))}
    </div>
  );
}
