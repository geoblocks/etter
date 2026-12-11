"""Shared text-normalization helper for datasource name matching."""

import unicodedata

# The combining diacritical marks NFKD splits off Latin letters.
_COMBINING_MARKS = "".join(map(chr, range(0x300, 0x370)))

# Letters NFKD keeps whole, folded as the unaccent extension folds them, so that "Coeuve" finds
# "Cœuve". The capitals are for SQL: lower() keeps them under a C collation.
_LETTER_FOLDS = {"œ": "oe", "æ": "ae", "ø": "o", "ł": "l", "đ": "d", "ß": "ss"}
_LETTER_FOLDS |= {letter.upper(): fold for letter, fold in _LETTER_FOLDS.items() if letter != "ß"} | {"ẞ": "ss"}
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
    expr = f"lower(translate(normalize({column}, NFKD), '{_COMBINING_MARKS}', ''))"
    for letter, fold in _LETTER_FOLDS.items():
        expr = f"replace({expr}, '{letter}', '{fold}')"
    return f"btrim({expr}, E' \\t\\n\\r\\f\\v')"
