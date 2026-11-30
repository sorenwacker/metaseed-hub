"""A person's initials for the header avatar."""

import re

_BRACKETED = re.compile(r"\([^)]*\)|\[[^\]]*\]")


def initials(name: str | None) -> str:
    """The upper-case initials of ``name``.

    A bracketed part, such as the institution SURFconext appends, is not part
    of the name, and words that do not start with a letter are skipped.

    Args:
        name: The display name the provider released.

    Returns:
        The first letters of the first and last word, the first two letters
        of a single word, or an empty string when no word is left.
    """
    words = [w for w in _BRACKETED.sub(" ", name or "").split() if w[0].isalpha()]
    if not words:
        return ""
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()
