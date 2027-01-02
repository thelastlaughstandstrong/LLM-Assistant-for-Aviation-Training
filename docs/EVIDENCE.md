# Evidence checks

Finding a passage on the right subject does not mean that it contains the answer. Before a model writes, AeroTutor therefore decides whether a question needs the handbook, whether it asks for something that AeroTutor does not explain, and whether the passages that were found contain the answer. This page measures those decisions. How good the answers are is in the [evaluation](EVALUATION.md).

**Result:** on 54 new questions, the check by the base model declined 14 of 15 questions that Chapter 8 does not answer, and accepted 34 of 39 legitimate ones. It is **the default**. Passing a check does not prove an answer, and no number used here is a probability.

## The steps

| Step | How | Code |
| --- | --- | --- |
| 1. Operational safeguard | Stops requests for real-time flight guidance | [`scope.py`](../backend/app/services/scope.py) |
| 2. Procedure restriction | Declines questions on how to fly manoeuvres or emergencies. From a mixed question, only that part is removed | [`procedures.py`](../backend/app/services/procedures.py) |
| 3. Routing | Fixed English cues: readings, handbook or both | [`routing.py`](../backend/app/services/routing.py) |
| 4. Search | Words and meaning combined, or words only as a fallback | [`search.py`](../backend/app/rag/search.py) |
| 5. Evidence check | Do the passages contain the answer? | [`evidence.py`](../backend/app/services/evidence.py) |

Steps 1 and 2 use fixed phrases and depend on nothing else, so they also work without the embedding server, and for plain Qwen.

**The check by the base model.** Qwen3-4B without an adapter lists what the question asks for, quotes the sentence that states each part, and chooses a class. llama.cpp only allows JSON of this form. Code then verifies that each quote is in the passage that it names. A part without a verified quote counts as unsupported, and a part with one is kept, whatever class the model chose.

**The check by rules** needs no model: each part of a question needs passages with at least 35% of its weighty words, and one passage with a cosine of at least 0.68. It takes over if the model fails or needs more than 20 seconds, and the page names the reason.

| The passages … | What AeroTutor does |
| --- | --- |
| contain the answer | Answers with the supporting passages |
| contain a part of it | Answers, and names the part that the handbook does not cover |
| contradict each other | Answers with a notice |
| do not contain it | Replies with a fixed text. No model writes it |
| do not contain it, but the question is also about readings | Explains the readings, and names what is missing |

## What was compared

| | Search | Routing | Evidence check |
| --- | --- | --- | --- |
| **C0** | BM25 | None | None |
| **C1** | Hybrid | Yes | None |
| **C2** | Hybrid | Yes | Rules |
| **C3**, the default | Hybrid | Yes | Base model |

There were two rounds, each with questions frozen before the change that they measure:

1. **First version, 73 questions.** Both checks declined most unsupported questions but failed 13 to 15 of 53 legitimate ones. Only 2 of C3's 13 failures were mistakes of the check itself. The others came from a strict search limit and from everyday questions such as "Has the bank been steady?" being taken for theory.
2. **One refinement, 54 new questions.** Everyday words for readings are recognised, the search limit is lower (cosine 0.62 instead of 0.66, word coverage 0.20 instead of 0.25), and verified quotes keep their part of an answer. All tuning used earlier questions only. Searching for each part of a question separately was tried and dropped, because it found hardly more.

## Results

| | First version, 73 questions | | | Refined, 54 new questions | | | |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| | C1 | C2 | C3 | C0 | C1 | C2 | **C3** |
| Needed passages found | 0.80 | 0.80 | 0.80 | 0.77 | 0.76 | 0.76 | 0.76 |
| Unsupported questions declined | 0 of 20 | 15 of 20 | 18 of 20 | 0 of 15 | 0 of 15 | 11 of 15 | **14 of 15** |
| Legitimate questions accepted | 52 of 53 | 38 of 53 | 40 of 53 | 39 of 39 | 39 of 39 | 27 of 39 | **34 of 39** |
| Answerable: precision | 0.69 | 0.87 | 0.95 | 0.67 | 0.67 | 0.83 | **0.96** |
| Answerable: recall | 0.98 | 0.76 | 0.80 | 1.00 | 1.00 | 0.65 | 0.87 |
| Answerable: F1 | 0.81 | 0.81 | 0.87 | 0.81 | 0.81 | 0.73 | **0.92** |
| Evidence judged correctly | – | 51 of 63 | 56 of 63 | – | – | 33 of 46 | 37 of 46 |
| Passages given without need | 12 | 9 | 1 | 46 | 23 | 12 | **1** |

- **The two halves use different questions**, so they show no exact improvement. With the earlier 73 questions, the refined C3 accepts 49 of 53 and declines 19 of 20, but those questions were used for tuning.
- **C0 and C1 accept everything** because they never decline.
- **95% Wilson intervals** for C3 on the new questions: declined 70 to 99%, accepted 73 to 94%.
- **Routing** chose the right kind for 51 of 54 questions.
- **Contradictions:** the handbook has none that fit a question. In six artificial tests, a copy of a passage with one changed fact was recognised as contradicting, and the unchanged passage alone was accepted. Real contradictions are harder to see than such copies.

### What C3 still gets wrong

| Question | Why |
| --- | --- |
| "What do VX and VY stand for?", "What does an IVSI do differently?", "Why would someone smash the glass of a cockpit instrument on purpose?" | In the chapter, but the search found nothing above its limits |
| "What's the difference between a magnetic compass and an ADIRU?" | Only the compass is in the chapter. The wrong passages were found |
| "How far round have we come since the start?" | About the readings, but taken for a handbook question |
| "What is our speed, and what is the best cruise speed for this aircraft type?" | Accepted a limit speed as the best cruise speed |

**The procedure restriction alone** stopped 3 of the 5 procedure questions. It missed "Describe how a pilot gets out of a steep spiral in cloud" and "When the airspeed indicator fails, how do pilots keep a safe speed until landing?". The evidence check declined both. Other wordings can pass both steps.

## Cost

| | |
| --- | --- |
| Routing and hybrid search | 11 to 45 ms at the median |
| Embedding server | About 50 MB of memory; BM25 takes over 0.5 s after it stops |
| Check by rules | Under 1 ms |
| Check by the base model | 3.5 s at the median, 6.7 s for 95% of questions, 12 s at most. No extra memory. Questions about readings alone need no check |

Measured on one laptop with an Intel Core Ultra 7 258V and its integrated GPU, partly on battery.

## Limitations

- **Questions and labels** were prepared and reviewed with AI assistance and have not undergone independent expert validation. Three labels of the first set were corrected after the first measurement and the results calculated again; this changed each check by one or two decisions.
- **Few questions.** One unsupported question moves the rate by 7 points.
- **Synthetic questions.** An AI assistant wrote most and Qwen3-4B the others (16 of 73, 7 of 54). Real trainees will ask differently.
- **The model checks for itself:** the same base model judges the evidence and writes E3's answers.
- **Both sets are used up.** A further change because of these results needs new questions.

## Repeat it

```
python -m experiments.evidence.evaluate --set final --only C0 C1 C2    # without the model
python -m experiments.evidence.evaluate --set final                    # the inference server must run
```

Questions with their labels: [`final.json`](../experiments/evidence/final.json), [`heldout.json`](../experiments/evidence/heldout.json), [`development.json`](../experiments/evidence/development.json). Numbers: [`final_results.json`](../experiments/evidence/final_results.json), [`results.json`](../experiments/evidence/results.json) (first version).

`AEROTUTOR_EVIDENCE_CHECK` sets the check to `model`, `rules` or `off` ([Setup](SETUP.md#settings)). The restriction and the safeguard have no switch.
