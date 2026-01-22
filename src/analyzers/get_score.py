import os
import json
import re
import argparse
import requests
from typing import Tuple, Dict
from ..core.models import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL


def _post_deepseek(messages: list) -> str:
    url = DEEPSEEK_API_BASE.rstrip('/') + '/chat/completions'
    headers = {"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": DEEPSEEK_MODEL, "messages": messages}
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    r.raise_for_status()
    j = r.json()
    if 'choices' in j and len(j['choices']) > 0:
        c = j['choices'][0]
        if isinstance(c, dict):
            msg = c.get('message')
            if isinstance(msg, dict) and 'content' in msg:
                return msg['content']
            if 'text' in c:
                return c['text']
    return ''


def _extract_json(s: str) -> Dict:
    # extract first JSON object-like substring
    m = re.search(r'\{.*?\}', s, re.S)
    if not m:
        # try to find a number
        mnum = re.search(r'(-?\d+)', s)
        if mnum:
            return {"score": int(mnum.group(1)), "note": s.strip()}
        return {"score": None, "note": s.strip()}
    js = m.group(0)
    try:
        return json.loads(js)
    except Exception:
        # attempt to fix trailing commas etc by simple replacements
        try:
            cleaned = re.sub(r',\s*}', '}', js)
            cleaned = re.sub(r',\s*\]', ']', cleaned)
            return json.loads(cleaned)
        except Exception:
            return {"score": None, "note": s.strip()}


def score_text(text: str, criteria: str = None) -> Dict:
    system = {
        "role": "system",
        "content": (
            "你是一个基于给定评分标准的评估器。请根据评分标准给出一个 0-100 的整数分数，并返回 JSON 格式：{\"score\": <int>, \"note\": <string>}。")
    }
    if criteria:
        user_content = f"评分标准：{criteria}\n\n请根据下列文本评分并返回 JSON：\n{text}"
    else:
        user_content = f"请根据下列文本评分并返回 JSON：\n{text}"
    user = {"role": "user", "content": user_content}
    resp = _post_deepseek([system, user])
    return _extract_json(resp)


def score_xosc(xosc_path: str, criteria: str = None) -> Dict:
    with open(xosc_path, 'r', encoding='utf-8') as fh:
        content = fh.read()
    system = {
        "role": "system",
        "content": (
            "你是一个基于给定评分标准的评估器。请根据评分标准给出一个 0-100 的整数分数，并返回 JSON 格式：{\"score\": <int>, \"note\": <string>}。")
    }
    if criteria:
        user_content = f"评分标准：{criteria}\n\n以下是 xosc 文件内容，请基于其场景信息评分并返回 JSON：\n{content}"
    else:
        user_content = f"以下是 xosc 文件内容，请基于其场景信息评分并返回 JSON：\n{content}"
    user = {"role": "user", "content": user_content}
    resp = _post_deepseek([system, user])
    return _extract_json(resp)


def main():
    p = argparse.ArgumentParser(description='Get score via Deepseek from text or xosc')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--text', help='text to score')
    g.add_argument('--xosc', help='path to .xosc file to score')
    p.add_argument('--criteria', help='optional scoring criteria')
    p.add_argument('--quiet', action='store_true', help='suppress printing')
    args = p.parse_args()

    if args.text:
        out = score_text(args.text, criteria=args.criteria)
    else:
        out = score_xosc(args.xosc, criteria=args.criteria)

    if not args.quiet:
        print(json.dumps(out, ensure_ascii=False))
    return out


if __name__ == '__main__':
    main()
