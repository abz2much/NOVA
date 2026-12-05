"""speech_text: markdown from the model must never reach the speaker or the
Spoken History panel (both show / read the text literally)."""
from __future__ import annotations


def test_real_reply_from_spoken_history(load):
    st = load("speech_text")
    raw = ("I'm not quite following, Sir. Are you asking me to: - **Control "
           "something in the home** — lights, climate, media? - **Check a "
           "status** — what's happening in a room or with a device? - "
           "**Something else entirely**? If you could clarify, I'm ready to help.")
    out = st.speech_text(raw)
    assert "*" not in out
    assert " - " not in out
    assert "Control something in the home — lights, climate, media?" in out


def test_newline_bullets_and_headings(load):
    st = load("speech_text")
    out = st.speech_text("## Options\n- **Weather**\n- Your schedule\n1. Home status")
    assert "#" not in out and "*" not in out
    assert "\n" not in out
    assert "Weather" in out and "Home status" in out


def test_plain_text_untouched(load):
    st = load("speech_text")
    s = "Welcome home, sir. The morning is cloudy at 12.5°C."
    assert st.speech_text(s) == s


def test_non_string_and_empty_pass_through(load):
    st = load("speech_text")
    assert st.speech_text("") == ""
    assert st.speech_text(None) is None


def test_links_and_code_flattened(load):
    st = load("speech_text")
    assert st.speech_text("See [the docs](http://x.y) and `lights`") == "See the docs and lights"


import pytest


# A reply cut by its token limit keeps only the sentences it finished.
@pytest.mark.parametrize("cut, kept", [
    ("No one is visible. The path is empty. I'", "No one is visible. The path is empty."),
    ("Welcome home, sir. It is Sunday, 25 October, 12", "Welcome home, sir."),
    ('He said "hello." Then he lef', 'He said "hello."'),
    ("Is anyone there? Some", "Is anyone there?"),
    ("The heating is at 20.5 degrees and", ""),
    ("A man is standing at the", ""),
    ("A", ""),
    ("", ""),
    ("Mr. Smith is at the door. He has a", "Mr. Smith is at the door."),
    ("A U.P.S. van is outside. The driver is", "A U.P.S. van is outside."),
    ("有人在门口。他拿着包", "有人在门口。"),
    ("有人在门口！他拿着包裹。还有", "有人在门口！他拿着包裹。"),
])
def test_whole_sentences_drops_the_unfinished_end(load, cut, kept):
    assert load("speech_text").whole_sentences(cut) == kept


@pytest.mark.parametrize("text, truncated, said", [
    ("  Welcome home, sir. It is Sunday, 25 October, 12", True, "Welcome home, sir."),
    ("  Welcome home, sir  ", False, "Welcome home, sir"),
    (None, False, ""),
])
def test_spoken_reply_trims_only_a_cut_reply(load, text, truncated, said):
    import types
    reply = types.SimpleNamespace(text=text, truncated=truncated)
    assert load("speech_text").spoken_reply(reply) == said



@pytest.mark.parametrize("text, first", [
    ("Mr. Smith is at the door. He waits.", "Mr. Smith is at the door."),
    ("Approx. three people are at the gate. They wait.", "Approx. three people are at the gate."),
    ("有人在门口。他拿着包裹。", "有人在门口。"),
    ("A man is standing at the", ""),
])
def test_first_sentence_is_the_first_finished_one(load, text, first):
    assert load("speech_text").first_sentence(text) == first
