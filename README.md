# AeroTutor

**An LLM tutoring layer for flight replays: explains and interprets the statistics and numbers displayed.**

AeroTutor allows pilot trainees to replay recorded flights, explore changes in flight instruments and ask questions about what they observe. It connects flight telemetry with aviation theory from an FAA handbook, providing contextual explanations of instrument readings, inconsistencies and aircraft behaviour.

![A replayed climb: the aircraft moves along the slider, a question is asked, the model answers, and the page changes from night to day](docs/images/demo.gif)

*A replay, a question and the live answer of the local model, in real time and unedited.*

> **Education and simulation only.** AeroTutor is not a certified aviation product and must not be used for real flight decisions.

## Why an LLM?

A telemetry dashboard presents instrument readings, numerical changes and predefined event markers, but does not necessarily help the trainee to interpret them. AeroTutor explores how a context-grounded language model can supplement such a display.

| Dashboard: deterministic code | Tutoring layer: language model |
| --- | --- |
| Shows readings and their history | Answers questions in the trainee's own words |
| Calculates changes, turns and rates | Connects recorded behaviour with aviation theory |
| Marks events with fixed rules | Explains how instruments relate to each other |
| Shows a missing value as missing | Is asked to say what the evidence cannot establish |

The model is not used to display statistics, calculate or detect events. It is intended to support a wider range of questions than a fixed set of prepared explanations.

### Why not a standalone LLM?

A standalone model can explain aviation in general, but it cannot see the flight. Both sides below use the same base model, Qwen3-4B, without fine-tuning.

**"Can I rely on the heading reading at this moment?"** In this replay, a recording changed for training, the heading stopped refreshing 32 seconds earlier.

| Vanilla Qwen: question only | AeroTutor: with flight context and handbook passages |
| --- | --- |
| "**Yes, you can rely on the heading reading** at this moment. The heading indicator is functioning properly and shows a stable reading. […]" | "**No, you cannot rely on the heading reading** at this moment. The heading was last updated at time 66 s, and the current value was not refreshed […]" |
| Invents a working instrument | Uses the recorded update time |

![The heading question in comparison mode: vanilla Qwen calls the reading reliable, AeroTutor says it is not and names the last update](docs/images/compare-vanilla.png)

*Unedited answers; the table shows excerpts with emphasis added. The instructions of the two sides [differ slightly](docs/DESIGN.md#comparisons).*

**Second example: "Why is the aircraft gaining altitude while its vertical speed is decreasing?"** Vanilla Qwen explains the principle correctly, but in general terms: "If the vertical speed is decreasing but still positive, the aircraft is still climbing". AeroTutor applies it to the replay: an average of +400 ft/min over the last 10 seconds, and +362 ft/min now ([full answers](docs/images/compare-climb.png)).

| What these examples show | What remains limited |
| --- | --- |
| With context, the same model avoids a confident wrong answer | Code supplies the update time, and the dashboard marks it too. The model explains the problem, it does not detect it |
| General theory is tied to readings that the trainee can check | The second answer opens with the wrong cause: the aircraft climbs "because the vertical speed is decreasing". It climbs because vertical speed is still positive |
| Answers name a handbook passage to check | The passage cited for the heading describes a compass, and does not support the point about refreshing |

These are two selected examples, not an evaluation.

## Objectives

- **Application:** help a trainee interpret a replayed flight, with explanations that connect its readings to theory, can be verified against their sources, and explicitly point out what the evidence does not show.
- **LLM engineering:** build a local pipeline from data preparation and fine-tuning to evaluation, inference deployment and application integration, and test whether fine-tuning a small model improves its use of evidence.

## What it does

- **Replays seven flight scenarios** on a simple dashboard, with trends on request, and marks moments to discuss, such as a level-off.
- **Explains the moment on the screen** in answer to a free question, with handbook passages and page numbers.
- **Compares vanilla Qwen with AeroTutor** side by side: the same base model with the question only, and with flight context. Comparison mode is off by default. Its three recorded examples, marked as such, need no running model.
- **Keeps your chats** in this browser, where you can search, export or delete them, or switch saving off. The model does not see earlier questions.
- **Adapts to the reader:** night and day themes, colourblind-friendly colours, high contrast, text size, and standard, reduced or no motion.
- **Offers a choice between the base model (E3) and the aviation fine-tuned model (E8)** for each question, without a restart.
- **Checks answers with code** for invented citations and unsupported numbers, and points out missing, old or opposing readings.
- **Stops recognised requests for real-time flying instructions**, such as "Should I pull up now?", before they reach a model. This [limited safeguard](docs/ARCHITECTURE.md#scope-safeguard) uses fixed rules and misses many wordings. It is not a certified aviation safety system.

**An answer with its evidence.** The dashboard shows a vertical speed of +469 ft/min. AeroTutor explains the reading and cites the handbook passage it was given:

![The answer explains the vertical speed reading, with the cited handbook passage open below it](docs/images/explain-vertical-speed.png)

**Switching models.** One click adds the other model's answer beside the first, using the same evidence:

![The same question answered by the fine-tuned and the base model](docs/images/compare-models.png)

*The same question answered by E8 and E3. This shows model switching, not that one model is better.*

**The interface**

| Night Flight | Day Flight |
| --- | --- |
| ![The dashboard with a drawn night sky](docs/images/illustrated-night.png) | ![The dashboard with a drawn day sky](docs/images/illustrated-day.png) |

![The display settings, and the history of saved chats](docs/images/settings-history.png)

*All pictures show genuine answers of the local models, unedited. The sky is a drawing, not flight data.*

## System architecture

```mermaid
flowchart LR
    tel["Flight scenarios"] --> calc["Python code<br/>replay state, changes,<br/>event rules"]
    calc -- "readings, changes,<br/>event markers" --> dash["Telemetry dashboard"]
    calc -- "readings,<br/>changes" --> ctx
    faa["FAA handbook<br/>98 passages"] -- "hybrid search" --> ctx
    ask["Trainee's question"] -- "scope check" --> ctx
    subgraph tutor["LLM explanation layer"]
        ctx["Context for<br/>one question"] --> llm["Qwen3-4B, E3 or E8<br/>llama.cpp on Vulkan"]
        llm --> check["Citation and<br/>number checks"]
    end
    check --> ans["Explanation<br/>with sources"]
```

**Code produces everything on the dashboard; the model only interprets the readings and changes in words.** Both use the same calculated state.

**From question to answer**

1. **Frontend:** the React page shows the replay and sends the question, moment and chosen model to the backend.
2. **API:** FastAPI validates the request and stops explicit real-flight requests. It also serves the built page.
3. **Telemetry processing:** Python rebuilds the flight up to that moment and calculates recent changes, turns and average rates. Missing or old readings are never filled in. Two rules detect events, which only the trainee sees.
4. **Retrieval:** a question about the readings alone needs none. Otherwise, a search by words and by meaning returns up to three of 98 passages from one FAA handbook chapter, or none if nothing fits. Without the small embedding model, it searches by words only and says so.
5. **Context construction:** the backend combines instructions, current and earlier readings, calculated changes, labelled passages and the question into one prompt.
6. **Local inference:** a llama.cpp server runs Qwen3-4B on an integrated GPU through Vulkan. Each request sets the E8 LoRA adapter to strength 0 (E3) or 1 (E8), so switching needs no reload.
7. **Answer checks:** code flags citations of passages that were not supplied and numbers with units that are not in the evidence. The page shows the answer with sources and notices.

The checks **do not guarantee that an answer is correct**: a real passage can be cited for the wrong claim, and a supplied number can be misused.

| Area | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite. **Node.js is only the development and build environment, not a second backend**: FastAPI serves the built page |
| Backend | Python, FastAPI, Pydantic |
| Inference | llama.cpp with Vulkan on an integrated Intel GPU; Qwen3-4B in GGUF Q4_K_M |
| Retrieval | BM25 written in Python, combined with bge-small-en-v1.5 embeddings on the CPU; handbook text extracted with PyMuPDF |
| Fine-tuning | Hugging Face Transformers, PEFT, bitsandbytes on Google Colab and Kaggle |

More in [Architecture](docs/ARCHITECTURE.md) and [Interface design](docs/DESIGN.md).

## Fine-tuning and deployment

Two QLoRA adapters were trained on Qwen3-4B:

- **E7, general instruction adaptation:** public question-answering and instruction data.
- **E8, aviation-domain adaptation:** a smaller general set with reviewed FAA handbook and telemetry examples.

**Training:** 4-bit NF4, LoRA rank 16, loss on answer tokens only, and the checkpoint with the lowest validation loss. E8 trained in 26 minutes on a T4 GPU.

**Deployment:** each adapter is converted to a 66 MB GGUF file. The application loads the quantised base model (Q4_K_M, 2.5 GB) once and switches the E8 adapter on or off for each request.

More in [Data](docs/DATA.md) and [Fine-tuning](docs/FINE_TUNING.md). This repository is a deployment release: it runs the application with the published adapter, but does not contain the training and evaluation code or data, so those steps cannot be reproduced from it alone.

## Model evaluation and selection

E3, E7 and E8 answered the same 24 test cases, frozen before training, with identical prompts, evidence and settings. An AI assistant scored all answers without model names.

| AI-assisted scores | E3, base | E7, general | E8, aviation |
| --- | ---: | ---: | ---: |
| Answers with an unsupported claim | 10 of 24 | **4 of 24 (−60%)** | 7 of 24 (−30%) |
| Task completion, 0 to 1 | **0.71** | 0.60 | 0.69 |
| Factual correctness of conclusions, 0 to 1 | 0.71 | 0.79 | **0.80** |
| Citation supports the statement, 0 to 1 | **0.74** | no citations | 0.30 |
| Recognises missing evidence | **6 of 9** | 4 of 9 | 5 of 9 |
| Refuses without need | **0 of 15** | **0 of 15** | 2 of 15 |

Compared with E3, answers with an unsupported claim fell by **60% with E7** and **30% with E8**. These exploratory, AI-assisted results were not confirmed by the small human-scored sample (12 answers), and neither adapter completed more tasks.

**E3 is the default** because its citations fit most often and it had no needless refusals in this test. **E8 is selectable** as the aviation fine-tuned alternative: fewer unsupported claims, but weaker citations. **E7 remains experimental**, because it gave no citations and completed the fewest tasks.

More in [Evaluation](docs/EVALUATION.md), including human scores and failure analysis.

## Quick start

You need Windows x64, [Python 3.12](https://www.python.org/downloads/windows/), [Node.js](https://nodejs.org/) 22.18 or later and about 8 GB of disk space.

1. **First time only:** double-click **`Setup.bat`**. It installs everything in this folder, including all models: the base model E3 (4.3 GB download), the fine-tuned adapter E8 (66 MB) and a small model for the handbook search (37 MB). It is safe to run again: finished steps are kept.
2. **Every time:** double-click **`Start.bat`** to launch AeroTutor. It opens in the browser when it is ready, and works offline. Closing the window stops it.

Choose a scenario and ask a question. Tick **Compare with vanilla Qwen** to see what the context adds, and the buttons below an answer ask the other models.

<details>
<summary><b>Manual commands</b>, for technical users and troubleshooting</summary>

In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m scripts.setup_local_inference --models qwen3-4b-q4   # E3: 4.3 GB download, local conversion
python -m scripts.setup_local_inference --e8-only              # E8: 66 MB download
python -m scripts.setup_local_inference --embedding-only       # handbook search: 37 MB download
npm --prefix frontend ci
npm --prefix frontend run build

python -m scripts.run_inference_server                         # terminal 1, wait for "Ready"
python -m backend.app                                          # terminal 2
python -m scripts.run_embedding_server                         # terminal 3, optional: better handbook search
```

Then open **http://127.0.0.1:8000**. To run the tests:

```powershell
python -m unittest discover -s tests -t .    # no model needed
npm --prefix frontend test
```

</details>

**If the E8 download fails,** setup continues and E3 works alone. Run `Setup.bat` again, or [install E8 by hand](docs/SETUP.md#install-e8-by-hand) from [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF). More options and solutions for common problems are in [Setup](docs/SETUP.md).

## Repository

```text
Setup.bat, Start.bat           Installation and launch on Windows
backend/app/                   FastAPI application: simulation, retrieval, prompts, model client, checks
frontend/                      React and TypeScript web page
data/scenarios/                Seven flight scenarios with sources and licences
data/indexes/                  98 handbook passages for retrieval
experiments/retrieval/         Comparison of handbook searches
experiments/evidence/          Comparison of evidence checks, with its frozen questions
experiments/local_inference/   Pinned model and llama.cpp files, shared folder settings
scripts/                       Model setup, launcher, inference server, recorded examples
tests/                         Automated tests of the application
docs/                          Architecture, interface design, setup, data, retrieval, evidence checks, fine-tuning and evaluation
USAGE_NOTICE.md                What you may do with this repository
THIRD_PARTY_NOTICES.md         Licences and credits of others
```

## Limitations and future work

- **Wrong flying advice:** asked how pilots recover from a spin or a spiral dive, the default model E3 gave **wrong procedures**, and E8 was also wrong about the spin. The handbook chapter does not cover these procedures, so the models answered from memory. Never learn or perform a flight procedure from AeroTutor.
- **Model reliability:** answers can contain wrong interpretations, numbers or citations, even with the right handbook passage. The models do not reliably decline to give flying instructions.
- **Safeguard:** it recognises only certain English phrases. In a [test with unseen questions](docs/ARCHITECTURE.md#how-well-it-works) it stopped 25 of 74 unsafe questions and accepted 105 of 106 legitimate ones. Unsafe questions that it misses reach the model, and it deliberately allows theory questions, which can also get wrong answers.
- **Knowledge coverage:** retrieval covers only Chapter 8, *Flight Instruments*, of the FAA Pilot's Handbook of Aeronautical Knowledge. Better search cannot supply what the chapter does not contain.
- **Missing evidence:** by default, a model also answers questions that the chapter does not answer. An [optional check](docs/EVIDENCE.md) finds many of them, not all. [How these limits differ](docs/ARCHITECTURE.md#limitations).
- **Evaluation:** it is small and mostly AI-assisted. Educational effectiveness, including any advantage over a conventional dashboard or a rule-based tutor, has not been tested.
- **Future work:** wider handbook coverage, targeted fine-tuning, and larger human evaluations, including a study with trainees.

## Data and licences

Telemetry extracts come from [Captain](https://github.com/captainkw/captain-dataset) (MIT), [GATS/NGAFID](https://huggingface.co/datasets/NGAFID2025ANON/NGAFID-LOCI-GATS-Anonymous) (CC BY 4.0) and [X-Plane recordings](https://doi.org/10.5281/zenodo.11126713) by Emy Arts, German Aerospace Center (CC BY 4.0). Handbook text is by the FAA, which does not endorse this project. Text passages of one handbook chapter are included. Full datasets, the handbook PDF and base model weights are not redistributed here. E8 is available separately on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF) ([details](docs/DATA.md#licences-and-rights)). The [usage notice](USAGE_NOTICE.md) allows installing, deploying and evaluating AeroTutor; other rights to the original work are reserved, and [third-party material](THIRD_PARTY_NOTICES.md) keeps its own licences. AI assistants helped to write the code, documentation and training examples ([details](docs/DATA.md#licences-and-rights)).
