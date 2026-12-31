import { fileName, toJson, toMarkdown, type Conversation } from "./conversations.ts";

function download(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000); // the browser may still be reading it
}

export const downloadMarkdown = (conversation: Conversation) =>
  download(`${fileName(conversation.title)}.md`, "text/markdown", toMarkdown(conversation));

export const downloadJson = (conversations: Conversation[]) =>
  download(`aerotutor-chats-${new Date().toISOString().slice(0, 10)}.json`, "application/json",
    toJson(conversations, Date.now()));
