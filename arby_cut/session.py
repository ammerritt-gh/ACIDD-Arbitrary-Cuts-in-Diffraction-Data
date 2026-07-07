"""Session persistence for Arby-Cut.

Stores the workspace (list of loaded files), the active file, and the cuts tied to
each file in a single JSON document. Saving is atomic (write to a temp file, then
replace) and loading is tolerant: a missing or corrupt file yields an empty session
rather than raising, so a bad file never blocks startup.

Mirrors PUFFIN's ``dataio/configuration.py`` save/load pattern.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SESSION_VERSION = 1


@dataclass
class Session:
    """Persisted application state.

    ``cuts`` maps an absolute file path to the list of that file's cut-data dicts
    (the same dicts stored in each cuts-list item's ``UserRole``).

    ``templates`` maps a template name to a list of portable template-cut dicts
    (see ``arby_cut.cut_template``); ``active_template`` is the currently selected
    one; ``auto_apply_template`` applies it to newly loaded files with no cuts.
    """

    files: list[str] = field(default_factory=list)          # workspace order
    active_file: str | None = None
    cuts: dict[str, list[dict]] = field(default_factory=dict)
    areas: dict[str, list[dict]] = field(default_factory=dict)
    templates: dict[str, list[dict]] = field(default_factory=dict)
    active_template: str | None = None
    auto_apply_template: bool = False
    version: int = SESSION_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def session_path() -> Path:
    """Repo-local session file: ``<repo root>/config/session.json``.

    This module lives at ``<repo root>/arby_cut/session.py``, so the repo root is
    the parent of this file's directory.
    """
    repo_root = Path(__file__).resolve().parent.parent
    return repo_root / "config" / "session.json"


def load_session(path: Path | None = None) -> Session:
    """Load the session, returning an empty ``Session`` if missing or unreadable."""
    path = Path(path) if path is not None else session_path()
    if not path.exists():
        return Session()
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        files = data.get("files") or []
        cuts = data.get("cuts") or {}
        areas = data.get("areas") or {}
        templates = data.get("templates") or {}
        return Session(
            files=[str(p) for p in files if isinstance(p, str)],
            active_file=data.get("active_file"),
            cuts={
                str(p): [c for c in clist if isinstance(c, dict)]
                for p, clist in cuts.items()
                if isinstance(clist, list)
            },
            areas={
                str(p): [a for a in alist if isinstance(a, dict)]
                for p, alist in areas.items()
                if isinstance(alist, list)
            },
            templates={
                str(name): [c for c in clist if isinstance(c, dict)]
                for name, clist in templates.items()
                if isinstance(clist, list)
            },
            active_template=data.get("active_template"),
            auto_apply_template=bool(data.get("auto_apply_template", False)),
            version=int(data.get("version", SESSION_VERSION)),
        )
    except Exception:
        # Corrupt/unreadable session must never block startup.
        return Session()


def save_session(session: Session, path: Path | None = None) -> None:
    """Write the session atomically (temp file + replace)."""
    path = Path(path) if path is not None else session_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(session.to_dict(), f, indent=2)
    tmp.replace(path)
