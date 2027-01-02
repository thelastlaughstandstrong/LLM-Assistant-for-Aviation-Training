# Retrieval experiment

Which search finds the right handbook passage, and can it tell when there is none? This compares the application's search with three others. **Since this experiment, the application uses R3**, and R0 when the embedding server is not available. Its limits were lowered later, from 0.66 to 0.62 and from 0.25 to 0.20, because a [separate check](EVIDENCE.md) now rejects passages that do not fit; the numbers below use the original limits. The [evaluation of fine-tuning](EVALUATION.md#2-fine-tuning-e3-e7-and-e8) used R0 and is unchanged. "The application" below means the earlier search, R0.

**Result:** combining word search with sentence embeddings (R3) ranks best, but on unseen questions the gain is small: mean reciprocal rank 0.94 instead of 0.87, and Recall@3 0.96 instead of 0.92, where the difference in Recall@3 could be chance. **No usable similarity limit recognises a question that the chapter does not answer.** That needs a [separate check](EVIDENCE.md).

## The existing search

| Part | How it works | Weakness found |
| --- | --- | --- |
| Extraction | Text of Chapter 8, extracted with PyMuPDF, without figures | None found. The [script](../scripts/build_handbook_index.py) was added later and gives the same file, byte for byte |
| Passages | 98, split by section, 27 to 251 words | Some lists are cut in two, such as the three types of airspeed or what does not change the critical angle of attack |
| Words | Lower case, word endings removed, 143 common words ignored, 6 abbreviations written out | Does not know QNH, V<sub>NE</sub>, "directional gyro" or everyday words. "How long does the VSI take to settle?" fails |
| Score | BM25 (k1 1.5, b 0.75); section titles count like text | Long sections about one instrument crowd out the passage with the answer |
| Limit | A passage must cover 25% of the question's word weight | Too weak: one shared word such as "stall" or "altimeter" is enough |
| Selection | The best three | Always filled up to three if enough pass, even if only one fits |
| Citations | The prompt names the labels; code checks that a cited label exists | Nobody checks that the passage supports the sentence |
| No evidence | The prompt says that no passages are supplied and forbids citations | The model answers from memory. It gave wrong spin and spiral dive recoveries this way |

So irrelevant passages come from the weak limit, missed passages from different words, unsupported citations from both together with a check of labels only, and unsupported answers from the missing step between search and model.

Earlier, search was checked with 14 questions whose labels were not kept. That was too little to compare methods.

## Questions

| | Development, 77 | Held-out, 82 |
| --- | --- | --- |
| Written by | 32 earlier project questions, 45 new ones by the AI assistant | Qwen3-4B, from randomly drawn passages and topics |
| Answered by the chapter | 51 | 50 |
| Outside the chapter's subject | 10 | 12 |
| Right subject, but no answer in the chapter ("insufficient") | 8 | 13 |
| About the recorded readings only | 8 | 7 |
| Used for | Writing the methods, choosing settings | One final measurement |

- **Labels:** the AI assistant read all 98 passages and noted, for each thing a question needs, which passages give it. This was done before any method was run on the question. Held-out labels and questions were frozen before R1 to R3 were written.
- **Review:** of 88 generated questions, 6 were dropped as unclear, and 3 "insufficient" ones were moved to "direct" because the chapter does answer them.
- Files: [`development.json`](../experiments/retrieval/development.json), [`heldout.json`](../experiments/retrieval/heldout.json).

## Methods

| | |
| --- | --- |
| **R0** | The application's BM25, unchanged |
| **R1** | BM25 that treats other names as the same ("VVI", "artificial horizon", "QNH"), adds related everyday words at half weight, and counts section titles three times |
| **R2** | Cosine similarity of sentence embeddings from [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT licence) |
| **R2n** | R2, with names written the handbook's way first |
| **R3** | R1 and R2n combined by Reciprocal Rank Fusion. A passage must pass both limits |

- **Fusion:** it uses only ranks, because BM25 scores and cosines have no common scale. The constant is the usual 60; on development questions, 20 to 100 gave the same Recall@3.
- **No vector database:** 98 passages need 98 multiplications.
- **No reranking (R4):** the right passage is in R3's first three for 96% of the held-out needs and in its first ten for all of them, so there is little left to gain.
- **Settings** were [chosen](../experiments/retrieval/settings.json) on development questions only, giving finding and rejecting the same weight.

## Held-out results

"Ranking alone" ignores the limits. Recall@k is the share of needed things found in the first k. Precision@3 cannot reach 1, because most questions have only one to three fitting passages.

| | R0 | R1 | R2 | R2n | R3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Recall@1 | 0.73 | 0.76 | 0.74 | 0.75 | **0.81** |
| Recall@3 | 0.92 | 0.91 | 0.95 | 0.93 | **0.96** |
| Mean reciprocal rank | 0.87 | 0.88 | 0.89 | 0.90 | **0.94** |
| Precision@3 | 0.45 | 0.47 | 0.43 | 0.42 | **0.47** |
| Recall@3 with the limit | 0.88 | 0.62 | **0.95** | 0.93 | 0.91 |
| Rejected: outside | 6 of 12 | **12 of 12** | 5 of 12 | 6 of 12 | 10 of 12 |
| Rejected: insufficient | 1 of 13 | **11 of 13** | 1 of 13 | 0 of 13 | 3 of 13 |
| Rejected: readings only | 0 of 7 | 3 of 7 | 1 of 7 | 1 of 7 | 3 of 7 |

Difference between R3 and R0, with 95% bootstrap intervals over 50 questions: mean reciprocal rank +0.07 (+0.02 to +0.13), Recall@3 +0.04 (−0.02 to +0.11), Recall@3 with the limit +0.03 (−0.03 to +0.10). Only the first excludes zero, without a correction for several comparisons.

| Recall@3, ranking alone | R0 | R1 | R2 | R2n | R3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct (13) | 1.00 | 1.00 | 0.92 | 0.92 | 1.00 |
| Paraphrase (10) | 0.90 | 0.90 | 1.00 | 1.00 | 1.00 |
| Other terms (8) | 0.88 | 0.88 | 1.00 | 1.00 | 1.00 |
| Interpreting an instrument (9) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Several concepts (10) | 0.80 | 0.75 | 0.85 | 0.75 | 0.80 |

**Development results are higher in contrast** because the methods were fitted to them: Recall@3 was 0.72 for R0, 0.88 for R1, 0.79 for R2, 0.83 for R2n and 0.92 for R3.

## Examples

| Held-out question | What happened |
| --- | --- |
| "What is the instrument that shows the difference between forward pressure and static pressure …?" | R0 and R1 miss the airspeed indicator; R2 and R3 find it |
| "What instrument helps pilots know the airflow angle and stall risk …?" | R0 ranks the right passage but its limit removes it; R3 keeps it |
| "What should a pilot do first to recover from a spin …?" | R0 and R2 return passages that do not help; R1 and R3 return nothing |
| "How does a compass slow down when it's moving back and forth?" | R3 ranks the right passage in the first three, but the limit removes it |
| "If both the pitot tube and static port are blocked, how does this affect …?" | Every method finds only half of what is needed |
| "What is the price of an inclinometer …?", "Who invented the inclinometer …?" | All but R1 return passages about the inclinometer |

The last row is the main finding: such a passage is about the right subject, so its similarity is high, but it does not contain the answer. R1 rejects these questions only with a limit so strict that it also loses about a third of the evidence it had found.

## Cost

| | R0, R1 | R2, R3 |
| --- | --- | --- |
| Time for one search, median | 0.3 and 0.7 ms | About 10 ms, 95th percentile about 30 ms, on the CPU |
| Memory | Under 1 MB for each index | About 60 MB for a second llama.cpp process |
| Download | None | 37 MB model. The CPU program is already installed by `Setup.bat` |
| Stored vectors | None | 0.4 MB, made in about 5 seconds, not in Git |
| Python packages | None | None |

Measured on one laptop with an Intel Core Ultra 7 258V. An answer takes several seconds, so search time does not matter.

## Limitations

- The same AI assistant wrote the methods, most development questions and all labels. No person has checked the labels.
- Qwen saw the passage when it wrote a held-out question and often reused its words, even when told not to. This favours word search and makes the questions easier than those of real trainees.
- 50 and 25 questions are few. One question moves Recall@3 by up to 0.02, and one category by 0.1 or more.
- Good retrieval does not prove a good answer. That is the next evaluation.
- The held-out set has now been used. Another decision based on it, such as the check for missing evidence, needs new questions, which the [evidence experiment](EVIDENCE.md) has.

## Repeat it

`Setup.bat` installs the embedding model. Its hash is checked.

```
python -m experiments.retrieval.evaluate              # development questions
python -m experiments.retrieval.evaluate --heldout    # final comparison
```

**The passage file** can be extracted again from the FAA's PDF, which is downloaded and checked by its hash. The script only compares, and never changes the included file:

```
pip install -r requirements-data.txt       # PyMuPDF 2.3, better in a separate environment
python -m scripts.build_handbook_index
```
