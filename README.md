# mlx-media-kit

MLX-based media toolkit for Apple Silicon. It downloads media with yt-dlp and
processes it with MLX models.

| Feature | Status |
|---|---|
| Download (any site yt-dlp supports) | Available |
| Speech-to-text (mlx-whisper) | Available |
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
uv run mlx_whisper_cli.py path/to/file.m4a

# Inspect the registry
uv run registry.py stats
```

Run `uv run pipeline.py --help` for all options.

## Tests

```sh
uv run pytest
```
