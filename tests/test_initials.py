"""The header avatar shows a person's initials, whatever the provider puts in the name.

SURFconext EngineBlock sends names with a bracketed suffix, such as an
institution, and the avatar read "W(" from it.
"""

from metaseed_hub.initials import initials


def test_first_and_last_name_give_two_letters() -> None:
    assert initials("Ada Lovelace") == "AL"


def test_a_bracketed_suffix_is_not_part_of_the_name() -> None:
    assert initials("Ada Lovelace (Example University)") == "AL"
    assert initials("Lovelace (EXAMPLE)") == "LO"


def test_words_that_do_not_start_with_a_letter_are_skipped() -> None:
    assert initials("Ada - Lovelace") == "AL"


def test_letters_are_upper_case() -> None:
    assert initials("ada lovelace") == "AL"


def test_one_name_gives_its_first_two_letters() -> None:
    assert initials("Ada") == "AD"


def test_no_name_gives_nothing() -> None:
    assert initials("") == ""
    assert initials("(EXAMPLE)") == ""


def test_the_header_uses_it() -> None:
    from pathlib import Path

    base = Path("src/metaseed_hub/ui/templates/base.html").read_text()
    assert "user.name|initials" in base
