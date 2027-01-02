# Third-party notices

The [usage notice](USAGE_NOTICE.md) covers only original AeroTutor work. The material below belongs to others and stays under their licences.

## Included in this repository

| Material | Files | Licence and credit |
| --- | --- | --- |
| Captain Flight Dataset | `climb-level-off.json`, `heading-not-refreshed.json`, `readings-disagree.json` | MIT, Copyright (c) 2026 Kuangwei Hwang ([licence text](data/scenarios/LICENSE-captain-dataset.txt), [source](https://github.com/captainkw/captain-dataset)) |
| GATS (NGAFID) | `airspeed-lost.json`, `turn-through-north.json` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), NGAFID-LOCI-GATS-Anonymous, ICML 2025 workshop dataset ([source](https://huggingface.co/datasets/NGAFID2025ANON/NGAFID-LOCI-GATS-Anonymous)) |
| X-Plane flight data | `airliner-descent.json` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), Emy Arts, German Aerospace Center, 2024 ([source](https://doi.org/10.5281/zenodo.11126713)) |
| FAA handbook text | [`data/indexes/phak_ch8.json`](data/indexes/phak_ch8.json) | US Government work: *Pilot's Handbook of Aeronautical Knowledge* (FAA-H-8083-25C), Chapter 8, Federal Aviation Administration, 2016 ([source](https://www.faa.gov/regulations_policies/handbooks_manuals/aviation/phak)) |

**Handbook text:** the body text was extracted, split into 98 passages and labelled with its headings and printed pages. Figures and captions were left out. No copyright in this text is claimed. The FAA does not endorse this project.

**Flight scenarios:** the files are in [`data/scenarios/development/`](data/scenarios/development/). **They were changed:** each is a short extract with six variables, converted to one format. `airspeed-lost.json`, `heading-not-refreshed.json` and `readings-disagree.json` also contain deliberate changes, listed under `modifications` in the file. The screenshots in `docs/images/` show these data and short passages from the FAA handbook.

## Downloaded during setup, not included

| Material | Used for | Licence |
| --- | --- | --- |
| [Qwen3-4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF), Alibaba Cloud | Base model | Apache 2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp), build b13368 | Inference server and quantisation | MIT |
| [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5), BAAI, as [GGUF by CompendiumLabs](https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf) | Handbook search by meaning | MIT |
| [AeroTutor E8 adapter](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF) | Aviation model | Stated on its page, with the credits for its training data |
| [FastAPI](https://github.com/fastapi/fastapi), [Pydantic](https://github.com/pydantic/pydantic), [pydantic-settings](https://github.com/pydantic/pydantic-settings) | Backend | MIT |
| [Uvicorn](https://github.com/Kludex/uvicorn), [HTTPX2](https://github.com/pydantic/httpx2) (tests) | Backend | BSD 3-Clause |
| [React](https://github.com/facebook/react), [Vite](https://github.com/vitejs/vite) | Frontend | MIT |
| [TypeScript](https://github.com/microsoft/TypeScript) | Frontend build | Apache 2.0 |

[PyMuPDF](https://github.com/pymupdf/PyMuPDF) (AGPL 3.0 or commercial) extracted the handbook text. It is not part of the application and is only installed by hand, to [repeat the extraction](docs/RETRIEVAL.md#repeat-it).

These packages install further packages with their own licences. The built page in `frontend/dist/` contains React, so its licence notice must stay with any copy of the build.
