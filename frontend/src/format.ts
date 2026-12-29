// Turns values from the server into text. Nothing is calculated here.

import type { ChangeView, SpanView, StateView, VariableInfo } from "./types.ts";

export function formatNumber(value: number, decimals: number): string {
  const rounded = Number(value.toFixed(decimals)) + 0; // no "-0"
  return rounded.toFixed(decimals).replace("-", "\u2212");
}

export function signed(value: number, decimals: number): string {
  const text = formatNumber(value, decimals);
  return Number(value.toFixed(decimals)) > 0 ? `+${text}` : text;
}

const seconds = (value: number) => `${Number(value.toFixed(1))} s`;

export function moment(view: StateView): string {
  return view.current.time_s === null
    ? `Observation ${view.position}`
    : seconds(view.current.time_s);
}

export function spanLabel(span: SpanView): string {
  return span.elapsed_s === null
    ? `${span.end_index - span.start_index} obs.`
    : seconds(span.elapsed_s);
}

function side(variable: VariableInfo, value: number): string {
  if (Number(value.toFixed(variable.decimals)) === 0) return "";
  if (variable.key === "pitch_deg") return value > 0 ? " nose up" : " nose down";
  if (variable.key === "roll_deg") return value > 0 ? " right" : " left";
  return "";
}

/** A reading as a number and the words after it, such as "1.9" and "deg nose up". */
export function describeReading(variable: VariableInfo, value: number): [string, string] {
  const unit = `${variable.unit}${side(variable, value)}`;
  switch (variable.key) {
    case "heading_deg":
      return [String(Math.round(value) % 360).padStart(3, "0"), unit];
    case "vertical_speed_fpm":
      return [signed(value, 0), unit];
    case "pitch_deg":
    case "roll_deg":
      return [formatNumber(Math.abs(value), variable.decimals), unit];
    default:
      return [formatNumber(value, variable.decimals), unit];
  }
}

export function describeChange(variable: VariableInfo, change: ChangeView): string {
  const { difference, direction } = change;
  if (difference === null) return "–";
  if (variable.key === "heading_deg") {
    const turned = Math.abs(Math.round(difference));
    return turned === 0 ? "0" : `${turned} ${direction ?? ""}`.trim();
  }
  if (variable.key === "roll_deg") {
    return formatNumber(Math.abs(difference), variable.decimals) + side(variable, difference);
  }
  return signed(difference, variable.decimals);
}

/** Splits an answer at its citations, so that "[P1, P2]" becomes two labels. */
export function splitCitations(answer: string): { text?: string; label?: string }[] {
  const parts: { text?: string; label?: string }[] = [];
  let end = 0;
  for (const match of answer.matchAll(/\[(P\d+(?:\s*[,;]\s*P\d+)*)\]/gi)) {
    if (match.index > end) parts.push({ text: answer.slice(end, match.index) });
    for (const label of match[1]!.split(/[,;]/)) parts.push({ label: label.trim().toUpperCase() });
    end = match.index + match[0].length;
  }
  if (end < answer.length) parts.push({ text: answer.slice(end) });
  return parts;
}
