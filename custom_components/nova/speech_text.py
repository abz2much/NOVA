"""Turn a model reply into plain text that is fit to be spoken.

Replies are read out by a speaker and shown in Spoken History, neither of
which renders markdown, so ``**bold**`` and ``- `` bullets would otherwise
appear (or be spoken) literally. A leaf module: stdlib only, never raises.
"""
from __future__ import annotations

import re

_FENCE = re.compile(r"```[^\n]*\n?(.*?)```", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+", re.M)
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+", re.M)
_BOLD = re.compile(r"(\*\*|__)(.+?)\1", re.S)
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])")
_TICKS = re.compile(r"`([^`]*)`")
_INLINE_BULLET = re.compile(r"(?<=[:?.!])\s+[-*•]\s+(?=\S)")
_SPACES = re.compile(r"[ \t]+")


def speech_text(text):
    """``text`` with markdown removed and lists turned into flowing sentences."""
    if not isinstance(text, str) or not text:
        return text
    try:
        out = _FENCE.sub(r"\1", text)
        out = _LINK.sub(r"\1", out)
        out = _HEADING.sub("", out)
        out = _BULLET.sub("", out)
        # Bullets the model ran together on one line: "...? - **A** — b - **B**"
        out = _INLINE_BULLET.sub(" ", out)
        out = _BOLD.sub(r"\2", out)
        out = _ITALIC.sub(r"\1", out)
        out = _TICKS.sub(r"\1", out)
        out = out.replace("**", "").replace("__", "")
        out = re.sub(r"\n{2,}", ". ", out)
        out = out.replace("\n", ", ")
        out = _SPACES.sub(" ", out)
        out = re.sub(r"([.?!:]),\s", r"\1 ", out)
        out = re.sub(r"\.\s*\.", ".", out)
        return out.strip()
    except Exception:
        return text


# The end of a sentence: . ! ? or … with any closing quote or bracket, then
# a space or the end of the text (so "20.5" is not an end); or a Chinese or
# Japanese full stop, which needs no space after it.
_SENTENCE_END = re.compile(r"[.!?…][\"'”’)\]]*(?=\s|$)|[。！？][\"'”’」』)\]]*")
# A dot that ends a short title or abbreviation ("Mr.", "Approx.") or a
# letter in initials ("U.P.S.") is not the end of a sentence.
_NOT_AN_END = re.compile(
    r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Sr|Jr|Prof|Rev|Mt|Approx|approx|vs|etc|No|no)|"
    r"(?:^|[\s(])(?:[A-Za-z]\.)*[A-Za-z])\.$")


def _ends(text):
    return [m for m in _SENTENCE_END.finditer(text)
            if not _NOT_AN_END.search(text[:m.end()].rstrip("\"'”’)]"))]


def whole_sentences(text):
    """``text`` up to the last sentence it finished, or "" if none.

    For a reply cut by its token limit: the unfinished end is dropped so a
    broken sentence is never spoken."""
    if not isinstance(text, str):
        return ""
    ends = _ends(text)
    return text[:ends[-1].end()].strip() if ends else ""


def first_sentence(text):
    """The first finished sentence of ``text``, or "" if it has none."""
    if not isinstance(text, str):
        return ""
    ends = _ends(text)
    return text[:ends[0].end()].strip() if ends else ""


def spoken_reply(reply):
    """A model reply's text, stripped, and cut back to its finished
    sentences when the provider stopped at its output limit."""
    text = (getattr(reply, "text", None) or "").strip()
    return whole_sentences(text) if getattr(reply, "truncated", False) else text
