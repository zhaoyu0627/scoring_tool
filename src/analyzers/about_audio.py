#!/usr/bin/env python3
from openai import OpenAI
import os
import subprocess
import hashlib
import base64
import json
import requests
import sys
import tempfile
from ..core.models import (
    QWEN_API_BASE,
    QWEN_API_KEY,
    QWEN_MODEL,
)


# 视频配置
scale = 0.5
fps = 6
bitrate = '500k'
MAX_DATA_URI_BYTES = 10_485_760

ffmpeg_exe = "ffmpeg"


def run_cmd(cmd):
    subprocess.run(cmd, check=True)


def transcode_to_file(infile, outfile, scale_factor=scale, target_fps=fps, bitrate_str=bitrate):
    scale_expr = f"scale=trunc(iw*{scale_factor}/2)*2:trunc(ih*{scale_factor}/2)*2"
    cmd = [
        ffmpeg_exe, "-y", "-i", infile,
        "-vf", scale_expr,
        "-r", str(target_fps),
        "-b:v", bitrate_str,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        outfile
    ]
    run_cmd(cmd)


def encode_file_b64(path):
    with open(path, 'rb') as f:
        return base64.b64encode(f.read()).decode('utf-8')


def post_payload(payload):
    headers = {"Authorization": f"Bearer {QWEN_API_KEY}", "Content-Type": "application/json"}
    url = QWEN_API_BASE.rstrip('/') + '/chat/completions'
    r = requests.post(url, headers=headers, json=payload, timeout=300)
    r.raise_for_status()
    return r.json()


def extract_content_from_response(j: dict) -> str:
    if not isinstance(j, dict):
        return ''
    if 'choices' in j and isinstance(j['choices'], list) and len(j['choices']) > 0:
        c = j['choices'][0]
        if isinstance(c, dict):
            msg = c.get('message')
            if isinstance(msg, dict) and 'content' in msg:
                return msg['content']
            if 'text' in c:
                return c['text']
    return str(j)


def get_video_duration(path):
    try:
        out = subprocess.check_output([ffmpeg_exe, '-i', path], stderr=subprocess.STDOUT, text=True)
    except subprocess.CalledProcessError as e:
        out = e.output
    dur = 0.0
    for line in out.splitlines():
        if 'Duration' in line:
            try:
                ts = line.split('Duration:')[1].split(',')[0].strip()
                h, m, s = ts.split(':')
                dur = float(h) * 3600 + float(m) * 60 + float(s)
            except Exception:
                dur = 0.0
            break
    return dur


def extract_frames_as_datauris(video_path, n_frames=8):
    dur = get_video_duration(video_path)
    items = []
    for i in range(n_frames):
        t = (i + 1) * (dur / (n_frames + 1)) if dur > 0 else i
        out_jpg = os.path.abspath(f'frame_for_api_{i}.jpg')
        run_cmd([ffmpeg_exe, '-y', '-ss', str(t), '-i', video_path, '-frames:v', '1', '-q:v', '2', out_jpg])
        with open(out_jpg, 'rb') as f:
            img_b = f.read()
        img_b64 = base64.b64encode(img_b).decode('utf-8')
        data_uri = f"data:image/jpeg;base64,{img_b64}"
        items.append((out_jpg, data_uri))
    return items


def analyze_video(out_path, user_text: str = None):
    video_bytes = os.path.getsize(out_path)

    if user_text is None:
        raise RuntimeError("user_text is required for analyze_video (missing prompt设置 for this benchmark)")

    video_b64 = encode_file_b64(out_path)
    if video_bytes <= MAX_DATA_URI_BYTES and len(video_b64) <= MAX_DATA_URI_BYTES:
        payload = {
            "model": QWEN_MODEL,
            "messages": [
                {"role": "system", "content": "你是一个严格的视觉分析助手，只根据画面可见内容回答。不要推断或编造事实。"},
                {"role": "user", "content": [
                    {"type": "video_url", "video_url": {"url": f"data:video/mp4;base64,{video_b64}"}, "fps": 0.5},
                    {"type": "text", "text": user_text}
                ]}
            ],
            "modalities": ["text"],
        }
        j = post_payload(payload)
        return ("video", extract_content_from_response(j))

    # 转码更小的视频
    tf_small = tempfile.NamedTemporaryFile(delete=False, suffix='.mp4')
    small_out = tf_small.name
    tf_small.close()
    transcode_to_file(out_path, small_out, scale_factor=0.4, target_fps=6, bitrate_str='300k')
    small_b64 = encode_file_b64(small_out)
    if os.path.getsize(small_out) <= MAX_DATA_URI_BYTES and len(small_b64) <= MAX_DATA_URI_BYTES:
        payload = {
            "model": QWEN_MODEL,
            "messages": [
                {"role": "system", "content": "你是一个严格的视觉分析助手，只根据画面可见内容回答。不要推断或编造事实。"},
                {"role": "user", "content": [
                    {"type": "video_url", "video_url": {"url": f"data:video/mp4;base64,{small_b64}"}, "fps": 0.5},
                    {"type": "text", "text": user_text}
                ]}
            ],
            "modalities": ["text"],
        }
        j = post_payload(payload)
        content = extract_content_from_response(j)
        try:
            os.remove(small_out)
        except Exception:
            pass
        return ("small_video", content)

    # 提取若干帧图片
    items = extract_frames_as_datauris(out_path, n_frames=8)
    img_items = []
    for path, data_uri in items:
        img_items.append({"type": "image_url", "image_url": {"url": data_uri}})
    payload = {
        "model": QWEN_MODEL,
        "messages": [
            {"role": "system", "content": "你是一个严格的视觉分析助手，只根据画面可见内容回答。不要推断或编造事实。"},
            {"role": "user", "content": img_items + [{"type": "text", "text": "请基于以上若干帧的整体画面做出简要专业描述（2-3句），并说明不确定项。"}]}
        ],
        "modalities": ["text"],
    }
    j = post_payload(payload)
    content = extract_content_from_response(j)
    try:
        os.remove(small_out)
    except Exception:
        pass
    for path, _ in items:
        try:
            os.remove(path)
        except Exception:
            pass

    return ("frames", content)


def main():
    import argparse
    p.add_argument('--input', required=True, help='input mp4 path')
    p.add_argument('--input', default=input_path, help='input mp4 path')
    p.add_argument('--prompt', required=True, help='prompt text to use (benchmark prompt设置)')
    p.add_argument('--quiet', action='store_true', help='suppress printing')
    args = p.parse_args()

    if not os.path.exists(args.input):
        if not args.quiet:
            print(f'[ERROR] 输入视频不存在: {args.input}')
        return 1

    with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as tf:
        tmp_out = tf.name
    try:
        transcode_to_file(args.input, tmp_out, scale_factor=scale, target_fps=fps, bitrate_str=bitrate)
        method, text = analyze_video(tmp_out, user_text=args.prompt)
        if not args.quiet:
            print(method)
            print(text)
        return (method, text)
    finally:
        try:
            if os.path.exists(tmp_out):
                os.remove(tmp_out)
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    main()

