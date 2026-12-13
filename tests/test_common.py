"""Tests for the shared output helpers."""

import json

import pytest

from common import find_media_files, format_timestamp, save_output, split_into_sentences

RESULT = {
    "text": "hello world",
    "segments": [
        {"start": 0.0, "end": 1.5, "text": " hello"},
        {"start": 1.5, "end": 3661.25, "text": "wor\tld "},
    ],
}


def test_format_timestamp_separators():
    assert format_timestamp(3661.5) == "01:01:01.500"
    assert format_timestamp(3661.5, sep=",") == "01:01:01,500"


def test_format_timestamp_rounding_carries_into_seconds():
    # 59.9996 s must not render as 00:00:59.1000
    assert format_timestamp(59.9996) == "00:01:00.000"


def test_find_media_files_filters_and_sorts(tmp_path):
    for name in ("b.MP4", "a.m4a", "notes.txt", "c.vtt"):
        (tmp_path / name).write_text("")
    assert find_media_files(str(tmp_path)) == ["a.m4a", "b.MP4"]


def test_save_output_txt(tmp_path):
    out = tmp_path / "t.txt"
    save_output(RESULT, str(out), "txt")
    assert out.read_text(encoding="utf-8") == "hello world"


def test_save_output_json_roundtrip(tmp_path):
    out = tmp_path / "t.json"
    save_output(RESULT, str(out), "json")
    assert json.loads(out.read_text(encoding="utf-8")) == RESULT


def test_save_output_srt(tmp_path):
    out = tmp_path / "t.srt"
    save_output(RESULT, str(out), "srt")
    assert out.read_text(encoding="utf-8").startswith(
        "1\n00:00:00,000 --> 00:00:01,500\nhello\n\n2\n00:00:01,500 --> 01:01:01,250\n"
    )


def test_save_output_vtt(tmp_path):
    out = tmp_path / "t.vtt"
    save_output(RESULT, str(out), "vtt")
    assert out.read_text(encoding="utf-8").startswith(
        "WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nhello\n\n"
    )


def test_save_output_tsv_strips_tabs(tmp_path):
    out = tmp_path / "t.tsv"
    save_output(RESULT, str(out), "tsv")
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines == ["start\tend\ttext", "0\t1500\thello", "1500\t3661250\twor ld"]


def test_save_output_leaves_no_temp_file(tmp_path):
    save_output(RESULT, str(tmp_path / "t.vtt"), "vtt")
    assert [p.name for p in tmp_path.iterdir()] == ["t.vtt"]


def test_save_output_failure_leaves_nothing_behind(tmp_path):
    # A half-written transcript would mark the video as done, so a failed
    # write must leave neither the transcript nor the temp file.
    with pytest.raises(KeyError):
        save_output({"text": "x"}, str(tmp_path / "t.srt"), "srt")
    assert list(tmp_path.iterdir()) == []


def test_save_output_failure_keeps_previous_transcript(tmp_path):
    out = tmp_path / "t.srt"
    out.write_text("previous")
    with pytest.raises(KeyError):
        save_output({"text": "x"}, str(out), "srt")
    assert out.read_text() == "previous"


def _words(*items):
    return [{"word": w, "start": s, "end": e} for w, s, e in items]


def test_split_into_sentences_uses_word_times():
    segment = {
        "start": 0.0, "end": 35.0, "text": "Hello there. It costs 3.5 dollars! Ok?",
        "words": _words(("Hello", 0.0, 0.3), ("there.", 0.3, 0.6), ("It", 1.0, 1.1),
                        ("costs", 1.1, 1.4), ("3.5", 1.4, 1.8), ("dollars!", 1.8, 2.2),
                        ("Ok?", 3.0, 3.3)),
    }
    assert split_into_sentences([segment]) == [
        {"start": 0.0, "end": 0.6, "text": "Hello there."},
        {"start": 1.0, "end": 2.2, "text": "It costs 3.5 dollars!"},
        {"start": 3.0, "end": 3.3, "text": "Ok?"},
    ]


def test_split_into_sentences_keeps_punctuation_missing_from_words():
    # Japanese is timed character by character, without the punctuation.
    segment = {
        "start": 0.0, "end": 35.0, "text": "はい。そうですか?",
        "words": _words(("は", 0.1, 0.2), ("い", 0.2, 0.4), ("そう", 0.9, 1.2),
                        ("です", 1.2, 1.5), ("か", 1.5, 1.7)),
    }
    assert split_into_sentences([segment]) == [
        {"start": 0.1, "end": 0.4, "text": "はい。"},
        {"start": 0.9, "end": 1.7, "text": "そうですか?"},
    ]


def test_split_into_sentences_passes_through_what_it_cannot_split():
    no_words = {"start": 0.0, "end": 2.0, "text": "One. Two."}
    mismatch = {"start": 2.0, "end": 4.0, "text": "One. Two.",
                "words": _words(("One.", 2.0, 2.5))}
    straddle = {"start": 4.0, "end": 6.0, "text": "One. Two.",
                "words": _words(("OneTwo", 4.0, 5.0))}
    segments = [no_words, mismatch, straddle]
    assert split_into_sentences(segments) == segments
