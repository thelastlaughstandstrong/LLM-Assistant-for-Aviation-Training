import type { Preferences, Setting } from "../preferences.ts";
import type { usePreferences } from "../usePreferences.ts";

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

/** Theme, accessibility, motion and font size. The values live in usePreferences. */
export function DisplaySettings(
  { preferences, update, reset, saved, reducedMotion }: ReturnType<typeof usePreferences>,
) {
  return (
    <>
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
      <button type="button" className="wide" onClick={reset}>Reset display preferences</button>
    </>
  );
}
