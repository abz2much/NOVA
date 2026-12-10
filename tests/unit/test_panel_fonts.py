"""The panel's fonts ship with Nova (9.9.0), so the panel asks no other site
for anything. Every file the font stylesheet names must be shipped beside
it, with its licence, or the panel would fall back to a system font."""
import re
from pathlib import Path

FONTS = Path(__file__).resolve().parents[2] / "custom_components" / "nova" / "frontend" / "fonts"


def _css() -> str:
    return (FONTS / "fonts.css").read_text()


def test_every_font_file_the_stylesheet_names_is_shipped():
    named = re.findall(r"url\(([^)]+)\)", _css())
    assert named
    missing = [n for n in named if not (FONTS / n.strip("'\"")).is_file()]
    assert missing == []


def test_the_stylesheet_names_only_files_beside_it():
    assert [u for u in re.findall(r"url\(([^)]+)\)", _css())
            if "/" in u.strip("'\"") or ":" in u] == []


def test_the_stylesheet_declares_the_two_fonts_the_panel_uses():
    families = set(re.findall(r"font-family: '([^']+)'", _css()))
    assert families == {"Plus Jakarta Sans", "IBM Plex Mono"}


def test_each_font_ships_with_its_licence():
    for name in ("OFL-PlusJakartaSans.txt", "OFL-IBMPlexMono.txt"):
        assert "SIL Open Font License" in (FONTS / name).read_text()
