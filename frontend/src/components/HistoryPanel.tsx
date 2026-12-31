import type { Chats } from "../useConversations.ts";
import { ConversationList } from "./ConversationList.tsx";
import { Icon } from "./Icons.tsx";
import { Panel } from "./Panel.tsx";

/** Start a new chat and go to the question box. */
export function newChat({ store }: Chats) {
  store.open(null);
  document.getElementById("question")?.focus();
}

const close = () => document.getElementById("history")?.hidePopover();

/** The earlier conversations, in a drawer above the right side of the page. */
export function HistoryPanel({ chats }: { chats: Chats }) {
  return (
    <Panel id="history" title="History"
      onOpen={(panel) => panel.querySelector<HTMLElement>(".new-chat")?.focus()}>
      <button type="button" className="wide with-icon new-chat"
        onClick={() => { close(); newChat(chats); }}>
        <Icon name="add" /> New chat
      </button>
      <p className="small">
        Kept for you to read again. The model does not see earlier questions or answers.
      </p>
      <ConversationList chats={chats} onOpen={close} />
    </Panel>
  );
}
