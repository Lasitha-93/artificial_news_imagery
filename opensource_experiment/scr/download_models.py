"""
Pre-download all models to the HuggingFace cache before running on compute nodes.

Run this ONCE on a login node (which has internet access):
    python download_models.py

Then run the pipeline scripts on compute nodes (no internet required).
"""

import os
import sys
from pathlib import Path

# Load HF_TOKEN before any HF imports
sys.path.insert(0, str(Path(__file__).parent))
from utils.common import load_env, get_hf_token

load_env()
token = get_hf_token()
os.environ['HF_TOKEN'] = token

# ── Image generation models ─────────────────────────────────────────────────

IMAGE_GEN_MODELS = [
    # (model_id, pipeline_class, requires_token, notes)
    ('black-forest-labs/FLUX.1-dev',               'FluxPipeline',                      True,  'FLUX.1-dev — gated, ~24GB VRAM'),
    ('stabilityai/stable-diffusion-xl-base-1.0',   'StableDiffusionXLPipeline',         False, 'SDXL base — ~8GB VRAM'),
    ('Tongyi-MAI/Z-Image-Turbo',                    'AutoPipelineForText2Image',         False, 'Z-Image-Turbo — SDXL-based turbo'),
    ('Qwen/Qwen-Image',                             'AutoPipelineForText2Image',         False, 'Qwen-Image — verify local pipeline support'),
]

# ── Caption generation models ────────────────────────────────────────────────

CAPTION_MODELS = [
    # (model_id, requires_token, notes)
    # NOTE: DeepSeek-R1 is 671B — not feasible without extreme hardware.
    # Replace with a distilled variant once GPU specs are confirmed, e.g.:
    #   deepseek-ai/DeepSeek-R1-Distill-Llama-8B   (~16GB VRAM, A100 40GB)
    #   deepseek-ai/DeepSeek-R1-Distill-Qwen-7B    (~14GB VRAM)
    ('deepseek-ai/DeepSeek-R1',           False, 'PLACEHOLDER — 671B, replace with distilled version'),
    ('meta-llama/Llama-3.1-8B-Instruct',  True,  'Llama 3.1 8B — gated, ~16GB VRAM'),
]


def download_image_gen_models():
    from diffusers import (
        FluxPipeline, StableDiffusionXLPipeline, AutoPipelineForText2Image
    )

    pipeline_map = {
        'FluxPipeline': FluxPipeline,
        'StableDiffusionXLPipeline': StableDiffusionXLPipeline,
        'AutoPipelineForText2Image': AutoPipelineForText2Image,
    }

    for model_id, cls_name, needs_token, notes in IMAGE_GEN_MODELS:
        print(f"\n[IMAGE GEN] {model_id}  ({notes})")
        kw = {'token': token} if needs_token else {}
        try:
            cls = pipeline_map[cls_name]
            _ = cls.from_pretrained(model_id, **kw)
            print(f"  ✓ Downloaded / cached")
        except Exception as e:
            print(f"  ✗ Failed: {e}")


def download_caption_models():
    from transformers import AutoTokenizer, AutoModelForCausalLM

    for model_id, needs_token, notes in CAPTION_MODELS:
        print(f"\n[CAPTION] {model_id}  ({notes})")
        if 'DeepSeek-R1' in model_id and 'Distill' not in model_id:
            print("  ⚠  Skipping full DeepSeek-R1 (671B placeholder). "
                  "Replace MODEL_ID in caption scripts with a distilled variant first.")
            continue
        kw = {'token': token} if needs_token else {}
        try:
            AutoTokenizer.from_pretrained(model_id, **kw)
            AutoModelForCausalLM.from_pretrained(model_id, **kw)
            print(f"  ✓ Downloaded / cached")
        except Exception as e:
            print(f"  ✗ Failed: {e}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Pre-download all models')
    parser.add_argument('--images-only',   action='store_true')
    parser.add_argument('--captions-only', action='store_true')
    args = parser.parse_args()

    if not args.captions_only:
        download_image_gen_models()
    if not args.images_only:
        download_caption_models()

    print("\nAll downloads complete. You can now run on compute nodes offline.")
