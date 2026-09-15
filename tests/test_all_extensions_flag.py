import sys
from pathlib import Path


def run_main_with_args(args_list):
    # Import here to ensure module uses the patched sys.argv when parsed
    from genlist_butler import cli

    cli.main()


def test_all_extensions_includes_unknown(tmp_path, monkeypatch):
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    (music_dir / "a.chopro").write_text("{title: A}\n")
    (music_dir / "b.xyz").write_text("dummy\n")
    out_file = tmp_path / "out.html"

    monkeypatch.setattr(sys, "argv", [
        "genlist",
        str(music_dir),
        str(out_file),
        "--filter",
        "none",
        "--all-extensions",
    ])

    # Run
    from genlist_butler import cli

    cli.main()

    content = out_file.read_text(encoding="utf-8")
    assert "b.xyz" in content


def test_without_all_extensions_excludes_unknown(tmp_path, monkeypatch):
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    (music_dir / "a.chopro").write_text("{title: A}\n")
    (music_dir / "b.xyz").write_text("dummy\n")
    out_file = tmp_path / "out.html"

    monkeypatch.setattr(sys, "argv", [
        "genlist",
        str(music_dir),
        str(out_file),
        "--filter",
        "none",
    ])

    from genlist_butler import cli

    cli.main()

    content = out_file.read_text(encoding="utf-8")
    assert "b.xyz" not in content


def test_all_extensions_excludes_directories(tmp_path, monkeypatch):
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    (music_dir / "a.chopro").write_text("{title: A}\n")
    # create a directory that should not be treated as a file even with --all-extensions
    subdir = music_dir / "some_dir"
    subdir.mkdir()
    out_file = tmp_path / "out.html"

    monkeypatch.setattr(sys, "argv", [
        "genlist",
        str(music_dir),
        str(out_file),
        "--filter",
        "none",
        "--all-extensions",
    ])

    from genlist_butler import cli

    cli.main()

    content = out_file.read_text(encoding="utf-8")
    # The directory name itself should not be rendered as a song or download link
    assert "some_dir" not in content
