import os
import re
import json
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

from ..analyzers.about_image import find_pngs, describe_image, summarize_descriptions
from ..analyzers.about_audio import analyze_video
from ..analyzers.get_score import score_text, score_xosc
from .models import get_prompt_for_id


def find_benchmarks(root: str):
    items = [p for p in os.listdir(root) if os.path.isdir(os.path.join(root, p)) and re.match(r'^benchmark_\d+$', p)]
    items.sort(key=lambda n: int(re.search(r'\d+', n).group(0)))
    return [os.path.join(root, p) for p in items]


def avg_middle_three(scores):
    if len(scores) < 3:
        return None
    s = sorted(scores)
    if len(s) <= 2:
        return None
    mid = s[1:-1]
    return sum(mid) / len(mid)


def run_scores(func, *args):
    vals = []
    for _ in range(5):
        res = func(*args)
        sc = res.get('score') if isinstance(res, dict) else None
        try:
            scn = int(sc)
            vals.append(scn)
        except Exception as e:
            print(f"Error converting score to int: {e}")
    return avg_middle_three(vals)


def process_benchmark(path: str, pbar=None):
    name = os.path.basename(path)

    # determine benchmark-specific prompt
    prompt = None
    try:
        idx = int(re.search(r"(\d+)", name).group(1))
        prompt = get_prompt_for_id(idx)
        if prompt is None:
            raise RuntimeError(f"No prompt found for benchmark id {idx} in Preprocessing/Benchmark.csv")
    except Exception as e:
        raise e

    # image summary
    color_dir = os.path.join(path, 'Color')
    image_summary = ''
    if os.path.isdir(color_dir):
        pngs = find_pngs(color_dir)
        items = []
        for p in pngs:
            desc = describe_image(p, prompt_text=prompt)
            items.append((os.path.basename(p), desc))
        if items:
            image_summary = summarize_descriptions(items)

    mp4_file = None
    for f in os.listdir(path):
        if f.lower().endswith('.mp4'):
            mp4_file = os.path.join(path, f)
            break
    audio_text = ''
    audio_method = None
    if mp4_file:
        try:
            audio_method, audio_text = analyze_video(mp4_file, user_text=prompt)
        except Exception as e:
            audio_text = f"[ERROR] {e}"

    xosc_file = None
    for f in os.listdir(path):
        if f.lower().endswith('.xosc'):
            xosc_file = os.path.join(path, f)
            break

    criteria = '按道路安全性打分，0-100，考虑风险点、车辆与行人及道路状况。'

    results = {'image_score': None, 'audio_score': None, 'xosc_score': None}
    tasks = []
    if image_summary:
        tasks.append(('image', lambda: run_scores(score_text, image_summary, criteria)))
    if audio_text:
        tasks.append(('audio', lambda: run_scores(score_text, audio_text, criteria)))
    if xosc_file:
        tasks.append(('xosc', lambda: run_scores(score_xosc, xosc_file, criteria)))

    if pbar is not None:
        pbar.total = len(tasks)

    with ThreadPoolExecutor(max_workers=3) as ex:
        futures = {ex.submit(func): key for key, func in tasks}
        for fut in as_completed(futures):
            key = futures[fut]
            val = fut.result()
            results[key + '_score'] = val
            if pbar is not None:
                pbar.update(1)

    return {
        'benchmark': name,
        'image_score': results['image_score'],
        'audio_score': results['audio_score'],
        'xosc_score': results['xosc_score'],
        'audio_method': audio_method,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', required=True)
    p.add_argument('--out', default=None, help='optional output file (JSON or CSV)')
    p.add_argument('--format', choices=['json', 'csv'], default='json', help='output format when --out is set')
    p.add_argument('--quiet', action='store_true', help='suppress per-benchmark printing')
    args = p.parse_args()

    benches = find_benchmarks(args.root)
    if not benches:
        print(f"No benchmark_* directories found under {args.root}")
        return

    results = []
    outer = tqdm(total=len(benches), desc='benchmarks', position=0)
    for b in benches:
        name = os.path.basename(b)
        inner = tqdm(total=0, desc=name, position=1, leave=False)
        item = process_benchmark(b, pbar=inner)
        inner.close()
        if not args.quiet and args.out is None:
            print(json.dumps(item, ensure_ascii=False))
        results.append(item)
        outer.update(1)

    # if out file requested, write consolidated results
    if args.out:
        if args.format == 'json':
            with open(args.out, 'w', encoding='utf-8') as fh:
                json.dump(results, fh, ensure_ascii=False, indent=2)
        else:
            import csv
            keys = ['benchmark', 'image_score', 'audio_score', 'xosc_score', 'audio_method']
            with open(args.out, 'w', encoding='utf-8', newline='') as fh:
                w = csv.DictWriter(fh, fieldnames=keys)
                w.writeheader()
                for r in results:
                    w.writerow({k: r.get(k) for k in keys})


if __name__ == '__main__':
    main()
