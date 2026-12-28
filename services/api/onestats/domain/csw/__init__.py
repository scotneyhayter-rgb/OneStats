"""CSW / TasStats scorecard import (licensed, private).

Parse match scorecards exported by the CSW/TasStats desktop app (one match per CSV) into a structured
match object (:mod:`onestats.domain.csw.parser`, pure / zero-I/O) and load them into a chosen workspace
as PRIVATE, ``source_system='csw'`` UNAPPROVED drafts via the existing draft/verify path
(:mod:`onestats.domain.csw.importer`).

CSW data is licensed third-party data for the owner's PERSONAL, NON-COMMERCIAL, non-distributed use
only. It must stay private: everything is tagged ``source_system='csw'`` and enters as an unapproved
draft, and :mod:`onestats.domain.csw.guard` keeps it out of all public (published) output. The real
CSW export is never committed to the repository — tests use synthetic fixtures that mimic the format.
"""
from __future__ import annotations

from onestats.domain.csw.guard import CSW_SOURCE, NEVER_PUBLISH_SOURCES

__all__ = ["CSW_SOURCE", "NEVER_PUBLISH_SOURCES"]
