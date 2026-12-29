import recorded from "./recorded.json";
import type { AskResponse, ChatResponse } from "./types.ts";

interface Example {
  scenario_title: string;
  question: string;
  vanilla: ChatResponse;
  aerotutor: AskResponse;
}

/** Real answers saved by scripts/record_examples.py. They show without a running model. */
export const { recorded_on: recordedOn, examples } =
  recorded as unknown as { recorded_on: string; examples: Example[] };
