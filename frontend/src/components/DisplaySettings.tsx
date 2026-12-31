import { cockpitPhoto } from "../photo.ts";
import { resolve, type Preferences, type Setting } from "../preferences.ts";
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
  background: {
    title: "Background",
    options: [["photo", "Cockpit photograph"], ["illustrated", "Illustrated sky"]],
  },
  fontSize: {
    title: "Font size",
    options: [["small", "Small"], ["default", "Default"], ["large", "Large"]],
  },
};

const MOTION: Record<Preferences["motion"], [string, string]> = {
  standard: ["Standard", "The sky, aircraft, lights and controls move."],
  reduced: ["Reduced", "Nothing drifts, floats or pulses. Short fades stay."],
  off: ["Off", "No animations or transitions. The replay and its instruments still update."],
};

/** Theme, accessibility, motion and font size. The values live in usePreferences. */
export function DisplaySettings(
  { preferences, update, reset, saved, reducedMotion }: ReturnType<typeof usePreferences>,
) {
  const { motion } = resolve(preferences, { dark: false, reducedMotion }); // what really applies
  const settings = (Object.keys(GROUPS) as Setting[])
    .filter((setting) => setting !== "background" || cockpitPhoto);
  return (
    <>
      {settings.map((setting) => (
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
          {setting === "motion" && (
            <p id="motion-in-effect" className="small">
              <strong>In effect: {MOTION[motion][0]}.</strong> {MOTION[motion][1]}
              {motion !== preferences.motion && " Your system asks for reduced motion, which "
                + "AeroTutor follows. In Windows this is Settings, Accessibility, Visual effects, "
                + "Animation effects."}
            </p>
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
