import type { ReactNode } from "react";

/** Original line icons on a 24 × 24 grid. They take the colour of the text beside them. */
const SHAPES = {
  settings: <><path d="M4 7h9M19 7h1M4 17h1M11 17h9" /><circle cx="16" cy="7" r="3" /><circle cx="8" cy="17" r="3" /></>,
  history: <><path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4h4" /><path d="M12 8v4.5l3 1.8" /></>,
  add: <path d="M12 5v14M5 12h14" />,
  export: <path d="M12 4v10M8 10.5l4 4 4-4M5 19h14" />,
  rename: <path d="M5 19l1-4L16 5l3 3L9 18zM14 7l3 3" />,
  remove: <path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12M10.5 10.5v5M13.5 10.5v5" />,
  user: <><circle cx="12" cy="8.5" r="3.5" /><path d="M5 19.5c.8-3.6 3.4-5.5 7-5.5s6.2 1.9 7 5.5" /></>,
  waypoint: <><path d="M12 4l7 8-7 8-7-8z" /><circle cx="12" cy="12" r="1.5" /></>,
  evidence: <path d="M12 7c-2-1.5-4.5-2-8-2v13c3.5 0 6 .5 8 2 2-1.5 4.5-2 8-2V5c-3.5 0-6 .5-8 2zM12 7v13" />,
  model: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9.5 3v3M14.5 3v3M9.5 18v3M14.5 18v3M3 9.5h3M3 14.5h3M18 9.5h3M18 14.5h3" /></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof SHAPES;

/** Decorative: the control or text beside it must carry the meaning. */
export function Icon({ name }: { name: IconName }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{SHAPES[name]}</svg>;
}
