"""Tests for metadata extraction and lyric sanitization feeding the search UI."""

from __future__ import annotations

import re
import sys
from pathlib import Path
import textwrap

import pytest

# Ensure the src package is importable when tests run directly
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from genlist_butler.cli import (  # noqa: E402  pylint: disable=wrong-import-position
    _sanitize_lyric_text,
    extract_chopro_metadata,
    main as cli_main,
)


@pytest.mark.parametrize(
    "line,expected",
    [
        ("merri[D7]ly", "merrily"),
        ("Ev'ryone [D7]dancing [Am7]merri-[D7]ly", "Ev'ryone dancing merrily"),
        ("Love, the [C]guest, is [D] on the [G] way.", "Love, the guest, is on the way."),
        ("People look [D7] east and sing to-[G]-day", "People look east and sing today"),
    ],
)
def test_sanitize_lyric_text_strips_chords_and_hyphens(line: str, expected: str) -> None:
    """Inline chords and syllable hyphenation artifacts should disappear for search."""

    assert _sanitize_lyric_text(line) == expected


def test_extract_chopro_metadata_collects_tokens(tmp_path: Path) -> None:
    """ChordPro metadata parsing should surface keywords, titles, subtitles, and lyrics."""

    song_text = textwrap.dedent(
        """
        {title: Rockin' Around}
        {subtitle: Holiday Classic}
        {keywords: festive; party time}

        Ev'ryone [D7]dancing [Am7]merri-[D7]ly, in the new old-[D7]fashioned way.
        People look [D7] east and sing to-[G]-day.
        """
    ).strip()

    song_path = tmp_path / "sample.chopro"
    song_path.write_text(song_text, encoding="utf-8")

    metadata = extract_chopro_metadata(str(song_path))

    assert metadata["titles"] == {"Rockin' Around"}
    assert metadata["subtitles"] == {"Holiday Classic"}
    assert metadata["keywords"] == {"festive", "party time"}
    assert metadata["lyrics"] == [
        "Ev'ryone dancing merrily, in the new old fashioned way.",
        "People look east and sing today.",
    ]


def test_cli_embeds_metadata_attributes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """End-to-end run should emit data- attributes populated with metadata and lyrics."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    chart_contents = textwrap.dedent(
        """
        {title: People Look East}
        {subtitle: Advent Hymn}
        {keywords: liturgy; flourish}

        People look [D7] east and sing to-[G]-day.
        Flour-[Am]ish with [Em]hope to[G]-day.
        """
    ).strip()

    chart_path = music_dir / "People Look East.chopro"
    chart_path.write_text(chart_contents, encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    # Run the CLI to generate HTML with embedded search metadata
    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    metadata_attr = re.search(r'data-metadata="([^"]*)"', html_output)
    assert metadata_attr, "data-metadata attribute missing"
    metadata_tokens = metadata_attr.group(1).split()
    assert set(metadata_tokens) == {
        "advent",
        "hymn",
        "flourish",
        "liturgy",
        "people",
        "look",
        "east",
    }

    lyrics_attr = re.search(r'data-lyrics="([^"]*)"', html_output)
    assert lyrics_attr, "data-lyrics attribute missing"
    lyrics_value = lyrics_attr.group(1).lower()
    normalized_lyrics = re.sub(r"[^\w\s']", " ", lyrics_value)
    assert "people look east and sing today" in normalized_lyrics
    assert "flourish with hope today" in normalized_lyrics

    assert "People Look East" in html_output


def test_cli_shows_all_urltxt_versions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Timestamp filtering should never hide additional .urltxt download links."""

    music_dir = tmp_path / "music"
    (music_dir / "older").mkdir(parents=True)

    chart_path = music_dir / "Song.chopro"
    chart_path.write_text("{title: Song}\nLyrics present", encoding="utf-8")

    primary_url = music_dir / "Song.urltxt"
    primary_url.write_text("Doctor Uke\nhttps://doctoruke.com/song\n", encoding="utf-8")

    archive_url = music_dir / "older" / "Song.urltxt"
    archive_url.write_text("Archive\nhttps://archive.example/song\n", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--filter",
        "timestamp",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert "Doctor Uke" in html_output
    assert "Archive" in html_output
    assert "https://doctoruke.com/song" in html_output
    assert "https://archive.example/song" in html_output


def test_cli_cache_busts_duplicate_urltxt_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Duplicate .urltxt files must both appear with cache-busting query params."""

    music_dir = tmp_path / "set"
    (music_dir / "alt").mkdir(parents=True)

    (music_dir / "Tune.chopro").write_text("{title: Tune}\nLa la", encoding="utf-8")

    base_url = "https://example.com/resource"

    (music_dir / "Tune.urltxt").write_text("Main\n" + base_url + "\n", encoding="utf-8")
    (music_dir / "alt" / "Tune.urltxt").write_text("Alt\n" + base_url + "\n", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--filter",
        "timestamp",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert html_output.count("Main") == 1
    assert html_output.count("Alt") == 1

    cache_buster_snippet = base_url + "?cb="
    assert cache_buster_snippet in html_output
    assert html_output.count(cache_buster_snippet) == 2


def test_cli_builds_multiple_links_from_one_urltxt_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each label/URL pair in a .urltxt file should produce a download link."""

    music_dir = tmp_path / "set"
    music_dir.mkdir()
    (music_dir / "Tune.chopro").write_text("{title: Tune}\nLa la", encoding="utf-8")
    (music_dir / "Tune.urltxt").write_text(
        "Main\nhttps://example.com/main\n"
        "Alternate\nhttps://example.com/alternate?format=pdf\n"
        "More\nhttps://example.com/more\n",
        encoding="utf-8",
    )
    output_file = tmp_path / "catalog.html"

    monkeypatch.setattr(
        sys,
        "argv",
        ["genlist", str(music_dir), str(output_file), "--no-intro", "--filter", "timestamp"],
    )

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert 'href="https://example.com/main?cb=' in html_output
    assert 'href="https://example.com/alternate?format=pdf&amp;cb=' in html_output
    assert 'href="https://example.com/more?cb=' in html_output
    assert ">Main</a>" in html_output
    assert ">Alternate</a>" in html_output
    assert ">More</a>" in html_output


def test_cli_excludes_song_hidden_by_hide_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A .hide marker excludes the matching file and its otherwise-empty song row."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    chart = music_dir / "Hidden Hit.pdf"
    chart.write_text("fake pdf", encoding="utf-8")
    (music_dir / "Hidden Hit.hide").write_text("", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--filter",
        "timestamp",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert "Hidden Hit" not in html_output
    assert "Hidden%20Hit.pdf" not in html_output


def test_cli_none_filter_excludes_hide_marked_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A .hide marker excludes only matching files, even when timestamp filtering is disabled."""

    music_dir = tmp_path / "music"
    hidden_dir = music_dir / "old"
    visible_dir = music_dir / "new"
    hidden_dir.mkdir(parents=True)
    visible_dir.mkdir(parents=True)

    (hidden_dir / "Shared Song.pdf").write_text("hidden", encoding="utf-8")
    (hidden_dir / "Shared Song.hide").write_text("", encoding="utf-8")
    (visible_dir / "Shared Song.pdf").write_text("visible", encoding="utf-8")

    output_file = tmp_path / "catalog.html"
    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")
    assert "old/Shared%20Song.pdf" not in html_output
    assert "new/Shared%20Song.pdf" in html_output
    assert 'class="additional-version"' not in html_output


def test_javascript_search_includes_title_metadata_and_lyrics_when_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JavaScript search should check title, metadata, and lyrics when lyric search is enabled."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    # Song with distinctive words in title, metadata, and lyrics
    chart_contents = textwrap.dedent(
        """
        {title: Amazing Grace}
        {subtitle: John Newton}
        {keywords: traditional; hymn}

        Amazing [G]grace how [C]sweet the [G]sound
        That [D]saved a [Em]wretch like [D]me
        """
    ).strip()

    chart_path = music_dir / "Amazing Grace.chopro"
    chart_path.write_text(chart_contents, encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    # Verify data-metadata contains keywords and author
    assert 'data-metadata="' in html_output
    metadata_match = re.search(r'data-metadata="([^"]*)"', html_output)
    assert metadata_match
    metadata_text = metadata_match.group(1).lower()
    assert "traditional" in metadata_text or "hymn" in metadata_text or "newton" in metadata_text

    # Verify data-lyrics contains lyric text
    assert 'data-lyrics="' in html_output
    lyrics_match = re.search(r'data-lyrics="([^"]*)"', html_output)
    assert lyrics_match
    lyrics_text = lyrics_match.group(1).lower()
    assert "wretch" in lyrics_text  # Word only in lyrics

    # Verify JavaScript search logic exists
    assert "lyricSearchToggle" in html_output
    assert "lyricSearchEnabled" in html_output
    assert "function filterRows()" in html_output


def test_javascript_search_only_checks_title_when_lyrics_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JavaScript search should only check song title when lyric search is unchecked."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    # Create a song with distinct searchable terms in each field
    chart_contents = textwrap.dedent(
        """
        {title: Cat Accountant}
        {subtitle: Cheryl Wheeler}

        My cat accountant taps his furry head
        His visor's green and all my numbers are red
        """
    ).strip()

    chart_path = music_dir / "Cat Accountant.chopro"
    chart_path.write_text(chart_contents, encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    # Verify the conditional search logic is present
    assert "if (lyricSearchEnabled)" in html_output
    assert "// Search in title, metadata, and lyrics" in html_output
    assert "// Search only in song title (second column)" in html_output

    # Verify it accesses the title cell directly
    assert "rows[i].cells[1]" in html_output or "titleCell" in html_output

    # Verify both code paths exist
    assert "rowText.includes(searchFilter)" in html_output  # Full search path
    assert "titleText.includes(searchFilter)" in html_output  # Title-only search path


def test_cli_onlyeasy_flag_controls_easy_filter_checkbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The easy-only filter should be on by default but can be hidden via --no-onlyeasy."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()
    (music_dir / "Easy Song.chopro").write_text("{title: Easy Song}\nLyrics", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    cli_main()
    assert 'id="easyFilter"' in output_file.read_text(encoding="utf-8")

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
        "--no-onlyeasy",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    cli_main()
    assert 'id="easyFilter"' not in output_file.read_text(encoding="utf-8")


def test_cli_includelyrics_flag_controls_lyric_filter_checkbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lyric-search checkbox should be present by default but can be hidden via --no-includelyrics."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()
    (music_dir / "Song.chopro").write_text("{title: Song}\nLyrics", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    cli_main()
    assert 'id="lyricSearchToggle"' in output_file.read_text(encoding="utf-8")

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
        "--no-includelyrics",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    cli_main()
    assert 'id="lyricSearchToggle"' not in output_file.read_text(encoding="utf-8")


def test_cli_user_select_sort_adds_table_toggle_and_date_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The userSelect sort mode should emit a date toggle and sortable row metadata."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    (music_dir / "Zebra Song.chopro").write_text("{title: Zebra Song}\nLyrics", encoding="utf-8")
    (music_dir / "Apple Song.chopro").write_text("{title: Apple Song}\nLyrics", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
        "--SortBy",
        "userSelect",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert 'id="sortByDateToggle"' in html_output
    assert 'class="date-sort-label"' in html_output
    assert 'data-sort-date="' in html_output
    assert 'const queryActive = Boolean(query);' in html_output
    assert 'if (queryActive) {' in html_output
    assert 'const scoreDelta = (left.score ?? 0) - (right.score ?? 0);' in html_output
    assert html_output.find("Apple Song") < html_output.find("Zebra Song")


@pytest.mark.parametrize("sort_mode", ["title", "date"])
def test_cli_non_user_select_sort_hides_table_toggle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sort_mode: str
) -> None:
    """The date sort toggle should only render for userSelect mode."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    (music_dir / "Zebra Song.chopro").write_text("{title: Zebra Song}\nLyrics", encoding="utf-8")
    (music_dir / "Apple Song.chopro").write_text("{title: Apple Song}\nLyrics", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
        "--SortBy",
        sort_mode,
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert 'id="sortByDateToggle"' not in html_output


def test_cli_songorder_preserves_row_order_in_client_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When songorder.txt exists, the generated JS should keep server row order by default."""

    music_dir = tmp_path / "music"
    music_dir.mkdir()

    (music_dir / "Zebra Song.chopro").write_text("{title: Zebra Song}\nLyrics", encoding="utf-8")
    (music_dir / "Apple Song.chopro").write_text("{title: Apple Song}\nLyrics", encoding="utf-8")
    (music_dir / "Monkey Song.chopro").write_text("{title: Monkey Song}\nLyrics", encoding="utf-8")
    (music_dir / "songorder.txt").write_text("Monkey Song\nZebra Song\n", encoding="utf-8")

    output_file = tmp_path / "catalog.html"

    argv = [
        "genlist",
        str(music_dir),
        str(output_file),
        "--no-intro",
        "--no-line-numbers",
        "--filter",
        "none",
        "--SortBy",
        "title",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    cli_main()

    html_output = output_file.read_text(encoding="utf-8")

    assert "const hasSongOrder = true;" in html_output
    assert "if (hasSongOrder && !(sortByDateToggle && sortByDateToggle.checked))" in html_output
    assert html_output.find("Monkey Song") < html_output.find("Zebra Song")
