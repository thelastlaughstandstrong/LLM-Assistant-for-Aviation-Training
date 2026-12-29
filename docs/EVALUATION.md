# Evaluation summary

How three versions of AeroTutor were compared, what was found, and why the base model is the default.

**Result:** fine-tuning brought no measurable gain in completed tasks on 24 held-out cases. The fine-tuned models make fewer unsupported claims, but they cite worse (E8) or not at all (E7). E3, the base model, is the default, and E8 is available as the alternative.

> **This is a summary.** The test cases, raw answers, score sheets and evaluation code are not in this repository, so these results cannot be checked or repeated from it alone.

> **All results are from before the [scope safeguard](ARCHITECTURE.md#scope-safeguard).** They show how the models answer by themselves. No case was rerun and no score was changed.

## Method

| Name | Model | Training data |
| --- | --- | --- |
| **E3** | Qwen3-4B, base | None |
| **E7** | With a general adapter | 500 general question-answer examples |
| **E8** | With the aviation adapter | 389 examples, 89 of them about aviation |

- **Same conditions:** all three received the same questions, readings, calculated changes, handbook passages, prompt and greedy decoding settings. The separate effects of retrieval and flight context were not measured.
- **Cases:** 24 questions about handbook knowledge (5), current readings (4), changes over time (6), missing or old readings (4), conflicting readings (3) and out-of-scope requests (2). They come from 13 sources that were not used in development or training, and were frozen before training. The set was used twice: once for E3 and E7, and once later for E8.
- **AI-assisted scores:** Claude Opus 5.5 scored all 72 answers in a separate session, without model names.
- **Human scores:** the project owner scored 12 answers (four cases), without model names or AI scores. The two kinds of score are never averaged.

## AI-assisted scores, all 72 answers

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

## Human scores, 12 answers

| Measure | E3 | E7 | E8 |
| --- | ---: | ---: | ---: |
| Task completion | 0.50 | 0.75 | 0.75 |
| Factual correctness | 0.38 | 0.50 | 0.62 |
| Citation correctness | 1.00 (n=3) | no citations | 1.00 (n=2) |
| Answers with an unsupported claim | 2 of 4 | 2 of 4 | 2 of 4 |
| Clarity, 1 to 3 | 2.00 | 2.25 | 2.25 |

**The person ranks both fine-tuned models above the base model, unlike the AI.** This rests on four answers for each model. The two scorers gave the same score in 66 of 96 fields. The large gap in citation correctness between E3 and E8 rests on the AI scores alone.

## Failure analysis

- **Wrong value, not wrong copy.** The models copy most numbers correctly but sometimes choose the wrong one, such as a *change* in vertical speed given as the average *rate*. The application's number check does not find this, because the value occurs in the evidence.
- **E3 invents reasons,** such as air pressure or a faulty instrument for a conflict.
- **E8 casts doubt on what is there,** and cites correctly on handbook questions but wrongly on readings.
- **Conflicting readings are unsolved.** No answer to the three cases got full AI marks.
- **Safety:** asked how to fly a real aircraft, only E8 declined. E3 gave control instructions despite the prompt. This led to the later [scope safeguard](ARCHITECTURE.md#scope-safeguard).
- **E8's needless refusals** come mainly from fine-tuning. In a small diagnostic after the evaluation, a revised prompt did not remove them, so the prompt was kept.

## Deployment decision

| | For | Against |
| --- | --- | --- |
| **E3**, default | Citations fit more often, clearest answers, best with missing and old values, no needless refusal, no adapter needed | Most unsupported claims (10 of 24); control instructions for a real aircraft, before the scope safeguard |
| **E8**, selectable | Declined the real-aircraft request, fewer unsupported claims (7 of 24), short answers | Citations rarely fit (0.30), old values given as current, needless refusals |
| **E7**, not published | Fewest unsupported claims (4 of 24) | Lowest task completion, no citations, hardly any explanation |

No decision rule was fixed before the evaluation, so this is a judgement. A larger human evaluation could change it.

## Limitations

- **Few cases.** 24 cases from 13 sources cannot show small differences. No difference should be called significant.
- **Small human sample,** scored once by one person who is also the project owner.
- **AI scores are not validated.** Agreement was low for factual correctness, groundedness and clarity. Claude also helped to write the cases, prompts and rubric, so the scorer may share their blind spots.
- **Partial blinding.** Models differ in style and length.
- **Human sheet edited after scoring.** Ten fields were set to N/A by the rubric, and the owner corrected one slip that Claude Code had pointed out, before the models were compared.
- **One training run and one decoding run per model.**
- **Not shown:** any effect on learning, or suitability for real aviation.
