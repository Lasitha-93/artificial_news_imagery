"""
Pipeline 1 — Image Generation from original captions
Model: Qwen/Qwen-Image  (local GPU inference via diffusers)

NOTE: Qwen/Qwen-Image was used via HF Inference API in the original pipeline.
      The local diffusers pipeline is loaded via AutoPipelineForText2Image.
      Verify that this model supports the text-to-image diffusers interface
      before running at scale.

Input : scr/input/evaluation_sample_100.json  →  record['caption']
Output: scr/output/pipeline1/{source}/images/{dir}/model_quen_image_{orig}.jpg

Run:
    python pipeline1/image_generation/quen_image.py
"""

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
MODEL_ID      = 'Qwen/Qwen-Image'
MODEL_PREFIX  = 'model_quen_image_'
INPUT_JSON    = SRC_ROOT / 'input' / 'evaluation_sample_100.json'
OUTPUT_DIR    = SRC_ROOT / 'output' / 'pipeline1'
TRACKING_FILE = SRC_ROOT / 'progress_tracking' / 'pipeline1' / 'tracking_quen_image.json'
LOG_FILE      = SRC_ROOT / 'progress_tracking' / 'pipeline1' / 'log_quen_image.json'

IMG_HEIGHT           = 1024
IMG_WIDTH            = 1024
NUM_INFERENCE_STEPS  = 30
GUIDANCE_SCALE       = 7.5
# ─────────────────────────────────────────────────────────────────────────────


def load_pipeline():
    token = get_hf_token()
    print(f'Loading {MODEL_ID} ...')
    pipe = AutoPipelineForText2Image.from_pretrained(
        MODEL_ID,
        torch_dtype="auto",
        device_map="auto",
        token=token,
    )
    return pipe


def generate_and_save(pipe, caption, record):
    rel = record['image_path'].lstrip('./')
    orig = Path(rel)
    out_path = OUTPUT_DIR / orig.parent / f'{MODEL_PREFIX}{orig.name}'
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
    records       = load_json_file(INPUT_JSON)
    processed     = load_tracking(TRACKING_FILE)
    log           = load_log(LOG_FILE)
    processed_set = set(processed)

    remaining = [r for r in records if r['id'] not in processed_set]
    print(f'Total: {len(records)} | Done: {len(processed)} | Remaining: {len(remaining)}')

    if not remaining:
        print('All records already processed.')
        return

    pipe = load_pipeline()

    for record in remaining:
        rid     = record['id']
        caption = record['caption']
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
