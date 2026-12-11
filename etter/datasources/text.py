"""Shared text-normalization helper for datasource name matching."""

import unicodedata

# The combining diacritical marks NFKD splits off Latin letters, as a regular expression
# PostgreSQL reads too (in plain ASCII: a mark pasted from a terminal may not survive).
_COMBINING_MARKS = r"[\u0300-\u036f]"

# Letters NFKD keeps whole, folded as the unaccent extension folds them, so that "Coeuve" finds
# "Cœuve". The capitals are for SQL: lower() keeps them under a C collation.
_LETTER_FOLDS = {
    "œ": "oe", "æ": "ae", "ß": "ss", "þ": "th",
    "ø": "o", "ł": "l", "đ": "d", "ð": "d", "ħ": "h", "ŧ": "t", "ŋ": "n", "ı": "i", "’": "'",
}  # fmt: skip
_LETTER_FOLDS |= {"ẞ": "ss"} | {
    upper: fold
    for letter, fold in _LETTER_FOLDS.items()
    if len(upper := letter.upper()) == 1 and upper != letter and not upper.isascii()
}
_LETTER_TABLE = str.maketrans(_LETTER_FOLDS)


def normalize_name(name: str) -> str:
    """Lowercase and strip diacritics (é→e, ü→u, œ→oe, etc.) for case-/accent-insensitive matching."""
    nfkd = unicodedata.normalize("NFKD", name)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().translate(_LETTER_TABLE).strip()


def sql_folded_name(column: str) -> str:
    """
    The SQL expression of *column* folded as normalize_name folds a query, for PostgreSQL 13+ on a UTF8 database.

    NFKD, then the Latin combining marks removed, lowercased, the letters NFKD keeps whole folded
    and the whitespace trimmed, with built-in functions only: no unaccent extension, and an
    expression an index can be built on.
    """
    # A regular expression, not translate(): it looks every character up in its whole list,
    # four times the cost on a table scan.
    expr = f"lower(regexp_replace(normalize({column}, NFKD), '{_COMBINING_MARKS}', '', 'g'))"
    one_letter = {letter: fold for letter, fold in _LETTER_FOLDS.items() if len(fold) == 1}
    expr = f"translate({expr}, {_sql_literal(''.join(one_letter))}, {_sql_literal(''.join(one_letter.values()))})"
    for letter, fold in _LETTER_FOLDS.items():
        if letter not in one_letter:
            expr = f"replace({expr}, {_sql_literal(letter)}, {_sql_literal(fold)})"
    return f"btrim({expr}, E' \\t\\n\\r\\f\\v')"


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
