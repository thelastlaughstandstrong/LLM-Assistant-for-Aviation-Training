import { useCallback, useEffect, useLayoutEffect, useState, useSyncExternalStore } from "react";

import { cockpitPhoto } from "./photo.ts";
import {
  DEFAULTS, STORAGE_KEY, loadPreferences, parsePreferences, resolve, resolveBackground,
  savePreferences, type Preferences,
} from "./preferences.ts";

const storage = () => window.localStorage;

/** True while the media query matches. Follows changes in the operating system. */
function useMediaQuery(query: string): boolean {
  const subscribe = useCallback((changed: () => void) => {
    const media = window.matchMedia(query);
    media.addEventListener("change", changed);
    return () => media.removeEventListener("change", changed);
  }, [query]);
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}

/** The saved preferences, kept in step with the data attributes on <html>. */
export function usePreferences() {
  const [preferences, setPreferences] = useState(() => loadPreferences(storage));
  const [saved, setSaved] = useState(true);
  const dark = useMediaQuery("(prefers-color-scheme: dark)");
  const reducedMotion = useMediaQuery("(prefers-reduced-motion: reduce)");

  // Before the browser draws, so that the first picture is already the chosen one.
  useLayoutEffect(() => {
    // dataset.fontSize becomes the attribute data-font-size, and so on.
    Object.assign(document.documentElement.dataset, resolve(preferences, { dark, reducedMotion }),
      { background: resolveBackground(preferences, cockpitPhoto !== undefined) });
  }, [preferences, dark, reducedMotion]);

  // Another tab changed the preferences. A null key means that all storage was cleared.
  useEffect(() => {
    const changed = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY || event.key === null) {
        setPreferences(parsePreferences(event.newValue));
      }
    };
    window.addEventListener("storage", changed);
    return () => window.removeEventListener("storage", changed);
  }, []);

  function update(change: Partial<Preferences>) {
    const next = { ...preferences, ...change };
    setPreferences(next);
    setSaved(savePreferences(storage, next));
  }

  return { preferences, update, reset: () => update(DEFAULTS), saved, reducedMotion };
}
