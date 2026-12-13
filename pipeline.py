#!/usr/bin/env python3
"""
Main pipeline for downloading media with yt-dlp and transcribing it with an
MLX speech-to-text model (stt.py). Apple Silicon only: every model in this
project runs on MLX.

URLs and settings come from config.py but can be overridden on the command
line, e.g.:

    python pipeline.py "https://www.youtube.com/watch?v=..." -d ./MyTalk -f srt
"""

import argparse
import os
import platform
import sys

try:
    import config
except ImportError:
    print(
        "config.py not found. Copy the template first:\n"
        "    cp config.example.py config.py",
        file=sys.stderr,
    )
    sys.exit(1)

import registry
from common import OUTPUT_FORMATS, find_media_files
from downloader import download_videos, get_downloaded_files


def require_apple_silicon() -> None:
    """Exit with a clear message when MLX cannot run on this machine."""
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        print(
            "mlx-media-kit needs Apple Silicon (MLX). "
            f"This machine is {platform.system()} {platform.machine()}.",
            file=sys.stderr,
        )
        sys.exit(1)


def configured_stt_model() -> str:
    """STT_MODEL from config.py, or the stt.py default when it is not set."""
    import stt

    return getattr(config, "STT_MODEL", None) or stt.DEFAULT_MODEL


def transcribe_with_mlx(input_dir: str, output_format: str, language: str = None,
                        force: bool = False, model: str = None) -> tuple:
    """Transcribe a directory with an MLX model. Returns (output_files, failed)."""
    import stt

    return stt.transcribe_directory(
        input_dir=input_dir,
        output_format=output_format,
        model=model or configured_stt_model(),
        language=language,
        force=force
    )


def has_transcript(media_path: str) -> bool:
    """True if any transcript format exists alongside a media file."""
    base_name = os.path.splitext(media_path)[0]
    return any(os.path.exists(f"{base_name}.{fmt}") for fmt in OUTPUT_FORMATS)


def cleanup_media_files(directory: str) -> int:
    """
    Delete media files that have a transcript.

    Files whose transcription failed are kept: deleting them would leave the
    video with neither media nor transcript, and the registry would have to
    re-download it on the next run.
    """
    deleted = 0
    kept = 0
    for filename in find_media_files(directory):
        filepath = os.path.join(directory, filename)

        if not has_transcript(filepath):
            print(f"Kept (no transcript): {filename}")
            kept += 1
            continue

        try:
            os.remove(filepath)
            print(f"Deleted: {filename}")
            deleted += 1
        except Exception as e:
            print(f"Failed to delete {filename}: {e}", file=sys.stderr)

    if kept:
        print(f"Kept {kept} media file(s) without a transcript")

    return deleted


def run_pipeline(
    urls: list = None,
    download_dir: str = None,
    output_format: str = None,
    language: str = None,
    audio_only: bool = None,
    download_only: bool = False,
    transcribe_only: bool = False,
    force: bool = False,
    cookies_from_browser: str = None,
    redownload: list = None,
    use_registry: bool = True,
    model: str = None,
) -> int:
    """
    Run the full pipeline: download -> transcribe -> cleanup.

    Args default to the values in config.py when None.

    Args:
        urls: YouTube URLs to download (videos or playlists)
        download_dir: Directory for downloads and transcripts
        output_format: Transcript format (txt, json, srt, vtt, tsv)
        language: Transcription language (None for auto-detect)
        audio_only: Download audio only instead of full video
        download_only: Only download, skip transcription
        transcribe_only: Only transcribe existing files, skip download
        force: Re-transcribe files that already have a transcript
        cookies_from_browser: Browser to pull YouTube cookies from (e.g. 'brave')
        redownload: Video IDs to drop from the registry so they are fetched again
        use_registry: Consult the project-wide registry to skip finished videos
        model: MLX speech-to-text model (defaults to STT_MODEL in config.py)

    Returns:
        Number of failures: failed transcriptions, plus one if the download
        phase reported errors (0 on full success)
    """
    urls = urls if urls else config.YOUTUBE_URLS
    download_dir = download_dir if download_dir is not None else config.DOWNLOAD_DIR
    output_format = output_format if output_format is not None else config.OUTPUT_FORMAT
    language = language if language is not None else config.LANGUAGE
    audio_only = audio_only if audio_only is not None else config.AUDIO_ONLY
    if cookies_from_browser is None:
        cookies_from_browser = getattr(config, "COOKIES_FROM_BROWSER", None)
    model = model or configured_stt_model()

    print("=" * 60)
    print("Media Download & Transcription Pipeline")
    print("=" * 60)

    require_apple_silicon()
    print(f"Transcription model: {model}")
    print(f"Output format: {output_format}")
    print(f"Language: {language if language else 'auto-detect'}")
    print(f"Download directory: {os.path.abspath(download_dir)}")
    print("=" * 60)

    # Phase 1: Download
    download_errors = False
    if not transcribe_only:
        print("\n[Phase 1] Downloading videos...")
        print("-" * 50)

        # Rebuild the project-wide record of finished videos first, so a run
        # pointed at a new --dir still skips what other directories hold.
        archive = registry.prepare_archive(redownload) if use_registry else None
        if not use_registry:
            print("Registry disabled (--no-registry): duplicates are possible")

        downloaded, download_errors = download_videos(
            urls, download_dir, audio_only, cookies_from_browser, archive)
        if downloaded:
            if use_registry:
                registry.record_downloads(downloaded)
        else:
            print("No videos downloaded.")
    else:
        print("\n[Phase 1] Skipped (--transcribe-only)")

    if download_only:
        print("\n[Phase 2] Skipped (--download-only)")
        if use_registry:
            registry.write_archive(registry.rebuild(quiet=True))
        print("\nPipeline complete (download only)."
              + (" Some downloads FAILED." if download_errors else ""))
        return int(download_errors)

    # Phase 2: Transcribe
    print("\n[Phase 2] Transcribing files...")
    print("-" * 50)

    # Check if there are files to transcribe
    files = get_downloaded_files(download_dir)
    if not files:
        print(f"No media files found in '{download_dir}'")
        if use_registry:
            registry.write_archive(registry.rebuild(quiet=True))
        print("\nPipeline complete (no files to transcribe)."
              + (" Some downloads FAILED." if download_errors else ""))
        return int(download_errors)

    output_files, failed = transcribe_with_mlx(download_dir, output_format, language, force, model)

    # Phase 3: Cleanup
    if config.DELETE_AFTER_TRANSCRIPTION and output_files:
        print("\n[Phase 3] Cleaning up media files...")
        print("-" * 50)
        deleted = cleanup_media_files(download_dir)
        print(f"Deleted {deleted} media file(s)")
    elif config.DELETE_AFTER_TRANSCRIPTION:
        print("\n[Phase 3] Cleanup skipped (nothing transcribed in this run)")
    else:
        print("\n[Phase 3] Cleanup skipped (DELETE_AFTER_TRANSCRIPTION=False)")

    # Record the run: new transcripts and any media the cleanup kept are
    # picked straight off disk, so the registry cannot drift from reality.
    if use_registry:
        print("\n[Phase 4] Updating registry...")
        print("-" * 50)
        registry.write_archive(registry.rebuild())

    # Summary
    print("\n" + "=" * 60)
    print("Pipeline complete!" if not failed
          else f"Pipeline finished with {failed} transcription failure(s).")
    if download_errors:
        print("Some downloads FAILED (see yt-dlp errors above).")
    print(f"Transcribed files: {len(output_files)}")
    if output_files:
        print(f"Output directory: {os.path.abspath(download_dir)}")
    print("=" * 60)

    return failed + int(download_errors)


def main():
    parser = argparse.ArgumentParser(
        description="Download YouTube videos and transcribe them"
    )

    parser.add_argument(
        "urls",
        nargs="*",
        help="YouTube URLs (videos or playlists). Defaults to YOUTUBE_URLS in config.py"
    )

    parser.add_argument(
        "-d", "--dir",
        help="Download/transcript directory. Defaults to DOWNLOAD_DIR in config.py"
    )

    parser.add_argument(
        "-f", "--format",
        choices=OUTPUT_FORMATS,
        help="Transcript format. Defaults to OUTPUT_FORMAT in config.py"
    )

    parser.add_argument(
        "-l", "--language",
        help="Transcription language (e.g. 'en', 'ja'). Defaults to LANGUAGE in config.py"
    )

    parser.add_argument(
        "-m", "--model",
        help="MLX speech-to-text model. Defaults to STT_MODEL in config.py"
    )

    media_group = parser.add_mutually_exclusive_group()
    media_group.add_argument(
        "--audio-only",
        action="store_true",
        default=None,
        help="Download audio only (overrides AUDIO_ONLY in config.py)"
    )
    media_group.add_argument(
        "--video",
        action="store_true",
        help="Download full video (overrides AUDIO_ONLY in config.py)"
    )

    parser.add_argument(
        "--download-only",
        action="store_true",
        help="Only download videos, skip transcription"
    )

    parser.add_argument(
        "--transcribe-only",
        action="store_true",
        help="Only transcribe existing files, skip download"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-transcribe files that already have a transcript"
    )

    parser.add_argument(
        "--cookies-from-browser",
        metavar="BROWSER",
        help="Browser to read YouTube cookies from, e.g. 'brave'. "
             "Overrides COOKIES_FROM_BROWSER in config.py"
    )

    parser.add_argument(
        "--redownload",
        action="append",
        metavar="VIDEO_ID",
        help="Drop a video ID from the registry so it is downloaded again. "
             "Repeatable"
    )

    parser.add_argument(
        "--no-registry",
        action="store_true",
        help="Ignore the project-wide registry (may re-download finished videos)"
    )

    args = parser.parse_args()

    if args.download_only and args.transcribe_only:
        print("Error: Cannot use both --download-only and --transcribe-only", file=sys.stderr)
        sys.exit(1)

    audio_only = None
    if args.audio_only:
        audio_only = True
    elif args.video:
        audio_only = False

    failed = run_pipeline(
        urls=args.urls,
        download_dir=args.dir,
        output_format=args.format,
        language=args.language,
        audio_only=audio_only,
        download_only=args.download_only,
        transcribe_only=args.transcribe_only,
        force=args.force,
        cookies_from_browser=args.cookies_from_browser,
        redownload=args.redownload,
        use_registry=not args.no_registry,
        model=args.model,
    )

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
