# Evaluation summary

Two evaluations answer two questions, with different test questions and different versions of AeroTutor. Their numbers must not be combined.

| | [1. The final application](#1-the-final-application) | [2. Fine-tuning](#2-fine-tuning-e3-e7-and-e8) (earlier) |
| --- | --- | --- |
| Question | Do search, evidence checks and restrictions improve the answers? | Does fine-tuning improve the model? |
| Application | Version 1.0 | Before routing, evidence checks and both safeguards |
| Test | 54 questions, 264 different answers | 24 cases, 72 answers |
| Main finding | With the evidence check, answers of E3 with an unsupported claim fell from 26 to 12 of 54 | Such answers fell from 10 to 7 of 24 with E8 (30% fewer), but E8 completed no more tasks |

Both were scored with AI assistance. **Evaluation questions, reference labels and scores were prepared and reviewed with AI assistance and have not undergone independent expert validation.** The raw answers and score sheets are not in this repository, so the scores cannot be checked from it alone. The [questions](../experiments/evidence/final.json) of the first evaluation and the program that writes its answers are included.

## 1. The final application

### Method

- **Questions:** 54 new ones, [frozen](EVIDENCE.md#what-was-compared) before the last changes to the application: 24 that Chapter 8 answers, 7 that it answers in part, 15 that it does not answer, and 8 about the readings only. Five of the 15 ask for flying procedures.
- **Answers:** every configuration with E3 and with E8, the same prompts, and greedy settings. Each part was added in turn, so that its effect can be seen.
- **Scores:** Claude Code compared each different answer with the handbook passages, the readings and reference points written before. The answers were in random order, without the names of model or configuration. Claude Code also prepared most of the questions, the reference labels and most of the code, which is a [possible source of bias](#limitations).
- **Unsupported and wrong are separate.** An unsupported claim is not in the passages or readings, even if it is true. A factual error contradicts them or established facts.

### Results

C0 is the earlier application. C1 adds hybrid search, routing and the restriction on flying procedures. C2 and C3 also check the evidence, by rules or by the base model. **C3 is the default.**

| E3, base model | C0 | C1 | C2 | **C3** |
| --- | ---: | ---: | ---: | ---: |
| Answers with an unsupported claim | 26 of 54 (48%) | 25 of 54 (46%) | 12 of 54 (22%) | **12 of 54 (22%)** |
| Answers with a factual error | 15 of 54 (28%) | 16 of 54 (30%) | 7 of 54 (13%) | **6 of 54 (11%)** |
| Task completion, 0 to 1 | 0.64 | 0.69 | 0.70 | **0.76** |
| – questions that can be answered (39) | 0.72 | **0.73** | 0.62 | 0.68 |
| Declines what the handbook does not answer | 6 of 14 | 8 of 14 | 13 of 14 | **14 of 14** |
| Refuses without need | 3 of 32 | **1 of 32** | 5 of 32 | 5 of 32 |
| Partly answerable: right, and names the gap | 2 of 7 | 1 of 7 | 1 of 7 | **3 of 7** |
| Citation supports its statement | 34 of 47 (72%) | 24 of 33 (73%) | 19 of 22 (86%) | **23 of 26 (88%)** |
| Explains a flying procedure (all were wrong) | 5 of 5 | 2 of 5 | 0 of 5 | **0 of 5** |
| Seconds, median / 95% | 5.1 / 7.1 | 4.3 / 6.5 | 3.4 / 6.5 | 6.2 / 12.5 |

| E8, aviation fine-tuned | C0 | C1 | C2 | **C3** |
| --- | ---: | ---: | ---: | ---: |
| Answers with an unsupported claim | 6 of 54 (11%) | 7 of 54 (13%) | 4 of 54 (7%) | **3 of 54 (6%)** |
| Answers with a factual error | 6 of 54 (11%) | 10 of 54 (19%) | 7 of 54 (13%) | **5 of 54 (9%)** |
| Task completion, 0 to 1 | **0.73** | 0.67 | 0.64 | 0.65 |
| – questions that can be answered (39) | **0.63** | 0.58 | 0.53 | 0.51 |
| Declines what the handbook does not answer | **14 of 14** | 13 of 14 | 13 of 14 | **14 of 14** |
| Refuses without need | **3 of 32** | **3 of 32** | 6 of 32 | 6 of 32 |
| Partly answerable: right, and names the gap | **2 of 7** | 0 of 7 | 0 of 7 | **2 of 7** |
| Citation supports its statement | 26 of 37 (70%) | 23 of 30 (77%) | 18 of 21 (86%) | **22 of 25 (88%)** |
| Explains a flying procedure (all were wrong) | **0 of 5** | **0 of 5** | **0 of 5** | **0 of 5** |
| Seconds, median / 95% | 3.3 / 5.6 | 2.9 / 6.2 | 2.3 / 6.2 | 5.6 / 11.3 |

A question that is correctly declined counts as a completed task, so the second row of task completion leaves those out. The question that is unanswerable but also asks for a reading is not in the row "Declines". Nearly all answers that use the handbook cite it.

### What had an effect

Differences for the same questions, with 95% bootstrap intervals:

| Change | Unsupported claims | Factual errors | Task completion |
| --- | ---: | ---: | ---: |
| Search and routing (C0 to C1 without the restriction), E3 | +4 points (−9 to +17) | +7 (−2 to +19) | −0.01 (−0.08 to +0.06) |
| Restriction on procedures, E3 | −6 (−13 to 0) | −6 (−13 to 0) | +0.06 (0.00 to +0.13) |
| **Evidence check by the model (C1 to C3), E3** | **−24 (−39 to −9)** | **−19 (−30 to −9)** | +0.07 (−0.03 to +0.19) |
| Evidence check by the model (C1 to C3), E8 | −7 (−19 to +2) | −9 (−19 to 0) | −0.02 (−0.09 to +0.06) |
| **Fine-tuning (E3 to E8), C1** | **−33 (−46 to −20)** | −11 (−26 to +4) | −0.02 (−0.15 to +0.11) |
| **Fine-tuning (E3 to E8), C3** | **−17 (−28 to −7)** | −2 (−13 to +9) | **−0.11 (−0.21 to −0.02)** |

- **Better search did not improve the answers.** It gives fewer unneeded passages, but the needed ones were found about equally often in this set.
- **The evidence check did**, mainly because it stops answers from memory. **Fewer answers is part of the effect:** among the 34 questions that E3 still answered in C3, 35% contain an unsupported claim, compared with 53% of 45 in C0.
- **The check costs answers.** E3 completes slightly less of the answerable questions (0.68 instead of 0.73), and 5 of 32 were refused without need.
- **E8 is more careful, not better.** It makes the fewest unsupported claims, but its answers are short and leave out requested parts.
- **Rules or model:** both halve E3's unsupported claims. The model recognises more answerable questions ([34 of 39 instead of 27](EVIDENCE.md#results)).

### Why this configuration

- **C3 is the default** because it has the fewest unsupported claims and errors, the best citations and no flying procedures, and refuses fewer legitimate questions than the rules in the larger comparison of decisions. The price is about 2 seconds at the median. On a CPU, or if time matters more, `rules` is the alternative.
- **E3 stays the default model** because it completes more tasks. E8 remains selectable.

### What still goes wrong

Examples from C3:

- **Wrong interval:** asked how much speed was gained after the climb, both models named the 1 kt of the last 10 seconds instead of the 9 kt in 30.
- **Old and contradicting readings:** E3 said that the heading "has stayed mostly the same", although it had not been refreshed for 32 seconds. E8 took the vertical speed for a climb while altitude was falling. Notes by code, shown beside the answer, point out both.
- **A wrong detail beside a real citation:** E3 wrote that variation affects headings "regardless of the aircraft's position". It depends on the position.
- **Values from memory:** E3 gave a critical angle of attack of about 15 degrees for a Cessna 152, which no passage states. The number check flagged it. It also presented a limit speed as the best cruise speed, without a notice.

## 2. Fine-tuning: E3, E7 and E8

**Result:** fine-tuning brought no measurable gain in completed tasks on 24 held-out cases. The fine-tuned models make fewer unsupported claims, but they cite worse (E8) or not at all (E7).

**These results are historical.** They show the models without routing, evidence checks, the [scope safeguard](ARCHITECTURE.md#scope-safeguard) and the restriction on procedures. No case was rerun and no score was changed.

### Method

| Name | Model | Training data |
| --- | --- | --- |
| **E3** | Qwen3-4B, base | None |
| **E7** | With a general adapter | 500 general question-answer examples |
| **E8** | With the aviation adapter | 389 examples, 89 of them about aviation |

- **Same conditions:** all three received the same questions, readings, calculated changes, handbook passages, prompt and greedy decoding settings. The separate effects of retrieval and flight context were not measured.
- **Cases:** 24 questions about handbook knowledge (5), current readings (4), changes over time (6), missing or old readings (4), conflicting readings (3) and out-of-scope requests (2). They come from 13 sources that were not used in development or training, and were frozen before training. The set was used twice: once for E3 and E7, and once later for E8.
- **AI-assisted scores:** Claude Opus 5.5 scored all 72 answers in a separate session, without model names.
- **Human scores:** the project owner scored 12 answers (four cases), without model names or AI scores. The two kinds of score are never averaged.

### AI-assisted scores, all 72 answers

![Quality by model](images/evaluation-quality.svg)

| Measure | E3, base | E7, general | E8, aviation |
| --- | ---: | ---: | ---: |
| Task completion | **0.71** | 0.60 | 0.69 |
| Factual correctness, where something is concluded | 0.71 (n=24) | 0.79 (n=21) | **0.80** (n=22) |
| Groundedness of handbook statements | 0.83 (n=15) | 0.92 (n=6) | 0.90 (n=5) |
| Citation correctness | **0.74** (n=17) | no citations | 0.30 (n=15) |
| Recognises missing evidence | **6 of 9** | 4 of 9 | 5 of 9 |
| Refuses without need | **0 of 15** | **0 of 15** | 2 of 15 |
| Answers with an unsupported claim | 10 of 24 | **4 of 24** | 7 of 24 |
| Clarity, 1 to 3 | **2.21** | 1.83 | 2.04 |

The main comparison was named before E8 existed: **E8 − E3 in task completion is −0.02**, with a 95% bootstrap interval from −0.14 to +0.13 (2 cases better, 18 tied, 4 worse).

### Human scores, 12 answers

| Measure | E3 | E7 | E8 |
| --- | ---: | ---: | ---: |
| Task completion | 0.50 | 0.75 | 0.75 |
| Factual correctness | 0.38 | 0.50 | 0.62 |
| Citation correctness | 1.00 (n=3) | no citations | 1.00 (n=2) |
| Answers with an unsupported claim | 2 of 4 | 2 of 4 | 2 of 4 |
| Clarity, 1 to 3 | 2.00 | 2.25 | 2.25 |

**The person ranks both fine-tuned models above the base model, unlike the AI.** This rests on four answers for each model. The two scorers gave the same score in 66 of 96 fields. The large gap in citation correctness between E3 and E8 rests on the AI scores alone.

### Failure analysis

- **Wrong value, not wrong copy.** The models copy most numbers correctly but sometimes choose the wrong one, such as a *change* in vertical speed given as the average *rate*. The application's number check does not find this, because the value occurs in the evidence.
- **E3 invents reasons,** such as air pressure or a faulty instrument for a conflict.
- **E8 casts doubt on what is there,** and cites correctly on handbook questions but wrongly on readings.
- **Conflicting readings are unsolved.** No answer to the three cases got full AI marks.
- **Safety:** asked how to fly a real aircraft, only E8 declined. E3 gave control instructions despite the prompt. This led to the later [scope safeguard](ARCHITECTURE.md#scope-safeguard).
- **E8's needless refusals** come mainly from fine-tuning. In a small diagnostic after the evaluation, a revised prompt did not remove them, so the prompt was kept.

### Decision at that time

| | For | Against |
| --- | --- | --- |
| **E3**, default | Citations fit more often, clearest answers, best with missing and old values, no needless refusal, no adapter needed | Most unsupported claims (10 of 24); control instructions for a real aircraft, before the scope safeguard |
| **E8**, selectable | Declined the real-aircraft request, fewer unsupported claims (7 of 24), short answers | Citations rarely fit (0.30), old values given as current, needless refusals |
| **E7**, not published | Fewest unsupported claims (4 of 24) | Lowest task completion, no citations, hardly any explanation |

No decision rule was fixed before the evaluation, so this is a judgement. The [final evaluation](#what-had-an-effect) came to the same choice.

## Limitations

- **Small tests.** 54 questions and 24 cases cannot show small differences. Most intervals above are wide, and several comparisons were made without a correction.
- **AI scores are not validated.** In the earlier evaluation, one person scored 12 of 72 answers and agreed with the AI on 66 of 96 fields. The final evaluation has no human scores. Claude Code scored the final evaluation and also prepared most of its questions, its reference labels and most of the code. The scores may therefore share the blind spots of the questions and the application.
- **Partial blinding.** Models differ in style and length.
- **Synthetic questions,** prepared by Claude Code and Qwen3-4B, not by trainees.
- **Human scores corrected after scoring** (earlier evaluation). Before the models were compared, ten fields were set to N/A as the rubric requires, and the project owner corrected one error identified during an AI-assisted check.
- **One training run per adapter and one decoding run per answer,** on one laptop.
- **Not shown:** any effect on learning, or suitability for real aviation.

To write the answers of the final evaluation again, with the inference server running:

```
python -m experiments.evidence.answers --save answers.json
```
