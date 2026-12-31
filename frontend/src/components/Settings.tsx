import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import type { Chats } from "../useConversations.ts";
import { usePreferences } from "../usePreferences.ts";
import { AboutSettings } from "./AboutSettings.tsx";
import { DisplaySettings } from "./DisplaySettings.tsx";
import { HistorySettings } from "./HistorySettings.tsx";
import { Icon } from "./Icons.tsx";
import { Panel } from "./Panel.tsx";

/** The settings button with its panel, in sections. */
export function Settings({ chats }: { chats: Chats }) {
  const display = usePreferences(); // always active, because it also follows the system theme
  const [chosen, setChosen] = useState(0);
  const tabs = useRef<HTMLDivElement>(null);

  const sections: [string, () => ReactNode][] = [
    ["Display & Accessibility", () => <DisplaySettings {...display} />],
    ["Chat & History", () => <HistorySettings chats={chats}
      onClose={() => document.getElementById("settings")?.hidePopover()} />],
    ["About", () => <AboutSettings />],
  ];

  const focusTab = (place: number) =>
    tabs.current?.querySelectorAll<HTMLElement>("[role=tab]")[place]?.focus();

  /** The usual keys of tabs: arrows, Home and End. */
  function keyDown(event: KeyboardEvent) {
    const last = sections.length - 1;
    const next = event.key === "ArrowRight" ? (chosen === last ? 0 : chosen + 1)
      : event.key === "ArrowLeft" ? (chosen === 0 ? last : chosen - 1)
        : event.key === "Home" ? 0 : event.key === "End" ? last : null;
    if (next === null) return;
    event.preventDefault();
    setChosen(next);
    focusTab(next);
  }

  return (
    <>
      <button id="settings-button" type="button" className="icon-button" aria-label="Settings"
        title="Settings" aria-haspopup="dialog" popoverTarget="settings">
        <Icon name="settings" />
      </button>
      <Panel id="settings" title="Settings" onOpen={() => focusTab(chosen)}>
        <div ref={tabs} role="tablist" aria-label="Settings sections" onKeyDown={keyDown}>
          {sections.map(([title], place) => (
            <button key={title} id={`settings-tab-${place}`} type="button" role="tab"
              aria-selected={place === chosen} aria-controls="settings-section"
              tabIndex={place === chosen ? 0 : -1} onClick={() => setChosen(place)}>
              {title}
            </button>
          ))}
        </div>
        <div id="settings-section" role="tabpanel" aria-labelledby={`settings-tab-${chosen}`}>
          {sections[chosen]?.[1]()}
        </div>
      </Panel>
    </>
  );
}
