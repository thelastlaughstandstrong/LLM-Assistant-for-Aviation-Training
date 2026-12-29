import { useCallback, useEffect, useRef, useState } from "react";

import { getState, messageOf } from "./api.ts";
import type { StateView } from "./types.ts";

/** Moves through one scenario. The server calculates the state of every position. */
export function useReplay(scenarioId: string, speed: number, start = 0) {
  const [view, setView] = useState<StateView | null>(null);
  const [requested, setRequested] = useState<number | null>(null); // not answered yet
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const running = useRef<AbortController | null>(null);

  const goTo = useCallback(async (position: number) => {
    running.current?.abort(); // only the newest request may change the page
    const controller = new AbortController();
    running.current = controller;
    setRequested(position);
    try {
      const next = await getState(scenarioId, position, controller.signal);
      setView(next);
      setError(null);
      if (next.position >= next.last_position) setPlaying(false);
    } catch (problem) {
      if (controller.signal.aborted) return;
      setPlaying(false);
      setError(messageOf(problem));
    }
    if (running.current === controller) setRequested(null);
  }, [scenarioId]);

  // Load the start position. The component is created again for each scenario.
  useEffect(() => {
    void goTo(start);
    return () => running.current?.abort();
  }, [goTo, start]);

  // While playing, each new state schedules the next one.
  useEffect(() => {
    if (!playing || !view || view.position >= view.last_position) return;
    // Without recorded times, one observation per second is only a display choice.
    const wait = ((view.seconds_to_next ?? 1) * 1000) / speed;
    const timer = setTimeout(() => void goTo(view.position + 1), wait);
    return () => clearTimeout(timer);
  }, [playing, view, speed, goTo]);

  const position = requested ?? view?.position ?? 0;

  function moveTo(target: number) {
    setPlaying(false);
    void goTo(target);
  }

  function togglePlay() {
    if (!playing && view && view.position >= view.last_position) void goTo(0);
    setPlaying(!playing);
  }

  return { view, position, playing, error, moveTo, togglePlay };
}
