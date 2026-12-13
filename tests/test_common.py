"""Tests for the shared output helpers."""

import json

import pytest

from common import find_media_files, format_timestamp, save_output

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
