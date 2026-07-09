"""Session persistence for ACIDD.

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

# Column keys the Peak Report can display, in canonical order. The dialog and dock
# both validate against this set; unknown keys in a persisted config are ignored.
REPORT_COLUMN_KEYS = [
    "num", "name", "center", "direction", "integrated", "radius",
    "raw", "background", "height", "fwhm", "eta",
]
DEFAULT_REPORT_COLUMNS = ["num", "name", "center", "direction", "integrated"]


# Fallback defaults for the new-cut width (perpendicular) and step (along), per mode.
DEFAULT_BIN_PX = 1.0
DEFAULT_STEP_PX = 1.0
DEFAULT_BIN_HKL = 0.01
DEFAULT_STEP_HKL = 0.01


@dataclass
class AppConfig:
    """User preferences (as opposed to per-workspace state).

    ``report_columns`` is the ordered list of Peak Report column keys to show.
    ``default_cut_units`` picks which unit a new cut starts in. Width (perpendicular)
    and step (along) defaults are stored **per mode** -- pixel values are in px, HKL
    values in r.l.u. -- so switching the default mode swaps to sensible sizes.
    """

    report_columns: list[str] = field(default_factory=lambda: list(DEFAULT_REPORT_COLUMNS))
    default_cut_units: str = "pixels"      # "pixels" | "hkl"
    default_bin_px: float = DEFAULT_BIN_PX      # width perpendicular to cut, pixels
    default_step_px: float = DEFAULT_STEP_PX    # step along cut, pixels
    default_bin_hkl: float = DEFAULT_BIN_HKL    # width perpendicular to cut, r.l.u.
    default_step_hkl: float = DEFAULT_STEP_HKL  # step along cut, r.l.u.
    # Last folders used for importing .img files and exporting peak-report CSVs,
    # remembered across sessions so the file dialogs reopen where the user left off.
    last_import_dir: str = ""
    last_export_dir: str = ""
    # When True, Split Peaks asks the user to accept/deny each detected peak;
    # the dialog's "Always accept" button flips this off.
    confirm_split_peaks: bool = True

    def bin_for(self, mode: str) -> float:
        return self.default_bin_hkl if mode == "hkl" else self.default_bin_px

    def step_for(self, mode: str) -> float:
        return self.default_step_hkl if mode == "hkl" else self.default_step_px

    @classmethod
    def from_dict(cls, data: dict | None) -> "AppConfig":
        """Build defensively from persisted data; bad/missing fields fall back."""
        data = data if isinstance(data, dict) else {}
        cols = [c for c in (data.get("report_columns") or []) if c in REPORT_COLUMN_KEYS]
        units = data.get("default_cut_units")

        def _num(key: str, fallback: float) -> float:
            try:
                return float(data.get(key, fallback))
            except (TypeError, ValueError):
                return fallback

        # Legacy single-value fields (pre per-mode) seed the pixel pair if present.
        legacy_bin = _num("default_bin_size", DEFAULT_BIN_PX)
        legacy_step = _num("default_step_size", DEFAULT_STEP_PX)
        return cls(
            report_columns=cols or list(DEFAULT_REPORT_COLUMNS),
            default_cut_units="hkl" if units == "hkl" else "pixels",
            default_bin_px=_num("default_bin_px", legacy_bin),
            default_step_px=_num("default_step_px", legacy_step),
            default_bin_hkl=_num("default_bin_hkl", DEFAULT_BIN_HKL),
            default_step_hkl=_num("default_step_hkl", DEFAULT_STEP_HKL),
            last_import_dir=str(data.get("last_import_dir") or ""),
            last_export_dir=str(data.get("last_export_dir") or ""),
            confirm_split_peaks=bool(data.get("confirm_split_peaks", True)),
        )


@dataclass
class Session:
    """Persisted application state.

    ``cuts`` maps an absolute file path to the list of that file's cut-data dicts
    (the same dicts stored in each cuts-list item's ``UserRole``).

    ``templates`` maps a template name to a list of portable template-cut dicts
    (see ``acidd.cut_template``); ``active_template`` is the currently selected
    one; ``auto_apply_template`` applies it to newly loaded files with no cuts.
    """

    files: list[str] = field(default_factory=list)          # workspace order
    active_file: str | None = None
    cuts: dict[str, list[dict]] = field(default_factory=dict)
    areas: dict[str, list[dict]] = field(default_factory=dict)
    templates: dict[str, list[dict]] = field(default_factory=dict)
    active_template: str | None = None
    auto_apply_template: bool = False
    app_config: AppConfig = field(default_factory=AppConfig)
    version: int = SESSION_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def session_path() -> Path:
    """Repo-local session file: ``<repo root>/config/session.json``.

    This module lives at ``<repo root>/acidd/session.py``, so the repo root is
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
            app_config=AppConfig.from_dict(data.get("app_config")),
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
