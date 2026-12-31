/** Asks before something is deleted. The focus starts on the harmless button. */
export function Confirm({ question, action, onYes, onNo }: {
  question: string; action: string; onYes: () => void; onNo: () => void;
}) {
  return (
    <div className="confirm" role="alertdialog" aria-label={question}>
      <p>{question}</p>
      <button type="button" autoFocus onClick={onNo}>Cancel</button>
      <button type="button" className="danger" onClick={onYes}>{action}</button>
    </div>
  );
}
