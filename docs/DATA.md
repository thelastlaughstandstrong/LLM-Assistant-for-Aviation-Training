# Data and rights

What data AeroTutor uses, where it comes from, and what its licences allow. Licence notes are a reading of published terms, not legal advice.

## Data in the application

| Source | Used for | Licence |
| --- | --- | --- |
| [FAA Pilot's Handbook, FAA-H-8083-25C](https://www.faa.gov/regulations_policies/handbooks_manuals/aviation/phak) | Retrieval: [98 text passages](../data/indexes/phak_ch8.json) of Chapter 8 | US Government work; figures excluded, because some are credited to companies |
| [Captain](https://github.com/captainkw/captain-dataset), Kuangwei Hwang, one Cirrus SR22T flight | Three scenarios | [MIT](../data/scenarios/LICENSE-captain-dataset.txt) |
| [GATS (NGAFID)](https://huggingface.co/datasets/NGAFID2025ANON/NGAFID-LOCI-GATS-Anonymous), [ICML 2025 workshop](https://icml.cc/virtual/2025/47472) | Two scenarios | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [X-Plane 737-800 recordings](https://doi.org/10.5281/zenodo.11126713), Emy Arts, German Aerospace Center | One scenario, reported as simulated | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| AeroTutor | One synthetic scenario | [Usage notice](../USAGE_NOTICE.md) |

The seven [scenario files](../data/scenarios/development/) are short extracts with six variables: altitude, indicated airspeed, vertical speed, pitch, roll and heading. Each file names its source, licence, attribution and changes, and contains no position or date.

- **GATS has no timestamps.** Its scenarios use observation numbers, and no elapsed time or rate is stated.
- **X-Plane's "1 Hz" is computer time.** Elapsed time comes from the simulator clock.
- **Changed recordings are labelled,** for example a removed airspeed or a heading that stops refreshing.

## Training data of the adapters

Not included here. The [fine-tuning summary](FINE_TUNING.md) describes the runs.

| Source | E7 | E8 | Licence |
| --- | ---: | ---: | --- |
| [SQuAD 2.0](https://rajpurkar.github.io/SQuAD-explorer/), Rajpurkar, Jia and Liang | 300 | 100 | CC BY-SA 4.0 |
| [Databricks Dolly 15K](https://huggingface.co/datasets/databricks/databricks-dolly-15k) | 200 | 200 | CC BY-SA 3.0 |
| FAA handbook text; eight questions from [ziksy/faa-aviation-training](https://huggingface.co/datasets/ziksy/faa-aviation-training) | – | 36 | US Government work; Apache 2.0, stated by the uploader |
| Telemetry from GATS and X-Plane | – | 53 | CC BY 4.0 |

The wordings of the aviation examples are ChatGPT-assisted and were reviewed by the project owner. Their readings and calculated values come from code. Two earlier dataset versions drafted by Claude were never used for training.

## Licences and rights

| Material | Position |
| --- | --- |
| Original AeroTutor work | [Usage notice](../USAGE_NOTICE.md): installation, deployment and evaluation are allowed, other rights are reserved |
| Software, models and data of others | Their own licences apply ([third-party notices](../THIRD_PARTY_NOTICES.md)) |
| Handbook text | Published by the FAA as a US Government work, for which [US law](https://www.law.cornell.edu/uscode/text/17/105) gives no copyright. For Chapter 8, the handbook credits other companies only for images. The passages contain no images or captions, and the PDF is not redistributed. The FAA had help from a contractor, and other countries may have other rules, so this is a reading and not a clearance. No FAA endorsement is implied |
| E8 adapter | Distributed separately on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF) under the licence stated there. Whether an adapter counts as adapted CC BY-SA material is not settled |
| ChatGPT-assisted wordings | OpenAI's terms forbid use for competing models. A small aviation adapter does not look like one, but this is a reading of the terms, not a clearance |
| Eight FAA questions | Dataset-level attribution. The authors are unknown, and the text may be AI-written |
| AI-assisted code | Claude helped to write the code and documentation. No written clearance from Anthropic exists for its help with the training pipeline |
