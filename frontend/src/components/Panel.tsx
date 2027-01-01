import { useState, type ReactNode } from "react";

interface Props {
  id: string;
  title: string;
  onOpen: (panel: HTMLElement) => void; // place the focus
  children: ReactNode;
}

/** For when the control with the focus disappears: stay inside the open panel. */
export const focusPanel = () =>
  document.querySelector<HTMLElement>(".panel:popover-open .panel-head button")?.focus();

/** A panel above the page, opened by a button with popoverTarget={id}. The browser closes it on
    Escape or a click outside, and returns the focus. It is not modal: replay and chat keep
    working. The content exists only while the panel is open. */
export function Panel({ id, title, onOpen, children }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div id={id} className="panel" popover="auto" role="dialog" aria-labelledby={`${id}-title`}
      onBeforeToggle={(event) => event.newState === "open" && setOpen(true)}
      onToggle={(event) => {
        const panel = event.currentTarget;
        if (event.newState === "open") onOpen(panel);
        // The content stays until the panel has faded out, unless it was opened again.
        else void Promise.allSettled(panel.getAnimations().map((fade) => fade.finished))
          .then(() => panel.matches(":popover-open") || setOpen(false));
      }}>
      <div className="panel-head">
        <h2 id={`${id}-title`}>{title}</h2>
        <button type="button" popoverTarget={id} popoverTargetAction="hide">Close</button>
      </div>
      {open && children}
    </div>
  );
}
