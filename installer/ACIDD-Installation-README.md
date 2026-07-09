# ACIDD Installation Guide (Windows)

ACIDD (Arbitrary Cuts In Diffraction Data) is a desktop app for making arbitrary
line cuts through diffraction images with binning, peak finding, and fitting
(PySide6 + PyQtGraph + SciPy + fabio). This installer sets up ACIDD under your
Windows user account with its own private Python — no administrator rights, and
nothing else on the machine is changed.

---

## Quick Start

1. **Download** [`WINDOWS-install-ACIDD.bat`](https://github.com/ammerritt-gh/ACIDD-Arbitrary-Cuts-in-Diffraction-Data/blob/v1.0.0/installer/WINDOWS-install-ACIDD.bat)
   (open the link, then use the **Download raw file** button).
2. **Double-click** `WINDOWS-install-ACIDD.bat`.
3. **Wait** a few minutes for it to finish.
4. **Launch** ACIDD from the new **ACIDD** shortcut on your desktop.

You only need Windows 10/11 and an internet connection. You do **not** need Python
pre-installed — the installer downloads a private copy.

---

## What the installer does

`WINDOWS-install-ACIDD.bat` performs these steps automatically:

1. **Downloads uv** — a small, self-contained tool (pinned version, checksum-verified) to
   `%LOCALAPPDATA%\ACIDD\uv`.
2. **Installs Python 3.13** privately via uv (does not touch any system Python).
3. **Downloads ACIDD** from GitHub at the pinned release, into `%USERPROFILE%\ACIDD`.
4. **Creates a virtual environment** (`.venv`) and installs the exact pinned dependencies
   from `requirements.lock.txt`.
5. **Creates a desktop shortcut** ("ACIDD") pointing at the launcher menu.

### Installed components

| Component | Purpose |
|-----------|---------|
| uv | Python/venv manager (single binary) |
| Python 3.13 | Private runtime (provided by uv) |
| PySide6 | GUI framework |
| PyQtGraph | Interactive plotting |
| NumPy, SciPy | Numerics / fitting |
| fabio, Pillow | Diffraction-image and image I/O |

---

## Versioning

The installer pins a specific ACIDD release via the `ACIDD_VERSION` variable near the top
of the script. Release installers always pin a specific tag (e.g. `v1.0.0`).

To check which version is installed, open `%USERPROFILE%\ACIDD\INSTALL_INFO.txt`.

To **update to a newer release**, download and run that release's installer (it reinstalls
into the same location). To **repair the current release**, use **Update / repair** in the
launcher (or run `update-acidd.bat`).

---

## Using ACIDD

After installation, use the **ACIDD** desktop shortcut, which opens a small menu:

| Option | Description |
|--------|-------------|
| **[1] Run ACIDD** | Start the application |
| **[2] Update / repair** | Re-fetch the pinned release and reinstall dependencies |
| **[3] Open ACIDD folder** | Browse the install directory |
| **[4] Open ACIDD shell** | Command prompt with the venv activated |
| **[5] Exit** | Close the launcher |

### Scripts in `%USERPROFILE%\ACIDD`

| Script | Purpose |
|--------|---------|
| `ACIDD-Launcher.bat` | Menu launcher (recommended entry point) |
| `run-acidd.bat` | Launch ACIDD directly |
| `update-acidd.bat` | Re-fetch the pinned release and reinstall dependencies |

---

## Troubleshooting

### "Failed to download uv" / "Failed to download ACIDD source"
Check your internet connection and retry. If you are behind a corporate proxy, configure
Windows proxy settings first.

### "uv checksum mismatch"
The download was corrupted or tampered with. Re-run the installer. If it persists, the pinned
`UV_VERSION` may have been changed without updating `UV_SHA256` — see the design document.

### Import errors on launch (e.g. `No module named 'PySide6'`)
Use **[2] Update / repair** from the launcher (or run `update-acidd.bat`), which reinstalls
the pinned dependencies.

### The app does not start and the window closes immediately
Run `run-acidd.bat` directly from a command prompt so the error stays on screen, and report
the message at the issues link below.

---

## Uninstalling

Run [`WINDOWS-uninstall-ACIDD.bat`](https://github.com/ammerritt-gh/ACIDD-Arbitrary-Cuts-in-Diffraction-Data/blob/v1.0.0/installer/WINDOWS-uninstall-ACIDD.bat).
It removes `%USERPROFILE%\ACIDD`, the bundled uv under `%LOCALAPPDATA%\ACIDD`, and the
desktop shortcut. It does not remove a system-wide uv or anything else.

---

## Installation paths

| Item | Location |
|------|----------|
| uv binary | `%LOCALAPPDATA%\ACIDD\uv\uv.exe` |
| uv-managed Python | `%LOCALAPPDATA%\uv\python\...` (shared uv data dir) |
| ACIDD code | `%USERPROFILE%\ACIDD\` |
| Virtual environment | `%USERPROFILE%\ACIDD\.venv\` |
| Desktop shortcut | `%USERPROFILE%\Desktop\ACIDD.lnk` |

---

## Getting help

- **ACIDD issues**: https://github.com/ammerritt-gh/ACIDD-Arbitrary-Cuts-in-Diffraction-Data/issues
- **uv documentation**: https://docs.astral.sh/uv/
