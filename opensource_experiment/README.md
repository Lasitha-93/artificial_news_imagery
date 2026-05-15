# Artificial News Imagery — Open-Source Experiment

End-to-end pipelines for generating news images using **locally-executed open-source models**, designed to run on a GPU cluster with no external API calls (only `HF_TOKEN` is required for gated models).

---

## Overview

Two pipelines are implemented, both operating over the same 100-record input dataset (`evaluation_sample_100.json`).

### Pipeline 1 — Direct Image Generation

Takes the **original human-written caption** for each news article and generates an image directly.

```
evaluation_sample_100.json
        │
        │  record['caption']
        ▼
 Image Generation Model
        │
        ▼
 output/pipeline1/{source}/images/{dir}/
     model_{model_name}_{original_filename}.jpg
```

### Pipeline 2 — Synthetic Caption → Image Generation

First generates a **synthetic caption** from the article text using a language model, then generates an image from that synthetic caption.

```
evaluation_sample_100.json
        │
        │  record['article_path']  →  scr/input/data/{article_path}
        ▼
 Caption Generation Model (LLM)
        │
        │  output/pipeline2/captions/captions_{cap_model}.json
        ▼
 Image Generation Model
        │
        ▼
 output/pipeline2/images/{source}/images/{dir}/
     model_{img_model}_syn_cap_{cap_model}_{original_filename}.jpg
```

The caption generation uses **8-shot in-context learning** — the model is shown 8 example (article, caption) pairs before being asked to generate a caption for the target article. The few-shot examples are stored with article text embedded inline (`input/in_context_learning_samples_embedded.json`) so the cluster needs no access to the original data files.

---

## Models

### Image Generation (used in both pipelines)

| Script | Model | Pipeline Class | VRAM | Notes |
|--------|-------|---------------|------|-------|
| `blackforest_flux1_dev.py` | `black-forest-labs/FLUX.1-dev` | `FluxPipeline` | ~24 GB | Gated — requires HF_TOKEN |
| `model_stabilityai_xl_base1.py` | `stabilityai/stable-diffusion-xl-base-1.0` | `StableDiffusionXLPipeline` | ~8 GB | Public |
| `model_z_image_turbo.py` | `Tongyi-MAI/Z-Image-Turbo` | `AutoPipelineForText2Image` | ~8 GB | Turbo: 4 steps, no CFG |
| `quen_image.py` | `Qwen/Qwen-Image` | `AutoPipelineForText2Image` | ~8 GB | Gated — requires HF_TOKEN |

### Caption Generation (Pipeline 2 only)

| Script | Model | VRAM | Notes |
|--------|-------|------|-------|
| `caption_model_llama_3_1_8b.py` | `meta-llama/Llama-3.1-8B-Instruct` | ~16 GB | Gated — requires HF_TOKEN |
| `caption_model_deepseek_r1.py` | `deepseek-ai/DeepSeek-R1` | ~1.3 TB | ⚠ **Placeholder** — 671B params, not feasible. Replace `MODEL_ID` with `deepseek-ai/DeepSeek-R1-Distill-Llama-8B` (~16 GB) or `deepseek-ai/DeepSeek-R1-Distill-Qwen-7B` (~14 GB) before running. |

### Model Loading Configuration

All models use `torch_dtype="auto"` and `device_map="auto"` for **automatic cluster-aware device mapping**. This allows pipelines to work seamlessly across different hardware without code changes:
- `torch_dtype="auto"` — automatically selects optimal dtype (bfloat16 on capable GPUs, otherwise float32)
- `device_map="auto"` — intelligently distributes model layers across available GPUs, CPU, and disk as needed

No manual device specification (`.to('cuda')`, `enable_model_cpu_offload()`, etc.) is required.

---

## Directory Structure

```
opensource_experiment/
├── README.md                          ← this file
└── scr/
    ├── .example_env                   ← copy to .env and fill in HF_TOKEN
    ├── requirements.txt
    ├── download_models.py             ← pre-fetch all models before cluster job
    ├── utils/
    │   └── common.py                  ← shared I/O, tracking, and env helpers
    ├── input/
    │   ├── evaluation_sample_100.json ← 100 news records (id, caption, source, paths)
    │   ├── in_context_learning_samples_embedded.json  ← 8 few-shot examples with article text
    │   └── data/
    │       ├── guardian/
    │       │   ├── articles/
    │       │   └── images/
    │       ├── bbc/
    │       ├── usa_today/
    │       └── washington_post/
    ├── pipeline1/
    │   └── image_generation/
    │       ├── blackforest_flux1_dev.py
    │       ├── model_stabilityai_xl_base1.py
    │       ├── model_z_image_turbo.py
    │       └── quen_image.py
    ├── pipeline2/
    │   ├── caption_generation/
    │   │   ├── caption_model_llama_3_1_8b.py
    │   │   └── caption_model_deepseek_r1.py   ← ⚠ placeholder, see Models table
    │   └── image_generation/
    │       ├── blackforest_flux1_dev.py
    │       ├── model_stabilityai_xl_base1.py
    │       ├── model_z_image_turbo.py
    │       └── quen_image.py
    └── output/                        ← created at runtime (git-ignored)
        ├── pipeline1/
        └── pipeline2/
            ├── captions/
            └── images/
```

Progress tracking files and run logs are written under `scr/progress_tracking/` at runtime (also git-ignored). They allow any script to be safely interrupted and resumed — already-processed record IDs are persisted after each image is saved.

---

## Setup

### 1. Clone and create a virtual environment

```bash
git clone <repo-url>
cd artificial_news_imagery/opensource_experiment/scr
python -m venv .venv
# Linux / HPC:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure your Hugging Face token

Several models are gated (FLUX.1-dev, Qwen-Image, Llama-3.1-8B-Instruct). You must accept their terms on the HuggingFace website and then add your token:

```bash
cp .example_env .env
# Edit .env and set:  HF_TOKEN=hf_xxxxxxxxxxxx
```

### 4. Pre-download models (run once on a login node)

Compute nodes on most clusters do not have outbound internet access. Download everything on the login node first:

```bash
# All models
python download_models.py

# Or selectively:
python download_models.py --images-only
python download_models.py --captions-only
```

Models are cached in the default HuggingFace cache (`~/.cache/huggingface/`). The pipeline scripts load from cache and require no internet access.

---

## Running the Pipelines

All commands are run from `scr/` as the working directory.

### Pipeline 1 — Image Generation from original captions

Run each model independently (can run in parallel on separate GPU nodes):

```bash
python pipeline1/image_generation/blackforest_flux1_dev.py
python pipeline1/image_generation/model_stabilityai_xl_base1.py
python pipeline1/image_generation/model_z_image_turbo.py
python pipeline1/image_generation/quen_image.py
```

Output: `output/pipeline1/{source}/images/{dir}/model_{model}_{original}.jpg`

---

### Pipeline 2 — Synthetic caption then image generation

**Step A: Generate synthetic captions** (pick one or both caption models)

```bash
python pipeline2/caption_generation/caption_model_llama_3_1_8b.py
python pipeline2/caption_generation/caption_model_deepseek_r1.py   # replace MODEL_ID first!
```

Each script writes one JSON file: `output/pipeline2/captions/captions_{model}.json`  
Format: `{ "record_id": "generated caption text", ... }`

**Step B: Generate images from synthetic captions**

Set `CAPTION_MODEL` to match the caption model you ran in Step A, then run the image generation scripts:

```bash
# Using Llama captions
CAPTION_MODEL=llama_3_1_8b python pipeline2/image_generation/blackforest_flux1_dev.py
CAPTION_MODEL=llama_3_1_8b python pipeline2/image_generation/model_stabilityai_xl_base1.py
CAPTION_MODEL=llama_3_1_8b python pipeline2/image_generation/model_z_image_turbo.py
CAPTION_MODEL=llama_3_1_8b python pipeline2/image_generation/quen_image.py

# Using DeepSeek captions (after replacing MODEL_ID placeholder)
CAPTION_MODEL=deepseek_r1 python pipeline2/image_generation/blackforest_flux1_dev.py
# ... etc.
```

Output: `output/pipeline2/images/{source}/images/{dir}/model_{img_model}_syn_cap_{cap_model}_{original}.jpg`

> **Windows PowerShell** does not support inline env vars. Use instead:
> ```powershell
> $env:CAPTION_MODEL="llama_3_1_8b"; python pipeline2/image_generation/blackforest_flux1_dev.py
> ```

---

## Resume Safety

Every script persists progress after each record is processed. If a job is interrupted (e.g. cluster wall-time exceeded), simply re-run the same command — already-completed records are skipped. Tracking files live under `scr/progress_tracking/`.

---

## Output Naming Convention

| Pipeline | Filename pattern |
|----------|-----------------|
| Pipeline 1 | `model_{img_model}_{original_filename}.jpg` |
| Pipeline 2 | `model_{img_model}_syn_cap_{cap_model}_{original_filename}.jpg` |

Where `{original_filename}` is the basename of the original news image, preserving traceability back to the source record.
