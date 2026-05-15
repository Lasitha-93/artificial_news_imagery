"""
Pipeline 2 — Stage B: Image Generation from synthetic captions
Model: Qwen/Qwen-Image  (local GPU inference via diffusers)

NOTE: Qwen/Qwen-Image was used via HF Inference API in the original pipeline.
      Verify local diffusers pipeline support before running at scale.

Input : scr/output/pipeline2/captions/captions_{CAPTION_MODEL}.json
Output: scr/output/pipeline2/images/{source}/images/{dir}/
        model_quen_image_syn_cap_{CAPTION_MODEL}_{orig}.jpg

Run:
    CAPTION_MODEL=deepseek_r1  python pipeline2/image_generation/quen_image.py
    CAPTION_MODEL=llama_3_1_8b python pipeline2/image_generation/quen_image.py
"""

import os
import sys
from pathlib import Path
from diffusers import AutoPipelineForText2Image

SRC_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SRC_ROOT))
from utils.common import (
    load_env, get_hf_token, load_json_file,
    load_tracking, save_tracking, load_log, save_log, log_entry,
)

# ── Config ───────────────────────────────────────────────────────────────────
MODEL_ID     = 'Qwen/Qwen-Image'
IMAGE_PREFIX = 'model_quen_image'

CAPTION_MODEL = os.environ.get('CAPTION_MODEL', 'deepseek_r1')

INPUT_JSON     = SRC_ROOT / 'input' / 'evaluation_sample_100.json'
CAPTIONS_FILE  = SRC_ROOT / 'output' / 'pipeline2' / 'captions' / f'captions_{CAPTION_MODEL}.json'
OUTPUT_DIR     = SRC_ROOT / 'output' / 'pipeline2' / 'images'
TRACKING_FILE  = SRC_ROOT / 'progress_tracking' / 'pipeline2' / 'image_generation' / f'tracking_quen_image-captions_{CAPTION_MODEL}.json'
LOG_FILE       = SRC_ROOT / 'progress_tracking' / 'pipeline2' / 'image_generation' / f'log_quen_image-captions_{CAPTION_MODEL}.json'

IMG_HEIGHT           = 1024
IMG_WIDTH            = 1024
NUM_INFERENCE_STEPS  = 30
GUIDANCE_SCALE       = 7.5
# ─────────────────────────────────────────────────────────────────────────────


def load_pipeline():
    token = get_hf_token()
    print(f'Loading {MODEL_ID} ...')
    return AutoPipelineForText2Image.from_pretrained(
        MODEL_ID,
        torch_dtype="auto",
        device_map="auto",
        token=token,
    )


def generate_and_save(pipe, caption, record):
    model_prefix = f'{IMAGE_PREFIX}_syn_cap_{CAPTION_MODEL}_'
    rel  = record['image_path'].lstrip('./')
    orig = Path(rel)
    out_path = OUTPUT_DIR / orig.parent / f'{model_prefix}{orig.name}'
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f'  Generating: {caption[:70]}...')
    image = pipe(
        caption,
        height=IMG_HEIGHT,
        width=IMG_WIDTH,
        num_inference_steps=NUM_INFERENCE_STEPS,
        guidance_scale=GUIDANCE_SCALE,
    ).images[0]
    image.save(out_path)
    print(f'  Saved: {out_path.relative_to(SRC_ROOT)}')
    return True, 'Success'


def process_all():
    load_env()
    if not CAPTIONS_FILE.exists():
        raise FileNotFoundError(
            f"Captions file not found: {CAPTIONS_FILE}\n"
            f"Run pipeline2/caption_generation/caption_model_{CAPTION_MODEL}.py first."
        )

    records       = load_json_file(INPUT_JSON)
    captions      = load_json_file(CAPTIONS_FILE, default={})
    processed     = load_tracking(TRACKING_FILE)
    log           = load_log(LOG_FILE)
    processed_set = set(processed)

    remaining = [r for r in records if r['id'] not in processed_set and str(r['id']) in captions]
    print(f'Total: {len(records)} | Captions available: {len(captions)} | Done: {len(processed)} | Remaining: {len(remaining)}')

    if not remaining:
        print('All records already processed.')
        return

    pipe = load_pipeline()

    for record in remaining:
        rid     = record['id']
        caption = captions[str(rid)]
        try:
            ok, msg = generate_and_save(pipe, caption, record)
            status = 'Success' if ok else 'Failed'
        except Exception as e:
            ok, msg, status = False, str(e), 'Error'
            print(f'  ERROR on {rid}: {msg}')

        if ok:
            processed.append(rid)
        log = log_entry(log, rid, status, msg)
        save_tracking(TRACKING_FILE, processed)
        save_log(LOG_FILE, log)

    print('Done.')


if __name__ == '__main__':
    process_all()
