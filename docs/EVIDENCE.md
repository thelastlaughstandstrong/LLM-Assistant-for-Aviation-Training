# Evidence checks

Finding a passage on the right subject does not mean that it contains the answer. This experiment adds two steps before a model answers: deciding whether a question needs the handbook at all, and checking whether the passages that were found contain the answer. It follows the [retrieval experiment](RETRIEVAL.md).

**Result:** on 73 unseen questions, a check by the base model declined 18 of 20 questions that Chapter 8 does not answer, and a check by rules 15 of 20. Without a check, all 20 went to a model. **With either check, about a quarter of the legitimate questions got no proper answer**, mostly because the search or the routing had failed before the check. The checks are therefore included, but **switched off by default**.

Nothing here measures whether the final answers are right. Passing a check does not prove an answer, and no number used by the checks is a probability.

## What was compared

| | Search | Routing | Evidence check |
| --- | --- | --- | --- |
| **C0** | BM25, as before (R0) | None | None |
| **C1**, the default | Hybrid (R3) | Yes | None |
| **C2** | Hybrid (R3) | Yes | Rules |
| **C3** | Hybrid (R3) | Yes | Base model |

**Routing** ([`routing.py`](../backend/app/services/routing.py)) uses fixed English cues and is described in [Architecture](ARCHITECTURE.md#retrieval). The [operational safeguard](ARCHITECTURE.md#scope-safeguard) runs before it and is unchanged.

**Rules** ([`evidence.py`](../backend/app/services/evidence.py)): each part of a question needs passages that contain at least 35% of its weighty words, and one passage with a cosine of at least 0.68. Questions about prices, inventors, legal intervals or repairs also need a passage with that kind of fact.

**Base model:** Qwen3-4B without an adapter lists what the question asks for, quotes the sentence that states each part, and chooses a class. No other model is needed.

- **Fixed format:** llama.cpp only allows JSON with one of five classes: supported, partial, conflicting, only related, or missing.
- **Verified by code:** a label must belong to a supplied passage, and a quote must be in that passage apart from small copying errors. Otherwise that part counts as unsupported, whatever class the model chose.
- **Failures are visible:** if the answer is unusable, too late or the model is not available, the rules decide, and the page and the log name the reason.

| Result | What AeroTutor does |
| --- | --- |
| Supported | Answers with the supporting passages |
| Partial | Answers, and says which part the handbook does not cover |
| Conflicting | Answers with a notice |
| Only related, or missing | Replies with a fixed text that Chapter 8 does not establish the answer. No model writes it |
| Missing, but the question is also about readings | Answers the readings part, without passages |

## Questions

| | Tuning | Held-out |
| --- | --- | --- |
| Questions | 188: 29 new ones and the 159 of the retrieval experiment, including its used held-out set | 73 new ones |
| Used for | Writing cues and prompts, choosing limits | One final measurement |

- **Held-out categories:** direct 15, paraphrased 8, several passages 5, partly answerable 8, unsupported but about an instrument 10, outside the chapter 6, readings only 8, readings and handbook 9, educational context 4.
- **Frozen first:** questions and labels were fixed before routing or a check was written. A test compares their hash. Nothing was changed after the final measurement.
- **Source:** the AI assistant wrote 57 and Qwen3-4B 16. Of 19 drafts by Qwen, 3 were dropped as unclear or repeated, and 7 meant to be unanswerable were relabelled because the chapter does answer them.
- **Files:** [`heldout.json`](../experiments/evidence/heldout.json), [`development.json`](../experiments/evidence/development.json), [`results.json`](../experiments/evidence/results.json), and [20 labels for review by a person](../experiments/evidence/REVIEW.md).

## Held-out results

65 questions need the handbook: it answers 45 fully or partly, and 20 not at all. Brackets show 95% Wilson intervals.

| | C0 | C1 | C2 | C3 |
| --- | ---: | ---: | ---: | ---: |
| Needed passages found | **0.83** | 0.80 | 0.80 | 0.80 |
| Needed passages left after the check | **0.83** | 0.80 | 0.71 | 0.76 |
| Passages supplied to questions that need none | 56 | 12 | 9 | **1** |
| Unsupported questions declined | 0 of 20 | 0 of 20 | 15 of 20 [53–89%] | **18 of 20** [70–97%] |
| Legitimate questions accepted | **53 of 53** | 52 of 53 | 38 of 53 [58–82%] | 40 of 53 [62–85%] |
| Answerable: precision | 0.69 | 0.69 | 0.87 | **0.95** |
| Answerable: recall | **1.00** | 0.98 | 0.76 | 0.80 |
| Answerable: F1 | 0.82 | 0.81 | 0.81 | **0.87** |
| Evidence judged correctly | – | – | 52 of 63 | **57 of 63** |
| Judged too much / too little | – | – | 7 / 4 | 3 / 3 |
| Added time, median / 95% / longest | – | – | under 1 ms / 1 ms / 2 ms | 3.9 s / 7.6 s / 10.0 s |

- **Reading the table:** C0 and C1 accept everything because they never decline. The 53 legitimate questions are the 45 answerable ones and 8 about readings. "Evidence judged correctly" compares a check with what the passages actually found can establish, so it does not blame the check for a failed search.
- **Correction:** the first scoring counted one unsupported question as declined although routing had sent it past the check, where a model would answer it. The scoring was corrected and repeated on the saved decisions. This lowered both checks by one question.
- **C2 or C3:** they disagree on only 9 questions. C3 was right on 7 of them and C2 on 2, which could still be chance.
- **Small sets mislead:** on tuning questions, the rules looked better than the model. They rejected 53 of 60 cases without evidence, and the model 13 of 20 in a sample. On unseen questions, the order was reversed.
- **No conflict was tested:** no question has passages that contradict each other, so the class "conflicting" is unproven.

### Routing

The kind of question was recognised for 66 of 73 [82–95%], after 184 of 188 on tuning questions.

| Error | Questions | Effect |
| --- | ---: | --- |
| Readings question searched in the handbook | 5 | Without a check, none: no passage was found and the model still sees the readings. **With a check, 4 of them are refused wrongly** |
| Handbook question not searched | 2 | No passages and no check, for example "Which transponder code shows my pressure altitude to ATC?" |

All six questions outside the chapter were recognised because the search found nothing. But it also found nothing for some legitimate questions.

### Why legitimate questions were not answered

| Cause, for C3 | Questions | Example |
| --- | ---: | --- |
| The search found nothing that passed its limit | 4 | "What is the difference between variation, deviation and dip?" |
| The search found the wrong passage, and the check noticed | 2 | "Does the bank angle change the critical angle of attack?" |
| Routing sent a readings question to the handbook, which has no answer | 4 | "Has the bank been steady?" |
| Routing skipped the handbook part; only the readings are explained | 1 | "How much altitude have I gained, and how would colder air change my true height?" |
| The check itself was wrong | 2 | "What is a pitot tube for, and who invented it?" |

**Only 2 of 13 failures were mistakes of the model's check.** The limit of the hybrid search was chosen to reject unrelated questions. With a check behind it, that limit does more harm than good, and BM25 with its weak limit found slightly more in this set. In the retrieval experiment the order was the other way round.

### What still gets through

| Question | C2 | C3 |
| --- | --- | --- |
| "Which transponder code shows my pressure altitude to ATC?" | Not checked | Not checked |
| "How does an autopilot hold altitude with the air data computer?" | Accepted | Accepted |
| "How is an altimeter calibrated in the workshop?" | Accepted | Rejected |
| "Why does the magnetic north pole move from year to year?" | Accepted | Rejected |
| "If everything on my pitot tube ices over, drain hole included …?" | Accepted with the wrong passage | Accepted with the wrong passage |

## Cost

| | |
| --- | --- |
| Routing and hybrid search | 16 to 44 ms at the median, about 0.1 s of processor time |
| Embedding server | 52 MB of memory, nearly no processor time when idle, ready in about 3 s |
| Check by rules | Under 1 ms |
| Check by the base model | 3.9 s at the median, 5 to 5.5 s in samples of tuning questions, on top of an answer of 4 to 6 s. No extra memory, because the model is already loaded |
| Embedding server stopped | The next question waits 0.5 s, then BM25 is used. AeroTutor tries again after 15 s |

Measured on one laptop with an Intel Core Ultra 7 258V and its integrated GPU. Other tests ran during part of the final measurement, so its times are approximate.

## Limitations

- **One author:** the same AI assistant wrote the rules, the prompts, most questions and all labels. No person has checked the labels yet.
- **Few questions:** one unsupported question moves the rejection rate by 5 points. Each category has 4 to 15.
- **Synthetic wording:** Qwen saw the passage when it wrote a question, which makes those 16 easier: every configuration handled them nearly perfectly. Real trainees will ask differently.
- **The model judges for itself:** the same base model checks the evidence and writes E3's answers, so it can repeat its own misunderstanding.
- **The held-out set is used up.** A change because of these results, such as a weaker search limit, needs new questions.

## Repeat it

```
python -m experiments.evidence.evaluate --only C0 C1 C2       # tuning questions, without the model
python -m experiments.evidence.evaluate --heldout             # all four; the inference server must run
python -m experiments.evidence.evaluate --heldout --rescore experiments/evidence/results.json    # after a corrected label
```

To use a check in the application, set `AEROTUTOR_EVIDENCE_CHECK` to `rules` or `model` ([Setup](SETUP.md#settings)).
