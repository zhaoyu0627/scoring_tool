# 默认配置（也可通过环境变量覆盖）
QWEN_API_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_API_KEY = "YOUR_KEY_HERE"  # 请替换为你的实际 API Key
QWEN_MODEL = "qwen3-vl-plus"
DEEPSEEK_API_BASE = "https://api.deepseek.com/v1"
DEEPSEEK_API_KEY = "YOUR_KEY_HERE"  # 请替换为你的实际 API Key
DEEPSEEK_MODEL = "deepseek-chat"

# 生成控制（可按需调整）
TEMPERATURE = 0.2  # 建议在 0.1-0.3 之间以降低发散
MAX_NEW_TOKENS = 150  # 限制模型输出长度，避免过度扩展

# Prompt mapping from CSV (编号 -> prompt设置)
import csv
from pathlib import Path

_PROMPT_MAP = {}
_csv_path = Path(__file__).parent.parent / 'Preprocessing' / 'Benchmark.csv'
if _csv_path.exists():
    try:
        with _csv_path.open('r', encoding='utf-8') as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                key = row.get('编号') or row.get('\ufeff编号')
                prompt = row.get('prompt设置')
                if key and prompt:
                    try:
                        _PROMPT_MAP[int(key)] = prompt.strip()
                    except Exception:
                        pass
    except Exception:
        _PROMPT_MAP = {}


def get_prompt_for_id(idx: int):
    return _PROMPT_MAP.get(int(idx))

