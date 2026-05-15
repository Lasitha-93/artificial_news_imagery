"""
Pipeline 2 — Stage A: Caption Generation from article text
Model: meta-llama/Llama-3.1-8B-Instruct  (local GPU inference via transformers)

Requires HF_TOKEN with access accepted at:
  https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct

Input : scr/input/evaluation_sample_100.json  →  record['article_path']
        scr/input/data/{article_path}          →  article text
Output: scr/output/pipeline2/captions/captions_llama_3_1_8b.json

Run:
    python pipeline2/caption_generation/caption_model_llama_3_1_8b.py
"""

import re
import sys
import torch
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForCausalLM

SRC_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SRC_ROOT))
from utils.common import (
    load_env, get_hf_token, load_json_file, save_json_file,
    load_tracking, save_tracking, load_log, save_log, log_entry,
    load_few_shot_examples,
)

# ── Config ───────────────────────────────────────────────────────────────────
MODEL_ID       = 'meta-llama/Llama-3.1-8B-Instruct'
INPUT_JSON     = SRC_ROOT / 'input' / 'evaluation_sample_100.json'
INPUT_DATA_DIR = SRC_ROOT / 'input' / 'data'
RESULTS_FILE   = SRC_ROOT / 'output' / 'pipeline2' / 'captions' / 'captions_llama_3_1_8b.json'
TRACKING_FILE  = SRC_ROOT / 'progress_tracking' / 'pipeline2' / 'caption_generation' / 'tracking_llama_3_1_8b.json'
LOG_FILE       = SRC_ROOT / 'progress_tracking' / 'pipeline2' / 'caption_generation' / 'log_llama_3_1_8b.json'

MAX_NEW_TOKENS = 256
TEMPERATURE    = 0.2
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_INSTRUCTION = (
    "You are a professional photojournalism editor for a major news organization. "
    "Your task is to analyze news articles and generate a single, "
    "descriptive complete caption that accurately represents the visual narrative of the story "
    "AS IF A PHOTOGRAPH IS TAKEN AT THE LOCATION mentioned in the article, "
    "strictly explaining the relevant entities and their interactions as someone would VISUALLY see, "
    "only using one sentence. "
    "The caption must be suitable for generating a high-quality, photorealistic image. "
    "Focus on the core action of the article, key subjects, and setting. Avoid opinions or fluff. "
    "The caption context should be within the bounds of the article text. "
    "ONLY return the generated caption — no explanation, no commentary."
)


def load_model():
    token = get_hf_token()
    print(f'Loading tokenizer for {MODEL_ID} ...')
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, token=token)
    print(f'Loading model {MODEL_ID} ...')
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        torch_dtype="auto",
        device_map="auto",
        token=token,
    )
    model.eval()
    return tokenizer, model


def build_prompt(article_text, few_shot_examples):
    parts = ['### FEW-SHOT EXAMPLES FOR CONTEXT:\n']
    for i, ex in enumerate(few_shot_examples):
        parts.append(f'EXAMPLE {i + 1}')
        parts.append(f'ARTICLE: {ex["article_text"]}')
        parts.append(f'TARGET CAPTION: {ex["actual_caption"]}\n---\n')
    parts.append('### TASK: GENERATE A CAPTION FOR THE NEW ARTICLE BELOW')
    parts.append(article_text)
    parts.append('\nFINAL JOURNALISTIC CAPTION:')
    return '\n'.join(parts)


def extract_caption(text):
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
    m = re.search(r'\*\*(.+?)\*\*', text, re.DOTALL)
    if m:
        return ' '.join(m.group(1).split())
    if 'caption is:' in text.lower():
        parts = re.split(r'caption is:', text, flags=re.IGNORECASE)
        if len(parts) > 1:
            return ' '.join(parts[1].strip().split('\n')[0].split())
    return ' '.join(text.split())


def generate_caption(tokenizer, model, article_text, few_shot_examples):
    prompt = build_prompt(article_text, few_shot_examples)
    messages = [
        {'role': 'system', 'content': SYSTEM_INSTRUCTION},
        {'role': 'user',   'content': prompt},
    ]
    inputs = tokenizer.apply_chat_template(
        messages,
        return_tensors='pt',
        add_generation_prompt=True,
    ).to(model.device)

    with torch.no_grad():
        output_ids = model.generate(
            inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            temperature=TEMPERATURE,
            do_sample=True,
            pad_token_id=tokenizer.eos_token_id,
        )
    response = tokenizer.decode(
        output_ids[0][inputs.shape[1]:],
        skip_special_tokens=True,
    )
    return extract_caption(response)


def process_all():
    load_env()
    records       = load_json_file(INPUT_JSON)
    processed     = load_tracking(TRACKING_FILE)
    results       = load_json_file(RESULTS_FILE, default={})
    log           = load_log(LOG_FILE)
    processed_set = set(processed)

    few_shot = load_few_shot_examples()
    remaining = [r for r in records if r['id'] not in processed_set]
    print(f'Total: {len(records)} | Done: {len(processed)} | Remaining: {len(remaining)}')

    if not remaining:
        print('All records already processed.')
        return

    tokenizer, model = load_model()

    for record in remaining:
        rid          = record['id']
        article_rel  = record['article_path'].lstrip('./')
        article_path = INPUT_DATA_DIR / article_rel

        try:
            article_text = article_path.read_text(encoding='utf-8')
            caption      = generate_caption(tokenizer, model, article_text, few_shot)
            print(f'  [{rid}] {caption[:80]}')
            results[str(rid)] = caption
            processed.append(rid)
            log = log_entry(log, rid, 'Success', caption[:100])
        except Exception as e:
            print(f'  ERROR on {rid}: {e}')
            log = log_entry(log, rid, 'Error', str(e))

        save_json_file(RESULTS_FILE, results)
        save_tracking(TRACKING_FILE, processed)
        save_log(LOG_FILE, log)

    print('Done.')


if __name__ == '__main__':
    process_all()
