# AeroTutor

**An LLM tutoring layer for flight replays: it explains the readings on the screen, shows its evidence, and says what it cannot answer.**

Pilot trainees can replay a recorded flight, watch the instruments change and ask questions about what they see. AeroTutor connects the readings with one chapter of an FAA handbook and answers with a language model that runs entirely on a laptop.

![A replayed climb: the aircraft moves along the slider, a question is asked, the model answers, and the page changes from night to day](docs/images/demo.gif)

*A replay, a question and the live answer of the local model, in real time and unedited.*

> **Education and simulation only.** AeroTutor is not a certified aviation product and must not be used for real flight decisions or to learn a flight procedure.

## The problem

A telemetry dashboard shows values and changes, but does not help a trainee to interpret them. A standalone language model can explain aviation in general, but it cannot see the flight, and it answers with confidence anyway.

AeroTutor divides the work. **Code** calculates every reading, change and event. The **model** only explains them in words, with handbook passages that the trainee can open and check.

**"Can I rely on the heading reading at this moment?"** In this replay, a recording changed for training, the heading stopped refreshing 32 seconds earlier. Both answers come from the same base model:

| Vanilla Qwen: question only | AeroTutor: with the readings of the replay |
| --- | --- |
| "**Yes, you can rely on the heading reading** at this moment. The heading indicator is functioning properly and shows a stable reading. […]" | "**No, you cannot rely on the heading reading** at this moment. The heading value of 275 deg was last updated at time 66 s […]" |

![The heading question in comparison mode: vanilla Qwen calls the reading reliable, AeroTutor says it is not and names the last update](docs/images/compare-vanilla.png)

*Unedited answers, emphasis added. The instructions of the two sides [differ slightly](docs/DESIGN.md#comparisons).*

**This is a selected example, and context does not always help.** In another of the three recorded comparisons, AeroTutor says that altitude and vertical speed agree although they contradict each other, and only the note by code points it out. For a climb, it [names the wrong cause](docs/images/compare-climb.png) at first. The [measured results](#results) are below.

## What it does

- **Replays seven flight scenarios** with six instruments, trends, and marked moments to discuss, such as a level-off.
- **Answers free questions about the moment on the screen**, with the handbook passages and page numbers it used.
- **Checks the evidence before it answers.** If the passages do not contain the answer, it says so instead of letting the model guess.
- **Checks the answer afterwards** for invented citations and unsupported numbers, and points out missing, old or contradicting readings.
- **Declines some questions:** recognised requests for real-time flight guidance, and how to fly manoeuvres or emergencies. Both use fixed phrases and [miss some wordings](#limitations-and-responsible-use).
- **Compares models:** the base model (E3) with the aviation fine-tuned one (E8), or AeroTutor with plain Qwen.
- **Keeps chats in the browser only**, and adapts to the reader: night and day, colourblind-friendly colours, high contrast, text size and motion.

| An answer and its evidence | No evidence, no answer |
| --- | --- |
| ![An answer about the heading, with the cited handbook passage open below it](docs/images/explain-evidence.png) | ![The question who invented the gyroscope gets a fixed reply that Chapter 8 does not answer it](docs/images/missing-evidence.png) |

<details>
<summary><b>More pictures:</b> model comparison, day and night, settings and history</summary>

![The same question answered by the base and the fine-tuned model](docs/images/compare-models.png)

| Night | Day |
| --- | --- |
| ![The dashboard with a drawn night sky](docs/images/illustrated-night.png) | ![The dashboard with a drawn day sky](docs/images/illustrated-day.png) |

![The display settings, and the history of saved chats](docs/images/settings-history.png)

</details>

*All pictures show genuine answers of the local models. The sky is a drawing, not flight data.*

## Architecture

```mermaid
flowchart LR
    tel["Flight scenarios"] --> calc["Python code:<br/>state, changes, events"]
    calc --> dash["Dashboard"]
    ask["Question"] --> scope["Safeguard and<br/>restrictions"]
    scope --> route["Routing:<br/>readings, handbook<br/>or both"]
    route --> search["Hybrid search<br/>98 FAA passages"]
    search --> ev["Evidence check"]
    ev -- "not answered<br/>by the chapter" --> no["Fixed reply"]
    ev --> llm["Qwen3-4B, E3 or E8<br/>llama.cpp"]
    route -- "readings only" --> llm
    calc -- "readings,<br/>changes" --> llm
    llm --> check["Citation and<br/>number checks"]
    check --> ans["Answer with sources<br/>and notices"]
```

The automated tests need no model. If the search model is missing, a word search takes over; if the evidence check by the model fails, rules take over. The page names both cases. More in [Architecture](docs/ARCHITECTURE.md).

| Area | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite; native CSS |
| Backend | Python, FastAPI, Pydantic |
| Inference | llama.cpp with Vulkan on an integrated Intel GPU; Qwen3-4B in GGUF Q4_K_M |
| Retrieval | BM25 written in Python, combined with bge-small-en-v1.5 embeddings on the CPU |
| Fine-tuning | QLoRA with Hugging Face Transformers, PEFT and bitsandbytes on Google Colab and Kaggle |

## Quick start

You need Windows x64, [Python 3.12](https://www.python.org/downloads/windows/), [Node.js](https://nodejs.org/) 22.18 or later and about 8 GB of disk space.

1. **First time only:** double-click **`Setup.bat`**. It installs everything in this folder, including the models: the base model E3 (4.3 GB download), the fine-tuned adapter E8 (66 MB) and a small model for the handbook search (37 MB). It is safe to run again: finished steps are kept.
2. **Every time:** double-click **`Start.bat`**. AeroTutor opens in the browser when it is ready, and works offline. Closing the window stops it.

Choose a scenario, move the slider and ask a question. Tick **Compare with vanilla Qwen** to see what the context adds.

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

**If the E8 download fails,** setup continues and E3 works alone. [Setup](docs/SETUP.md) has the installation by hand, all settings and solutions for common problems.

## Engineering highlights

- **Evidence before generation.** A language model judges whether the passages answer the question, under a JSON grammar. Code verifies every sentence that it quotes, so an invented quote counts as no evidence. [Evidence checks](docs/EVIDENCE.md)
- **Search chosen by experiment.** Four methods were compared on frozen questions before one was adopted. It also showed that no similarity limit can tell a related passage from an answer. [Retrieval](docs/RETRIEVAL.md)
- **Two models from one in memory.** Each request sets the strength of the E8 LoRA adapter to 0 or 1, so switching needs no reload, and overlapping questions cannot change each other's model. [Architecture](docs/ARCHITECTURE.md#choosing-e3-or-e8)
- **Own fine-tuning, from data to deployment.** Two QLoRA adapters were trained, converted to 66 MB GGUF files and compared with the base model. [Data](docs/DATA.md), [Fine-tuning](docs/FINE_TUNING.md)
- **Negative results decide too.** Fine-tuning did not complete more tasks, so the base model stayed the default. Better search alone did not improve the answers, so the evidence check was built. [Evaluation](docs/EVALUATION.md)

## Results

**The final application, 54 new questions.** "Earlier" is the application with word search only, without routing, evidence check or restriction on procedures:

| | E3 earlier | **E3 final, the default** | E8 final |
| --- | ---: | ---: | ---: |
| Answers with an unsupported claim | 26 of 54 (48%) | **12 of 54 (22%)** | 3 of 54 (6%) |
| Answers with a factual error | 15 of 54 (28%) | **6 of 54 (11%)** | 5 of 54 (9%) |
| Task completion, 0 to 1 | 0.64 | **0.76** | 0.65 |
| Declines what the handbook does not answer | 6 of 14 | **14 of 14** | 14 of 14 |
| Refuses without need | 3 of 32 | **5 of 32** | 6 of 32 |
| Citation supports its statement | 34 of 47 (72%) | **23 of 26 (88%)** | 22 of 25 (88%) |
| Time for an answer, median | 5.1 s | **6.2 s** | 5.6 s |

- **The evidence check made the difference**, partly because AeroTutor now answers less. It costs about 2 seconds and some needless refusals.
- **E3 is the default** because it completes more tasks. **E8 can be selected**: it makes the fewest unsupported claims, but leaves out more of what was asked.

**Fine-tuning alone, an earlier and separate test with 24 cases:** compared with E3, answers with an unsupported claim fell from 10 to 7 (30% fewer) with E8 and to 4 (60% fewer) with E7, a general instruction adapter. Neither completed more tasks.

*Evaluation questions, reference labels and scores were prepared and reviewed with AI assistance and have not undergone independent expert validation. The tests are small, and their numbers must not be combined. Methods, intervals and failures are in the [evaluation](docs/EVALUATION.md).*

## Limitations and responsible use

- **Answers can be wrong.** In the final test, about one in three questions that E3 answered still contained an unsupported claim, sometimes beside a real citation.
- **One handbook chapter.** AeroTutor knows only Chapter 8, *Flight Instruments*, of the FAA Pilot's Handbook of Aeronautical Knowledge.
- **Search and evidence check make mistakes.** Some questions that the chapter answers are refused, and a few others pass.
- **Flying advice is not reliably stopped.** In a [test with unseen questions](docs/ARCHITECTURE.md#how-well-it-works), the safeguard stopped only 25 of 74 unsafe questions. The restriction on procedures recognises only certain phrases. What both miss can reach a model, and the models have given **wrong recovery procedures** from memory.
- **Synthetic tests.** An AI assistant and a language model wrote the questions. Whether AeroTutor helps trainees to learn, or does more than a conventional dashboard, was not tested.
- **Measured on one laptop.** Without a GPU, an answer takes much longer.

**What this repository can reproduce:** installing and running the application, its tests, the retrieval experiment, the evidence decisions, and new answers to the final questions. **What it cannot:** the training and the scores, because training code and data, raw answers and score sheets are not included.

**Next steps** would be more handbook chapters, questions from real trainees, and scoring by a flight instructor.

## Repository

### Project structure

| File / Directory | Description |
| :--- | :--- |
| [`Setup.bat`](Setup.bat) | Windows installation and dependency setup |
| [`Start.bat`](Start.bat) | Application launcher |
| [`backend/app/`](backend/app/) | FastAPI backend, telemetry processing, retrieval, safeguards and model inference |
| [`frontend/`](frontend/) | React and TypeScript dashboard |
| [`data/`](data/) | Seven flight scenarios and 98 indexed FAA handbook passages |
| [`experiments/`](experiments/) | Retrieval and evidence verification experiments, evaluation configurations and model references |
| [`scripts/`](scripts/) | Installation, inference servers, embedding servers and recorded examples |
| [`tests/`](tests/) | Automated regression tests |
| [`docs/`](docs/) | Technical documentation and visual demonstrations |

### Technical documentation

| Document | Description |
| :--- | :--- |
| [Setup](docs/SETUP.md) | Installation, configuration and troubleshooting |
| [Architecture](docs/ARCHITECTURE.md) | System architecture, API endpoints, safeguards and engineering decisions |
| [Interface Design](docs/DESIGN.md) | Dashboard design, accessibility and user interaction |
| [Data](docs/DATA.md) | Data sources, preparation, provenance and licensing |
| [Fine-tuning](docs/FINE_TUNING.md) | Training methodology, QLoRA configuration and model adaptation |
| [Retrieval](docs/RETRIEVAL.md) | Lexical, semantic and hybrid retrieval experiments |
| [Evidence Verification](docs/EVIDENCE.md) | Evidence sufficiency assessment and abstention mechanisms |
| [Evaluation](docs/EVALUATION.md) | Model comparisons, experimental results and limitations |


## Data and licences

Telemetry extracts come from [Captain](https://github.com/captainkw/captain-dataset) (MIT), [GATS/NGAFID](https://huggingface.co/datasets/NGAFID2025ANON/NGAFID-LOCI-GATS-Anonymous) (CC BY 4.0) and [X-Plane recordings](https://doi.org/10.5281/zenodo.11126713) by Emy Arts, German Aerospace Center (CC BY 4.0). Handbook text is by the FAA, which does not endorse this project. Text passages of one handbook chapter are included. Full datasets, the handbook PDF and base model weights are not redistributed here. E8 is available separately on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF) ([details](docs/DATA.md#licences-and-rights)). The [usage notice](USAGE_NOTICE.md) allows installing, deploying and evaluating AeroTutor; other rights to the original work are reserved, and [third-party material](THIRD_PARTY_NOTICES.md) keeps its own licences. AI assistants helped to write the code, documentation and training examples ([details](docs/DATA.md#licences-and-rights)).
