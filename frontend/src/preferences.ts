// Appearance preferences: allowed values, storage and the attributes on <html>.
// No React here, so that the tests can run in Node.js.

/** Every setting with its allowed values. Anything else in storage is ignored. */
export const ALLOWED = {
  theme: ["dark", "light", "system"],
  palette: ["standard", "colourblind"],
  contrast: ["standard", "high"],
  motion: ["standard", "reduced", "off"],
  fontSize: ["small", "default", "large"],
  background: ["photo", "illustrated"],
} as const;

type Allowed = typeof ALLOWED;
export type Setting = keyof Allowed;
export type Preferences = { [Key in Setting]: Allowed[Key][number] };

export const DEFAULTS: Preferences = {
  theme: "dark",
  palette: "standard",
  contrast: "standard",
  motion: "standard",
  fontSize: "default",
  background: "photo", // if the file exists
};

/** Used only for appearance. Chat history must use its own key.
    The script in index.html repeats this key, the defaults and the rules of `resolve`,
    because it runs before this file is loaded. preferences.test.ts compares the two. */
export const STORAGE_KEY = "aerotutor.preferences.v1";

/** What the operating system asks for. */
export interface SystemSettings {
  dark: boolean;
  reducedMotion: boolean;
}

/** The values of the data attributes. "system" is already replaced by dark or light. */
export type Appearance = Omit<Preferences, "theme" | "background"> & { theme: "dark" | "light" };

/** Each setting is checked by itself, so one bad value does not lose the others. */
export function parsePreferences(text: string | null): Preferences {
  let saved: unknown = null;
  try {
    saved = JSON.parse(text ?? "null");
  } catch {
    // Not JSON: use the defaults.
  }
  if (typeof saved !== "object" || saved === null) return DEFAULTS;
  const values = saved as Record<string, unknown>;
  const pick = <Key extends Setting>(key: Key) =>
    ((ALLOWED[key] as readonly unknown[]).includes(values[key])
      ? values[key] : DEFAULTS[key]) as Preferences[Key];
  return {
    theme: pick("theme"),
    palette: pick("palette"),
    contrast: pick("contrast"),
    motion: pick("motion"),
    fontSize: pick("fontSize"),
    background: pick("background"),
  };
}

export function resolve(preferences: Preferences, system: SystemSettings): Appearance {
  const { theme, motion, background: _, ...others } = preferences;
  return {
    ...others,
    theme: theme === "system" ? (system.dark ? "dark" : "light") : theme,
    // The system can ask for less motion than was chosen here, never for more.
    motion: motion === "standard" && system.reducedMotion ? "reduced" : motion,
  };
}

/** Without the optional photograph, the illustrated sky is used. The choice stays stored. */
export const resolveBackground = (preferences: Preferences, hasPhoto: boolean) =>
  hasPhoto ? preferences.background : "illustrated";

/** A browser can block storage. The page then works with the defaults.
    Storage is passed as a function, because even reading `localStorage` can throw. */
export function loadPreferences(storage: () => Pick<Storage, "getItem">): Preferences {
  try {
    return parsePreferences(storage().getItem(STORAGE_KEY));
  } catch {
    return DEFAULTS;
  }
}

/** False if the choice could not be saved. It still applies until the page is closed. */
export function savePreferences(
  storage: () => Pick<Storage, "setItem">, preferences: Preferences,
): boolean {
  try {
    storage().setItem(STORAGE_KEY, JSON.stringify(preferences));
    return true;
  } catch {
    return false;
  }
}
