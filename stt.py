#!/usr/bin/env python3
"""
Speech-to-text for audio/video files with MLX models (Apple Silicon).
Supports single files and batch directory processing.

The model name picks the engine:
  - names containing "whisper" run on mlx-whisper
  - everything else (Cohere Transcribe 2, ...) runs on mlx-audio
"""

import argparse
import inspect
import os
import sys

from common import OUTPUT_FORMATS, find_media_files, save_output, split_into_sentences

DEFAULT_MODEL = "mlx-community/cohere-transcribe-2.0-8bit"

# Formats whose cues need timestamps finer than the model's own segments.
TIMED_FORMATS = ("srt", "vtt", "tsv")

TRANSCRIPT_MODES = ("verbatim", "clean")


class Transcriber:
    """One loaded STT model. Reuse it across files: loading is the slow part."""

    def __init__(self, model: str = DEFAULT_MODEL):
        self.model_name = model
        self.uses_whisper = "whisper" in model.lower()
        self._model = None
        if not self.uses_whisper:
            from mlx_audio.stt import load

            print(f"Loading model '{model}'...")
            self._model = load(model)

    def transcribe(
        self,
        input_file: str,
        language: str = None,
        word_timestamps: bool = False,
        transcript_mode: str = None,
    ) -> dict:
        """
        Transcribe one file.

        Returns a dict with "text", "segments" (dicts with "start", "end",
        "text" and, with word_timestamps, "words") and "language".
        """
        # transcript_mode is a Cohere Transcribe control; other models reject it.
        if transcript_mode and not self._accepts("transcript_mode"):
            print(f"Warning: '{self.model_name}' has no transcript mode; ignoring "
                  f"--transcript-mode", file=sys.stderr)
            transcript_mode = None

        if self.uses_whisper:
            return self._transcribe_whisper(input_file, language, word_timestamps)

        options = {"language": language, "word_timestamps": word_timestamps}
        if transcript_mode:
            options["transcript_mode"] = transcript_mode

        output = self._model.generate(input_file, **options)
        return {
            "text": output.text,
            "segments": output.segments or [],
            "language": output.language,
        }

    def _accepts(self, option: str) -> bool:
        if self.uses_whisper:
            return False
        return option in inspect.signature(self._model.generate).parameters

    def _transcribe_whisper(self, input_file: str, language: str, word_timestamps: bool) -> dict:
        import mlx_whisper

        options = {"path_or_hf_repo": self.model_name, "word_timestamps": word_timestamps}
        if language:
            options["language"] = language
        return mlx_whisper.transcribe(input_file, **options)


def transcribe_file(
    input_file: str,
    output_file: str = None,
    output_format: str = "txt",
    model: str = DEFAULT_MODEL,
    language: str = None,
    word_timestamps: bool = False,
    transcript_mode: str = None,
    transcriber: Transcriber = None,
) -> str:
    """
    Transcribe a single audio/video file.

    Args:
        input_file: Path to input audio/video file
        output_file: Path to output file (optional, auto-generated if not provided)
        output_format: Output format - txt, json, srt, vtt, tsv
        model: MLX model to use (ignored when transcriber is given)
        language: Force specific language (None for auto-detect)
        word_timestamps: Include word-level timestamps (json output)
        transcript_mode: "verbatim" or "clean" (Cohere Transcribe only)
        transcriber: An already loaded Transcriber to reuse

    Returns:
        Path to the output file
    """
    if not os.path.exists(input_file):
        raise FileNotFoundError(f"Input file '{input_file}' not found.")

    # Determine output file path
    if not output_file:
        base_name = os.path.splitext(input_file)[0]
        output_file = f"{base_name}.{output_format}"

    if transcriber is None:
        transcriber = Transcriber(model)

    print(f"Transcribing '{input_file}' using model '{transcriber.model_name}'...")

    # Models such as Cohere Transcribe return one segment per ~35 s of audio.
    # Subtitle formats need shorter cues, which are cut from the word times.
    timed = output_format in TIMED_FORMATS
    result = transcriber.transcribe(
        input_file,
        language=language,
        word_timestamps=word_timestamps or timed,
        transcript_mode=transcript_mode,
    )
    if timed:
        result["segments"] = split_into_sentences(result["segments"])

    # Save output based on format
    save_output(result, output_file, output_format)

    print(f"Transcription saved to: {output_file}")
    return output_file


def transcribe_directory(
    input_dir: str,
    output_format: str = "txt",
    model: str = DEFAULT_MODEL,
    language: str = None,
    word_timestamps: bool = False,
    force: bool = False,
    transcript_mode: str = None,
) -> tuple:
    """
    Transcribe all audio/video files in a directory.

    Args:
        input_dir: Path to directory containing media files
        output_format: Output format - txt, json, srt, vtt, tsv
        model: MLX model to use
        language: Force specific language (None for auto-detect)
        word_timestamps: Include word-level timestamps (json output)
        force: Re-transcribe even if output file already exists
        transcript_mode: "verbatim" or "clean" (Cohere Transcribe only)

    Returns:
        Tuple of (list of output file paths, number of failed files)
    """
    if not os.path.isdir(input_dir):
        raise NotADirectoryError(f"'{input_dir}' is not a valid directory.")

    # Find all media files
    files = find_media_files(input_dir)

    if not files:
        print(f"No media files found in '{input_dir}'")
        return [], 0

    print(f"Found {len(files)} media file(s) in '{input_dir}'")
    print("-" * 50)

    transcriber = None
    output_files = []
    skipped = 0
    failed = 0
    for i, filename in enumerate(files, 1):
        input_file = os.path.join(input_dir, filename)
        expected_output = f"{os.path.splitext(input_file)[0]}.{output_format}"

        if not force and os.path.exists(expected_output):
            print(f"\n[{i}/{len(files)}] Skipping (transcript exists): {filename}")
            skipped += 1
            continue

        print(f"\n[{i}/{len(files)}] Processing: {filename}")

        try:
            # Loaded on first use, so a run with nothing to do stays fast.
            if transcriber is None:
                transcriber = Transcriber(model)
            output_file = transcribe_file(
                input_file=input_file,
                output_format=output_format,
                language=language,
                word_timestamps=word_timestamps,
                transcript_mode=transcript_mode,
                transcriber=transcriber,
            )
            output_files.append(output_file)
        except Exception as e:
            print(f"Error transcribing '{filename}': {e}", file=sys.stderr)
            failed += 1

    print("-" * 50)
    print(f"Transcription complete. Processed: {len(output_files)}/{len(files)} files"
          + (f" (skipped {skipped} existing)" if skipped else "")
          + (f" (failed {failed})" if failed else ""))

    return output_files, failed


def main():
    parser = argparse.ArgumentParser(
        description="Transcribe audio/video files with MLX speech-to-text models",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""examples:
  uv run stt.py -i audio.mp3 -o transcript.txt
  uv run stt.py -i ./videos/ -f vtt
  uv run stt.py -i audio.wav -f srt --model mlx-community/whisper-large-v3-turbo
  uv run stt.py -i speech.m4a -f json --word-timestamps --language en
  uv run stt.py -i talk.m4a --transcript-mode clean""",
    )

    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Input audio/video file path or directory"
    )

    parser.add_argument(
        "-o", "--output",
        help="Output file path (optional, for single file mode only)"
    )

    parser.add_argument(
        "-f", "--format",
        choices=OUTPUT_FORMATS,
        default="txt",
        help="Output format (default: txt)"
    )

    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Model to use (default: {DEFAULT_MODEL})"
    )

    parser.add_argument(
        "--word-timestamps",
        action="store_true",
        help="Include word-level timestamps (json output)"
    )

    parser.add_argument(
        "--language",
        help="Force specific language (e.g., 'en', 'ja')"
    )

    parser.add_argument(
        "--transcript-mode",
        choices=TRANSCRIPT_MODES,
        help="Cohere Transcribe only: 'verbatim' keeps fillers and repetitions "
             "(model default), 'clean' drops them"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-transcribe even if output file already exists (directory mode)"
    )

    args = parser.parse_args()

    # Check if input exists
    if not os.path.exists(args.input):
        print(f"Error: '{args.input}' not found.", file=sys.stderr)
        sys.exit(1)

    try:
        if os.path.isdir(args.input):
            # Directory mode
            if args.output:
                print("Warning: --output is ignored in directory mode", file=sys.stderr)
            _, failed = transcribe_directory(
                input_dir=args.input,
                output_format=args.format,
                model=args.model,
                language=args.language,
                word_timestamps=args.word_timestamps,
                force=args.force,
                transcript_mode=args.transcript_mode,
            )
            if failed:
                sys.exit(1)
        else:
            # Single file mode
            transcribe_file(
                input_file=args.input,
                output_file=args.output,
                output_format=args.format,
                model=args.model,
                language=args.language,
                word_timestamps=args.word_timestamps,
                transcript_mode=args.transcript_mode,
            )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
