import { useState } from "react";

import { examples, recordedOn } from "../examples.ts";
import { moment } from "../format.ts";
import type { VariableInfo } from "../types.ts";
import { AnswerCard } from "./AnswerCard.tsx";

/** Recorded comparisons. They need no running model. */
export function Examples({ variables, onShow }: {
  variables: VariableInfo[]; onShow: (scenarioId: string, position: number) => void;
}) {
  const [chosen, setChosen] = useState(0);
  const example = examples[chosen];
  if (!example) return null;
  const { vanilla, aerotutor } = example;
  const { snapshot } = aerotutor;
  return (
    <div className="examples">
      <p className="small">
        Saved, unedited answers from one run for each question. They are examples, not an
        evaluation.
      </p>
      <select aria-label="Recorded example" value={chosen}
        onChange={(event) => setChosen(Number(event.target.value))}>
        {examples.map((item, place) => (
          <option key={item.question} value={place}>{item.scenario_title}</option>
        ))}
      </select>
      <AnswerCard key={chosen} question={example.question} variables={variables}
        askedAt={`${moment(snapshot)}, ${example.scenario_title}`}
        origin={`Recorded on ${recordedOn}`}
        onShow={() => onShow(snapshot.scenario_id, snapshot.position)}
        runs={[{ answerer: { kind: "vanilla" }, vanilla },
          { answerer: { kind: "tutor", model: "E3", label: aerotutor.model_label },
            tutor: aerotutor }]} />
    </div>
  );
}
