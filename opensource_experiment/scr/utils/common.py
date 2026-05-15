"""
Shared utilities for all pipeline scripts.
Handles .env loading, JSON I/O, and progress tracking.
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv

# scr/ root = two levels up from this file (utils/common.py)
SRC_ROOT = Path(__file__).resolve().parents[1]


def load_env():
    """Load .env from scr/ root. Safe to call multiple times."""
    env_path = SRC_ROOT / '.env'
    if not env_path.exists():
        raise FileNotFoundError(
            f".env not found at {env_path}\n"
            "Copy .example_env to .env and fill in your HF_TOKEN."
        )
    load_dotenv(env_path, override=False)


def get_hf_token():
    """Return HF_TOKEN from environment, raising clearly if missing."""
    token = os.environ.get('HF_TOKEN')
    if not token:
        load_env()
        token = os.environ.get('HF_TOKEN')
    if not token:
        raise ValueError(
            "HF_TOKEN is not set. "
            "Copy .example_env to .env and add your Hugging Face token."
        )
    return token


def load_json_file(path, default=None):
    if default is None:
        default = []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError:
        return default


def save_json_file(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


def load_tracking(path):
    """Load list of already-processed IDs."""
    return load_json_file(path, default=[])


def save_tracking(path, ids):
    save_json_file(path, ids)


def load_log(path):
    """Load {id: {status, message}} log dict."""
    return load_json_file(path, default={})


def save_log(path, log):
    save_json_file(path, log)


def log_entry(log, record_id, status, message):
    log[str(record_id)] = {'status': status, 'message': message}
    return log


def load_few_shot_examples(samples_file=None):
    """
    Load the embedded in-context learning samples.
    Returns list of {article_text, actual_caption} dicts.
    """
    if samples_file is None:
        samples_file = SRC_ROOT / 'input' / 'in_context_learning_samples_embedded.json'
    samples = load_json_file(samples_file, default=[])
    result = []
    for r in samples:
        if r.get('article_text') and r.get('caption'):
            result.append({
                'article_text': r['article_text'],
                'actual_caption': r['caption']
            })
    print(f"Loaded {len(result)} few-shot examples")
    return result
