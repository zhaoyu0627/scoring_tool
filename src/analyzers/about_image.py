from openai import OpenAI
import os
import re
import base64
import argparse
from PIL import Image
from ..core.models import (
    QWEN_API_BASE,
    QWEN_API_KEY,
    QWEN_MODEL,
    DEEPSEEK_API_BASE,
    DEEPSEEK_API_KEY,
    DEEPSEEK_MODEL,
    TEMPERATURE,
    MAX_NEW_TOKENS,
)


def find_pngs(directory: str):
    files = [f for f in os.listdir(directory) if f.lower().endswith('.png')]

    def key(fname):
        m = re.search(r"(\d+)", fname)
        return (int(m.group(1)) if m else float('inf'), fname)

    files.sort(key=key)
    return [os.path.join(directory, f) for f in files]


def compress_image_to_base64(path: str, quality: int = 30, max_width: int = 640):
    img = Image.open(path)
    w, h = img.size
    if w > max_width:
        img = img.resize((max_width, int(max_width * h / w)), Image.LANCZOS)
    buf = __import__('io').BytesIO()
    img.convert('RGB').save(buf, format='JPEG', quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode('utf-8')


def describe_image(path: str, prompt_text: str = None):
    client = OpenAI(api_key=QWEN_API_KEY, base_url=QWEN_API_BASE)

    img_b64 = compress_image_to_base64(path)
    data_uri = f"data:image/jpeg;base64,{img_b64}"

    system_msg = {
        "role": "system",
        "content": "请严格基于图片中的视觉信息进行描述，避免任何推测或编造。以专业司机视角简要描述道路、车辆、行人、天气与潜在风险点。"
    }
    if not prompt_text:
        raise RuntimeError("prompt_text is required for describe_image (missing prompt设置 for this benchmark)")
    user_msg = {
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": data_uri}},
            {"type": "text", "text": prompt_text},
        ],
    }

    completion = client.chat.completions.create(
        model=QWEN_MODEL, messages=[system_msg, user_msg], temperature=TEMPERATURE, max_tokens=MAX_NEW_TOKENS
    )
    c0 = completion.choices[0]
    if isinstance(c0, dict):
        msg = c0.get('message')
        if isinstance(msg, dict) and 'content' in msg:
            return msg['content']
        return c0.get('text', '')
    # object style
    msg = getattr(c0, 'message', None)
    if msg and hasattr(msg, 'content'):
        return msg.content
    return str(c0)


def summarize_descriptions(items):
    client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_API_BASE)
    numbered = "\n".join([f"{i+1}. {name} -> {desc}" for i, (name, desc) in enumerate(items)])
    system_msg = {
        "role": "system",
        "content": "下面是按顺序的一组图片的逐张描述（文件名 -> 描述）：\n" + numbered + "\n\n请给出两到三句话的整体总结。"
    }
    user_msg = {"role": "user", "content": numbered}

    completion = client.chat.completions.create(model=DEEPSEEK_MODEL, messages=[system_msg, user_msg])
    c0 = completion.choices[0]
    if isinstance(c0, dict):
        msg = c0.get('message')
        if isinstance(msg, dict) and 'content' in msg:
            return msg['content']
        return c0.get('text', '')
    msg = getattr(c0, 'message', None)
    if msg and hasattr(msg, 'content'):
        return msg.content
    return str(c0)


def main():
    p = argparse.ArgumentParser(description='Compress PNGs and use QWEN to describe them')
    p.add_argument('--dir', required=True)
    p.add_argument('--prompt', required=True, help='prompt text to use (benchmark prompt设置)')
    p.add_argument('--quiet', action='store_true', help='suppress printing')
    p.add_argument('--no-summary', action='store_true', help='skip summary')
    p.add_argument('--out', default=None, help='optional json output')
    args = p.parse_args()

    files = find_pngs(args.dir)
    results = []
    for f in files:
        try:
            desc = describe_image(f, prompt_text=args.prompt)
        except Exception as e:
            desc = f"[ERROR] {e}"
        if not args.quiet:
            print(os.path.basename(f), '->', desc)
        results.append((f, desc))

    if not args.no_summary:
        try:
            summary = summarize_descriptions(results)
            if not args.quiet:
                print('\nSummary:\n', summary)
        except Exception as e:
            summary = f"[ERROR] {e}"

    out = {'images': [{'file': os.path.basename(p), 'caption': c} for p, c in results], 'summary': summary}
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        if not args.quiet:
            print(f"Wrote {args.out}")
    return out


if __name__ == '__main__':
    main()