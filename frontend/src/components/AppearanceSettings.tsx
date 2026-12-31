import { useRef, type ToggleEvent } from "react";

import type { Preferences, Setting } from "../preferences.ts";
import { usePreferences } from "../usePreferences.ts";

/** The settings in the order of the panel. The first text is the value that is stored. */
const GROUPS: { [Key in Setting]: { title: string; options: [Preferences[Key], string][] } } = {
  theme: {
    title: "Theme",
    options: [["dark", "Night Flight (Dark)"], ["light", "Day Flight (Light)"],
      ["system", "System Default"]],
  },
  palette: {
    title: "Colour accessibility",
    options: [["standard", "Standard"], ["colourblind", "Colourblind-friendly"]],
  },
  contrast: {
    title: "Contrast",
    options: [["standard", "Standard"], ["high", "High contrast"]],
  },
  motion: {
    title: "Motion",
    options: [["standard", "Standard"], ["reduced", "Reduced"], ["off", "Off"]],
  },
  fontSize: {
    title: "Font size",
    options: [["small", "Small"], ["default", "Default"], ["large", "Large"]],
  },
};

/** A button with a panel. The browser's popover closes on Escape or a click outside, and
    returns the focus to the button. It is not modal: replay and chat keep working. */
export function AppearanceSettings() {
  const { preferences, update, reset, saved, reducedMotion } = usePreferences();
  const panel = useRef<HTMLDivElement>(null);

  function toggled(event: ToggleEvent<HTMLDivElement>) {
    if (event.newState === "open") panel.current?.querySelector<HTMLElement>(":checked")?.focus();
  }

  return (
    <>
      <button id="appearance-button" type="button" aria-label="Appearance settings"
        title="Appearance settings" aria-haspopup="dialog" popoverTarget="appearance">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 7h9M19 7h1M4 17h1M11 17h9" />
          <circle cx="16" cy="7" r="3" />
          <circle cx="8" cy="17" r="3" />
        </svg>
      </button>
      <div id="appearance" ref={panel} popover="auto" role="dialog"
        aria-labelledby="appearance-title" onToggle={toggled}>
        <div className="appearance-head">
          <h2 id="appearance-title">Appearance</h2>
          <button type="button" popoverTarget="appearance" popoverTargetAction="hide">Close</button>
        </div>
        {(Object.keys(GROUPS) as Setting[]).map((setting) => (
          <fieldset key={setting}>
            <legend>{GROUPS[setting].title}</legend>
            <div className="choices">
              {GROUPS[setting].options.map(([value, label]) => (
                <label key={value}>
                  <input type="radio" name={`appearance-${setting}`} value={value}
                    checked={preferences[setting] === value}
                    onChange={() => update({ [setting]: value })} />
                  {label}
                </label>
              ))}
            </div>
            {setting === "motion" && reducedMotion && preferences.motion === "standard" && (
              <p className="small">Your system asks for reduced motion, so Reduced is used.</p>
            )}
          </fieldset>
        ))}
        {!saved && (
          <p className="caution" role="status">
            The browser did not save this choice. It applies until the page is closed.
          </p>
        )}
        <button type="button" className="reset" onClick={reset}>Reset to defaults</button>
      </div>
    </>
  );
}
