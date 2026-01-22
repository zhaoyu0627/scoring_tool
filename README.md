# Scoring Tool

这是一个轻量的评分框架，用于批量处理若干 `benchmark_*` 文件夹中的三类数据：
- `Color` 文件夹（多张 `.png` 图片）
- `.mp4` 视频文件
- `.xosc` 场景描述文件

## 主要功能
- 按 `benchmark_N` 遍历目录，按编号顺序处理每个 benchmark
- 对 `Color` 中图片逐张降质并发送给视觉大模型（QWEN），按序获得逐图描述并合成摘要
- 对 `.mp4` 进行降质/转码或提取关键帧并发送给视觉大模型（QWEN），获得视频描述
- 使用文本或 `.xosc` 内容调用 Deepseek/兼容模型做评分（多次取平均去极值），输出最终分数
- 提供简洁 CLI（`src.core.score`）并显示进度条（整体 benchmark 进度 + 每个 benchmark 的 3 项进度）

## 仓库结构（关键信息）
```
scoring_tool/
├─ src/
│  ├─ analyzers/        # 图像/音视频/评分器实现（about_image, about_audio, get_score）
│  ├─ core/             # 核心逻辑（models, score）
│  └─ Preprocessing/    # Benchmark.csv（编号->prompt设置）
├─ run/                 # 旧的直接脚本接口（兼容）
├─ main.py              # 项目入口（简易 shim，调用 src.core.score）
├─ requirements.txt
└─ README.md
```

## 先决条件
- Python 3.8+
- 系统需安装 `ffmpeg`（用于视频转码与抽帧），并保证 `ffmpeg` 在 PATH 中可执行。

## 安装（在项目根运行）
1. 创建虚拟环境并激活（PowerShell） :
```powershell
python -m venv .venv
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process -Force
. .\.venv\Scripts\Activate.ps1
```
2. 安装 Python 依赖 :
```powershell
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 配置模型 Key 与 Prompt 映射
- 模型/密钥可写在 `src/core/models.py`（直接写死）或通过环境变量 `QWEN_API_KEY` / `DEEPSEEK_API_KEY` 等覆盖。
- 场景特定的 prompt（`prompt设置` 列）放在 `src/Preprocessing/Benchmark.csv`。脚本会根据 `benchmark_N` 中的 N 自动读取 CSV 中编号对应的 `prompt设置` 并注入到图像与视频分析的 user prompt 中；若某编号缺失则会报错并跳过该 benchmark（请确保 CSV 中有对应编号的 prompt）。

## 运行示例
- 处理整个数据集（显示进度）
```powershell
# 在项目根运行
.\.venv\Scripts\python.exe -m src.core.score --root "C:\Users\zhangzhaoyu\Desktop\zhaoyu\benchmark_data"
```
- 将结果保存为 JSON（不在终端打印）
```powershell
.\.venv\Scripts\python.exe -m src.core.score --root "C:\Users\zhangzhaoyu\Desktop\zhaoyu\benchmark_data" --out results.json
```
- 将结果保存为 CSV
```powershell
.\.venv\Scripts\python.exe -m src.core.score --root "C:\Users\zhangzhaoyu\Desktop\zhaoyu\benchmark_data" --out results.csv --format csv
```
- 静默运行（不打印每个 benchmark），适合在批处理或 CI 中使用
```powershell
.\.venv\Scripts\python.exe -m src.core.score --root "C:\Users\zhangzhaoyu\Desktop\zhaoyu\benchmark_data" --out results.json --quiet
```
- 图像（生成逐图描述 + 摘要）
```powershell
.\.venv\Scripts\python.exe -m src.analyzers.about_image --dir "C:\...\Color"
```
- 视频（对单个 mp4 进行处理）
```powershell
.\.venv\Scripts\python.exe -m src.analyzers.about_audio --input "C:\...\video.mp4"
```
- 打分（文本或 .xosc）
```powershell
.\.venv\Scripts\python.exe -m src.analyzers.get_score --xosc "C:\...\scene.xosc"
```

## 测试
- 运行单元测试（项目包含若干基础测试）
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 注意与建议
- 请不要把真实的 API Key 提交到远程仓库。推荐使用环境变量或私有配置文件来管理密钥。
- 若想提高性能可并行化更多层级（目前 benchmark 内 3 项评分已并行），并注意模型/带宽配额。
