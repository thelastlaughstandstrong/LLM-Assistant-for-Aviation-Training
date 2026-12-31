/** Beside the text that says the model is answering. It does not show progress. */
export function RadarIndicator() {
  return (
    <svg className="icon radar decoration" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="10" /><circle cx="12" cy="12" r="5" />
      <g className="sweep"><path d="M12 12V2A10 10 0 0 1 20.7 7z" /><path d="M12 12V2" /></g>
    </svg>
  );
}
