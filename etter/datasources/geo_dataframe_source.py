"""Shared base for lazily-loaded, in-memory GeoDataFrame-backed geo datasources."""

import logging
from importlib.util import find_spec
from typing import TYPE_CHECKING, Any

from geojson import Feature

from ..models import GeometryFormat
from .location_types import format_features, get_hinted_types, mark_type_hint_ignored, merge_segments
from .text import normalize_name

if TYPE_CHECKING:
    import geopandas as gpd

logger = logging.getLogger(__name__)


_FILES_EXTRA_MODULES = ("geopandas", "rapidfuzz")


def _require_files_extra() -> None:
    """Check, without importing them, that the ``[files]`` extra's packages are installed."""
    missing = [name for name in _FILES_EXTRA_MODULES if find_spec(name) is None]
    if missing:
        raise ImportError(
            f"File-backed datasources require {' and '.join(missing)}. "
            'Install the extra with: pip install "etter[files]"'
        )


def _is_missing(val: Any) -> bool:
    """Return True for None and pandas missing values (NaN, NaT, NA)."""
    if val is None:
        return True
    import pandas as pd

    try:
        return bool(pd.isna(val))
    except (TypeError, ValueError):
        return False


def to_serializable(val: Any) -> str | int | float | bool | None:
    """Convert a pandas/numpy value to a JSON-serializable Python primitive.

    Returns None for missing values (NaN, NaT, None) so callers can omit them
    from feature properties.
    """
    if _is_missing(val):
        return None
    if hasattr(val, "isoformat"):
        return val.isoformat()
    if hasattr(val, "item"):
        return val.item()
    return val


def fuzzy_search_index(
    normalized: str,
    token_index: dict[str, set[str]],
    name_index: dict[str, list[int]],
    threshold: float = 75.0,
) -> list[int]:
    """
    Fuzzy search over a token-inverted index.

    Uses token_sort_ratio so that single-token candidates do not score 100%
    against multi-token queries (avoids the subset-match inflation of
    token_set_ratio).

    Args:
        normalized: Already-normalized query string.
        token_index: Maps each token to the set of indexed name keys that contain it.
        name_index: Maps each indexed name key to its list of row indices.
        threshold: Minimum score (0–100) to include a candidate.

    Returns:
        Row indices sorted by descending score, then by name.
    """
    from rapidfuzz import fuzz

    candidates: set[str] = set()
    for token in normalized.split():
        candidates |= token_index.get(token, set())

    matches: list[tuple[int, float]] = []
    # In the order of the names, which the stable sort below keeps among equal scores: a set
    # has no order of its own, and callers take the first match.
    for name in sorted(candidates):
        score = fuzz.token_sort_ratio(normalized, name)
        if score >= threshold:
            for idx in name_index[name]:
                matches.append((idx, score))

    matches.sort(key=lambda x: x[1], reverse=True)
    return [idx for idx, _ in matches]


class GeoDataFrameSource:
    """
    Shared lazy-loading, fuzzy-search, and by-id lookup behavior for datasources backed by
    an in-memory GeoDataFrame with a name/token index (SwissNames3DSource, IGNBDCartoSource,
    SwissBoundaries3DSource).

    Subclasses set ``self._gdf``, ``self._name_index``, ``self._token_index``, and
    ``self._id_col`` in ``__init__``, and implement ``_load_data()``, ``_row_to_feature()`` and
    ``_row_type()``.
    """

    _gdf: "gpd.GeoDataFrame | None"
    _name_index: dict[str, list[int]]
    _token_index: dict[str, set[str]]
    _id_col: str | None

    def preload(self) -> None:
        """Eagerly load data. Call at startup to avoid first-query latency."""
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        """Load data lazily on first access."""
        if self._gdf is not None:
            return
        self._load_data()

    def _load_data(self) -> None:
        raise NotImplementedError

    def _row_to_feature(self, idx: int) -> Feature:
        raise NotImplementedError

    def _row_type(self, idx: int) -> str:
        raise NotImplementedError

    def _match_indices(self, name: str, type: str | None) -> tuple[list[int], bool]:
        """
        Return the rows matching *name* exactly, else fuzzily, filtered by the *type* hint,
        and whether the hint was ignored (the features are then to be marked as such).

        The type hint is expanded via the type hierarchy. When the name matches exactly and no
        row has the hinted type, the rows of the hinted type whose name contains all its words
        are returned ("Lac de Neuchâtel" for "Neuchâtel" as a lake). Without any, all the exact
        rows are kept, as the name is more reliable than the guessed type ("Emmental" guessed as
        a region is a valley). Fuzzy matches stay filtered: one of another type is likely
        another place.
        """
        normalized = normalize_name(name)
        indices = self._name_index.get(normalized, [])
        exact = bool(indices)
        if not exact:
            indices = self._fuzzy_search(normalized)
        if type is None:
            return indices, False

        hinted_types = get_hinted_types(type)
        logger.debug("Filtering results by type hint %r → types: %s", type, hinted_types)
        filtered = [idx for idx in indices if self._row_type(idx) in hinted_types]
        if filtered or not exact:
            return filtered, False
        containing = [idx for idx in self._containing_search(normalized) if self._row_type(idx) in hinted_types]
        if containing:
            return containing, False
        return indices, True

    def _containing_search(self, normalized: str) -> list[int]:
        """Return the rows whose name contains every word of *normalized*, shortest name first."""
        keys = set.intersection(*(self._token_index.get(token, set()) for token in normalized.split()))
        rows = (idx for key in sorted(keys, key=lambda k: (len(k), k)) for idx in self._name_index[key])
        # A row can be indexed under several keys (IGN: with and without its article).
        return list(dict.fromkeys(rows))

    def _search_features(
        self, name: str, type: str | None, max_results: int, geometry_format: GeometryFormat, merge: bool
    ) -> list[Feature]:
        """
        Build the features of the rows matching *name* and the *type* hint, at most *max_results*,
        their geometry in *geometry_format*.

        With *merge*, same-name segments are merged before the cut. The features returned
        despite the type hint are marked.
        """
        # Filtered by type before building the (geometry-heavy) Feature for each row.
        indices, hint_ignored = self._match_indices(name, type)
        if merge:
            features = merge_segments([self._row_to_feature(idx) for idx in indices])[:max_results]
        else:
            features = [self._row_to_feature(idx) for idx in indices[:max_results]]
        if hint_ignored:
            mark_type_hint_ignored(features)
        return format_features(features, geometry_format)

    def _fuzzy_search(self, normalized: str, threshold: float = 75.0) -> list[int]:
        return fuzzy_search_index(normalized, self._token_index, self._name_index, threshold)

    def get_by_id(self, feature_id: str, geometry_format: GeometryFormat = "geojson") -> Feature | None:
        """
        Get a specific feature by its unique identifier.

        Args:
            feature_id: Unique identifier (e.g. a UUID, ``cleabs`` string, or row index).
            geometry_format: Format of the feature's geometry, as for ``search``.

        Returns:
            The matching Feature dict, its geometry in ``geometry_format``, or None if not found.
        """
        self._ensure_loaded()
        assert self._gdf is not None

        if self._id_col:
            matches = self._gdf[self._gdf[self._id_col].astype(str) == feature_id]
            if not matches.empty:
                return format_features([self._row_to_feature(matches.index[0])], geometry_format)[0]

        # Fallback: try as row index
        try:
            idx = int(feature_id)
            if 0 <= idx < len(self._gdf):
                return format_features([self._row_to_feature(idx)], geometry_format)[0]
        except ValueError:
            pass

        return None
