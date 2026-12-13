# mlx-media-kit

MLX-based media toolkit for Apple Silicon. It downloads media with yt-dlp and
processes it with MLX models.

| Feature | Status |
|---|---|
| Download (any site yt-dlp supports) | Available |
| Speech-to-text (Cohere Transcribe 2 by default, Whisper optional) | Available |
| Duplicate-download registry | Available (YouTube video IDs only) |
| Text-to-speech | Planned |
| Vision-language models | Planned |
| Scheduled playlist polling | Planned |

## Requirements

- Apple Silicon Mac
- [uv](https://docs.astral.sh/uv/)
- ffmpeg

## Setup

```sh
uv sync
cp config.example.py config.py   # then add your URLs
```

## Usage

```sh
# Download and transcribe the URLs in config.py
uv run pipeline.py

# Override URLs and settings on the command line
uv run pipeline.py "https://www.youtube.com/watch?v=..." -d ./MyTalk -f srt

# Transcribe files that are already on disk
uv run pipeline.py --transcribe-only -d ./MyTalk
uv run stt.py -i path/to/file.m4a

# Inspect the registry
uv run registry.py stats
```

Run `uv run pipeline.py --help` and `uv run stt.py --help` for all options.

## Speech-to-text models

The default model is `mlx-community/cohere-transcribe-2.0-8bit` (Cohere
Transcribe 2, 2.6 GB, downloaded on first use). It covers 14 languages: ar, de,
el, en, es, fr, it, ja, ko, nl, pl, pt, vi, zh.

Change it with `STT_MODEL` in `config.py` or with `--model`:

```sh
uv run pipeline.py --transcribe-only -d ./MyTalk -m mlx-community/whisper-large-v3-turbo
uv run stt.py -i talk.m4a --model mlx-community/cohere-transcribe-2.0-nano-8bit
```

Model names containing `whisper` run on mlx-whisper. Everything else runs on
mlx-audio. Use Whisper for languages Cohere Transcribe 2 does not cover.

## Tests

```sh
uv run pytest
```
