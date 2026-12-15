# ACIDD — Arbitrary Cuts In Diffraction Data

PySide6 + pyqtgraph desktop GUI for cutting and analyzing single-crystal
diffraction `.img` data from the CrysAlisPro ecosystem. Load an unwarp
reciprocal-space layer (or a raw rotation frame), draw arbitrary 1-D line cuts,
and read integrated intensity profiles with peak fitting in pixel or HKL (r.l.u.)
coordinates. Importable package `acidd` (formerly *Arby-Cut*); the GUI is a thin
shell over it.

---

## Quick Reference

- **Language / runtime:** Python ≥ 3.13. The launchers pin **3.13** exactly via `uv`.
- **Frameworks:** PySide6 (Qt), pyqtgraph; fabio, numpy, scipy, Pillow.
- **Entrypoint:** `main.py` — the sole entrypoint. There is **no CLI**; it builds a `QMainWindow` with dock widgets. (`example_usage.py` is a package demo, not the app.)
- **Run:** double-click `run.bat` / `run-acidd.bat`; dev bootstrap `run-acidd-dev.bat` (creates `.venv`, installs pins); `ACIDD-Launcher.bat` is the interactive menu; `update-acidd.bat` re-downloads a release.
- **Build the dev venv (verified):** `uv venv .venv --python 3.13` then `uv pip install --python .venv\Scripts\python.exe -r requirements.lock.txt`.
- **Config:** `AppConfig` dataclass in `acidd/session.py`; persisted as atomic JSON at `config/session.json`. That file is **runtime-generated local state, not source** — never hand-edit it or commit it as a fixture.
- **Dependency manager:** `uv` (with pinned `requirements.lock.txt`); loose set in `requirements.txt`.
- **Test command:** `.venv\Scripts\python.exe -m pytest tests/` — but **pytest is not in the lock file** (see Verification).

---

## Domain Concepts

### Pixel → HKL is the load-bearing domain, and it has two independent converters
Both live in `acidd/models/pixel_converter.py`, both vectorized through `_GridMixin`:

- **`AffinePlaneConverter`** — for CrysAlisPro *unwarp reciprocal-layer* images. A precomputed affine map (`hkl = Os + B⁻¹·q`) from `.dcunwarp` metadata: origin `Os`, in-plane axes `L1`/`L2`, Busing–Levy `B`. **No goniometer** — the layer is already in reciprocal space.
- **`GoniometerConverter`** — for raw rotation frames. The full pipeline `h = (UB)⁻¹ · R⁻¹ · (k_f − k_i)`, working in the Oxford-Diffraction e-frame. Beyond the origin test (beam-centre pixel → Q≈0 → hkl≈0) its signs are **provisional**; full Bragg validation is future work (`docs/dev/TODO.md`).

Which converter applies depends on the input file type; do not assume one path.

### The rotation composition is the historical bug class
In `GoniometerConverter.__init__` (`pixel_converter.py` ~451-455) the sample
rotation is `R = R_ω(−ω) · R_κ(−κ) · R_φ(−φ)` — **omega outermost, negative
angles**, per the Oxford-Diffraction convention. **Silent failure:** a wrong
composition order (or a flipped sign) produces plausible-looking HKL values that
are simply wrong — no exception, no assertion trips; the whole reciprocal map is
silently rotated by tens of degrees. `docs/dev/Conversion_Report.md` is the
authoritative reference for every frame, axis, and sign here.

---

## Before You Touch X

| Task area | Read first |
|---|---|
| Any coordinate math in `acidd/models/` (converters, `crystal.py`, UB/B, rotations) | `docs/dev/Conversion_Report.md` — **mandatory**, before writing a line |
| Cut UI / cut computation | `CUT_FEATURE_GUIDE.md`, `docs/dev/CUT_FEATURE_DIAGRAM.md` |
| Overall architecture / what's implemented | `README.md` → `docs/dev/IMPLEMENTATION_SUMMARY.md` |
| Windows installer / launcher changes | `installer/ACIDD-Installation-README.md`, `docs/dev/ACIDD_Windows_Installer_Design_Document.md` |

---

## Project Structure

```text
ACIDD/
├── main.py                       # THE entrypoint: QMainWindow + docks (no CLI)
├── run*.bat / update-acidd.bat   # operator launchers (venv resolved inside)
├── acidd/                        # importable package
│   ├── img_reader.py             # fabio-based .img reader; public facade ImgReader
│   ├── session.py                # AppConfig + JSON session persistence
│   ├── cut_template.py           # portable HKL-aware cut templates
│   ├── peak_fit.py               # pseudo-Voigt fitting
│   ├── peak_find_2d.py / integrate_area.py
│   ├── pixel_converter.py        # LEGACY shim -> re-exports acidd.models (see anti-patterns)
│   ├── models/
│   │   ├── pixel_converter.py    # LIVE converters (Affine + Goniometer)
│   │   ├── crystal.py            # Busing–Levy B matrix
│   │   ├── dcunwarp_reader.py    # .dcunwarp metadata
│   │   └── par_reader.py         # CrysAlisPro .par geometry (UB, distance, beam centre)
│   └── views/                    # docks + dialogs (Qt widgets only)
├── config/                       # runtime-generated session.json (local state)
├── data/                         # sample TaSe2 .img/.par (test/demo inputs)
├── hklcuts-0.1.1.6/              # THIRD-PARTY reference package — NOT ACIDD code
└── tests/                        # pytest, 8 files
```

---

## Module Ownership

- **`acidd/models/`** owns all coordinate/crystallographic math (pixel↔HKL, UB, B, rotations, `.par`/`.dcunwarp` parsing). It owns **no** Qt/UI code.
- **`acidd/views/`** owns Qt widgets and their layout only. It does **not** own domain math — cut geometry, fitting, and conversion belong in the package modules, called from the views.
- **`acidd/img_reader.py`** is the public facade for reading images; external/scripting code goes through `ImgReader`, not fabio directly.

---

## Anti-Patterns (project-specific)

- **Editing `acidd/pixel_converter.py` thinking it is live.** It is a backward-compat shim that re-exports `acidd.models.pixel_converter`. Real converters live under `acidd/models/`. Editing the shim changes nothing and misleads the next reader.
- **Touching `hklcuts-0.1.1.6/`.** It is a vendored third-party comparison package (`corregis/hklcuts` from Anaconda), not part of ACIDD. Changes there are out of scope; compare against it (see `hklcuts-0.1.1.6/HKLCUTS_COMPARISON.md`) but don't modify it.
- **Committing `config/session.json` or `.venv/`.** Both are runtime-generated local state.
- **Putting domain math in `views/`.** Keep the GUI a thin shell over the package (the architecture doctrine); logic that could be unit-tested belongs in `acidd/`.

---

## Verification

Cheapest first. Use the launcher-built `.venv`:

1. **Import check:** `.venv\Scripts\python.exe -c "import acidd"` (currently prints version 1.0.0).
2. **Tests:** `.venv\Scripts\python.exe -m pytest tests/` → **94 tests: 92 passed, 2 skipped** (as of 2026-07-12). **`pytest` is NOT in `requirements.lock.txt`** — a fresh launcher-built venv fails the README's test command with `No module named pytest`. Install it first: `uv pip install --python .venv\Scripts\python.exe pytest`. Silent failure otherwise: agents read the "No module named pytest" error as a broken repo rather than a missing dev-only dependency.
3. **Do not launch the GUI to verify** in a headless/agent session — assert only what the package and tests confirm.

---

## Reference Documents

- `docs/dev/Conversion_Report.md` — coordinate conventions, frames, signs (**authoritative**)
- `docs/dev/IMPLEMENTATION_SUMMARY.md` — what's built
- `docs/dev/CUT_FEATURE_DIAGRAM.md`, `CUT_FEATURE_GUIDE.md` — the cut feature
- `docs/dev/TODO.md` — known gaps (incl. Goniometer sign validation)
- `installer/ACIDD-Installation-README.md` — install / update / uninstall
- `README.md` — user-facing getting started

---

*Last updated: 2026-07-12.*

## Declarations

Read by the acs runtime (`acs-job`): the test command land runs, and the Handbook UI set this repository marks.

```acs
test-command: V:\APE\Science\ACIDD\.venv\Scripts\python.exe -m pytest tests/ -q
handbook-sets: ui-professional
```
