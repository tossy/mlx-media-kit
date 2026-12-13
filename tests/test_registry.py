"""Tests for the project-wide video registry (duplicate-download guard)."""

import pytest

import registry

VID = "_NLHFoVNlbg"
VID2 = "DNCn1BpCAUY"


@pytest.fixture
def root(tmp_path, monkeypatch):
    """Point the registry module at a throwaway project tree."""
    monkeypatch.setattr(registry, "REGISTRY_PATH", str(tmp_path / ".registry.json"))
    monkeypatch.setattr(registry, "ARCHIVE_PATH", str(tmp_path / ".download-archive.txt"))
    return tmp_path


def touch(root, relpath):
    path = root / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    return path


def rebuild(root):
    return registry.rebuild(root=str(root), quiet=True)


def test_extract_video_id():
    assert registry.extract_video_id(f"Some title [{VID}].mp4") == VID
    assert registry.extract_video_id(f"dir/Title [not the id] [{VID}].txt") == VID
    assert registry.extract_video_id("Title [short].mp4") is None
    assert registry.extract_video_id("no id here.mp4") is None


def test_extract_title():
    assert registry.extract_title(f"Lecture 1 [draft] [{VID}].mp4") == "Lecture 1 [draft]"


def test_scan_ignores_unrelated_extensions_and_skip_dirs(root):
    touch(root, f"a/Talk [{VID}].pdf")
    touch(root, f".venv/Talk [{VID2}].mp4")
    assert registry.scan_filesystem(str(root)) == {}


def test_transcript_marks_video_done(root):
    touch(root, f"a/Talk [{VID}].txt")
    assert registry.done_ids(rebuild(root)) == {VID}


def test_media_on_disk_marks_video_done(root):
    touch(root, f"a/Talk [{VID}].m4a")
    assert registry.done_ids(rebuild(root)) == {VID}


def test_video_in_another_directory_is_still_done(root):
    # The original bug: a new --dir could not see other directories.
    touch(root, f"old-dir/Talk [{VID}].vtt")
    (root / "new-dir").mkdir()
    assert VID in registry.done_ids(rebuild(root))


def test_media_gone_without_transcript_is_pending(root):
    media = touch(root, f"a/Talk [{VID}].m4a")
    rebuild(root)
    media.unlink()
    reg = rebuild(root)
    assert registry.pending_ids(reg) == {VID}
    assert registry.done_ids(reg) == set()


def test_transcript_is_sticky_after_being_moved_away(root):
    transcript = touch(root, f"a/Talk [{VID}].txt")
    rebuild(root)
    transcript.unlink()
    assert registry.done_ids(rebuild(root)) == {VID}


def test_legacy_per_directory_archive_is_imported(root):
    touch(root, "old/.download-archive.txt").write_text(f"youtube {VID}\nbogus line here\n")
    reg = rebuild(root)
    assert registry.done_ids(reg) == {VID}
    assert reg["videos"][VID]["legacy"] == "old/.download-archive.txt"


def test_root_archive_is_not_read_back(root):
    # Otherwise every entry would be permanently sticky and forget() useless.
    (root / ".download-archive.txt").write_text(f"youtube {VID}\n")
    assert rebuild(root)["videos"] == {}


def test_write_archive_lists_only_done_ids_sorted(root):
    touch(root, f"a/B [{VID}].txt")
    touch(root, f"a/A [{VID2}].txt")
    media = touch(root, "a/C [AAAAAAAAAAA].m4a")
    rebuild(root)
    media.unlink()
    path = registry.write_archive(rebuild(root))
    assert open(path).read() == f"youtube {VID2}\nyoutube {VID}\n"


def test_forget_returns_video_to_download_set(root):
    transcript = touch(root, f"a/Talk [{VID}].txt")
    rebuild(root)
    transcript.unlink()
    assert registry.forget([VID]) == 1
    assert registry.load_registry()["videos"] == {}
    assert open(registry.ARCHIVE_PATH).read() == ""


def test_prepare_archive_honours_redownload(root):
    touch(root, "old/.download-archive.txt").write_text(f"youtube {VID}\nyoutube {VID2}\n")
    path = registry.prepare_archive(redownload=[VID], root=str(root), quiet=True)
    assert open(path).read() == f"youtube {VID2}\n"


def test_record_downloads(root):
    reg = registry.record_downloads([str(root / "a" / f"Talk [{VID}].m4a")], root=str(root))
    entry = reg["videos"][VID]
    assert entry["title"] == "Talk"
    assert entry["dir"] == "a"
    assert entry["media"] == f"a/Talk [{VID}].m4a"


def test_corrupt_registry_falls_back_to_empty(root):
    (root / ".registry.json").write_text("{not json")
    assert registry.load_registry()["videos"] == {}
