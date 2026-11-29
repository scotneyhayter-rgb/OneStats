"""Awards Centre & Trophy Cabinet domain (Phase 2).

The canonical award-identity model: a permanent ``award_definition`` with effective-dated
``award_version`` rows, physical trophies, configurable design periods, and a single canonical
``award_presentation`` record (with recipients) that every display reads. Nothing is inferred or
invented — unknown stays unknown, and existing recognition records are only linked, never re-keyed.
"""
from __future__ import annotations

from onestats.domain.awards import (
    cabinet,
    candidates,
    definitions,
    design_periods,
    designs,
    heritage,
    historical,
    integration,
    premierships_cab,
    presentations,
    publish,
)

__all__ = ["cabinet", "candidates", "definitions", "design_periods", "designs", "heritage",
           "historical", "integration", "premierships_cab", "presentations", "publish"]
