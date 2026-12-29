# Fine-tuning summary

How two QLoRA adapters for Qwen3-4B were made. Their effect on answers is in the [evaluation summary](EVALUATION.md).

> **This is a summary, not a recipe.** The training notebooks, dataset preparation, training examples and full run records are not in this repository, so the training cannot be reproduced from it alone. The trained E8 adapter and its run record are on [Hugging Face](https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF).

## Aim

> Does parameter-efficient fine-tuning improve how AeroTutor uses evidence and recognises insufficient evidence, compared with the same model without it?

Fine-tuning targets **behaviour, not facts**. Facts come from retrieval and numbers from code, because teaching new facts by fine-tuning is linked to more hallucination ([Gekhman et al.](https://arxiv.org/abs/2405.05904)).

| Adapter | Question | Examples |
| --- | --- | --- |
| **E7**, general | Does practice in judging evidence transfer to telemetry questions? | 500: SQuAD 2.0 and Dolly 15K |
| **E8**, aviation | Do aviation examples with telemetry and citations help more? | 389: 300 general, 36 FAA, 53 telemetry |

Both start from the original Qwen3-4B weights. E8 does not continue from E7. The sources are listed in [Data](DATA.md#training-data-of-the-adapters).

## Configuration

| Setting | Value |
| --- | --- |
| Base model | Qwen3-4B, revision `1cfa9a72`, Apache 2.0 |
| Method | Supervised fine-tuning with QLoRA; loss on answer tokens only |
| Quantisation in training | 4-bit NF4 with double quantisation |
| LoRA | Rank 16, alpha 16, dropout 0.05, on all attention and feed-forward layers (33 million parameters) |
| Optimisation | Learning rate 2e-4, 10% warm-up, cosine decay, 8 examples per update, 3 epochs |
| Checkpoint | Lowest validation loss |
| Software | Transformers 5.24.1, PEFT 0.22.0, bitsandbytes 0.51.0, Accelerate 1.16.0 |
| Hardware | One free NVIDIA T4: Google Colab (E7), Kaggle (E8) |

These are common starting values, not the result of a search.

## From training to the application

```mermaid
flowchart LR
    data["Checked examples"] --> gpu["QLoRA training<br/>Colab or Kaggle T4"]
    gpu --> peft["PEFT adapter"]
    peft --> gguf["GGUF adapter, 66 MB<br/>llama.cpp converter"]
    gguf --> check["Local checks"]
    check --> serve["llama.cpp:<br/>Q4_K_M base model<br/>+ adapter"]
```

**Quantisation differs on purpose.** Training uses NF4, and local inference uses GGUF Q4_K_M, which fits the laptop (2.5 GB). The adapter stays separate, so one loaded base model serves both E3 and E8.

## Training results

| | E7 | E8 |
| --- | ---: | ---: |
| Training and validation examples | 500 and 60 | 389 and 78 |
| Validation loss by epoch | 0.608, **0.566**, 0.587 | 0.851, **0.805**, 0.829 |
| Training time | Not recorded: the run was resumed | 1,587 s |

| E7 | E8 |
| --- | --- |
| ![Loss of E7](images/loss-e7.svg) | ![Loss of E8](images/loss-e8.svg) |

The two runs use different validation examples, so their losses cannot be compared. In both, the loss rises in epoch 3, so the checkpoint of epoch 2 was kept. **Loss is not answer quality:** it measures how well the model predicts the reference words.

**Local checks.** For both adapters, prompts give the same tokens locally as in training, and answers with the adapter switched off equal those of the base model. For E8, only 4 of 12 local answers matched those on the training platform word for word, and 4 differed in content. The likely reason is the different 4-bit format of the base model, which was not tested. All evaluations use the local model, because the application does too.

## What was learned

- **E7** became brief and more cautious. It stopped citing, and it did not read telemetry better.
- **E8** cites again, but learned the *form* of careful answers more than the skill. It attaches citations that do not fit and doubts readings that are there.
- **89 aviation examples are too few** to show reliable telemetry reasoning. More examples where a passage is *not* relevant, and training with the application's system prompt, are the first changes to try.

## Limitations

- One run for each adapter, without a hyperparameter search.
- The training inputs have no system prompt, unlike the application.
- E7 is not published. Licence duties for sharing adapters are [not settled](DATA.md#licences-and-rights).
