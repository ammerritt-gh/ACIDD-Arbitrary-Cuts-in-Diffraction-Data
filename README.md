# ACIDD — Arbitrary Cuts In Diffraction Data

**Version 1.0.0** · [GPL-3.0-or-later](LICENSE)

ACIDD is a desktop GUI for exploring single-crystal diffraction images and
extracting quantitative 1-D line cuts from them. Load CrysAlisPro unwarp
reciprocal-space layers (or raw rotation frames), draw arbitrary cuts through
the data, and get integrated intensity profiles with peak fitting — in pixel
or HKL (r.l.u.) coordinates.

![ACIDD main window](docs/images/acidd-main-window.png)

## Features

- Open `.img` diffraction images (via [fabio](https://www.silx.org/doc/fabio/latest/)),
  with a multi-file workspace
- Pixel → HKL coordinate mapping from sibling `.dcunwarp`/`.par` metadata,
  with live H/K/L readout under the cursor
- **Arbitrary line cuts** with adjustable integration width and step size,
  in pixels or r.l.u.
- Peak fitting per cut (position, height, FWHM, integrated intensity),
  auto-centering, peak splitting, and 2-D area integration
- Cut templates: save a set of cuts and re-apply it to other files
- Session persistence — files, cuts, and layout are restored on restart
- Dockable panels (rearrange, float, resize), linear/log intensity scaling,
  CSV export of cut profiles

![Cut profile with peak fit](docs/images/acidd-cut-profile.png)

## Installation

### Windows installer (recommended)

Download [`installer/WINDOWS-install-ACIDD.bat`](installer/WINDOWS-install-ACIDD.bat)
and double-click it. It installs ACIDD into your user profile (no admin
rights), fetches a checksum-verified copy of [uv](https://docs.astral.sh/uv/)
and Python 3.13, and creates a desktop shortcut. See the
[installation guide](installer/ACIDD-Installation-README.md) for details,
updating, and uninstalling.

### From a clone (Windows — no Python needed)

Clone the repository and double-click **`run.bat`**. On first run it
downloads uv, its own Python 3.13, and the pinned dependencies into a local
`.venv`; nothing has to be preinstalled. Internet is required only the first
time. If setup fails, the window stays open showing the error.

### Developers (any platform)

The launchers above are Windows-only, but the code itself is cross-platform.
With Python ≥ 3.13:

```bash
pip install -r requirements.txt
python main.py
```

Or install the package in development mode with `pip install -e .`
(`requirements.lock.txt` holds the exact pinned versions the launchers use).

## Usage

Start the GUI (`python main.py`, `run.bat`, or the desktop shortcut), then:

1. Click **Add files** in the Files dock and pick one or more `.img` files.
   If a matching `.dcunwarp` and `.par` file sit next to the image, ACIDD
   maps pixels to HKL automatically and shows r.l.u. coordinates in the
   header bar.
2. Click **Make Cut** in the Cuts dock, click to place the start marker,
   then click again to place the end marker. Drag either marker at any time
   to refine the cut.
3. Adjust **Cut width** (integration width perpendicular to the cut) and
   **Step along cut** with the spinboxes — the profile updates live.
4. Use **Fit Cut** to fit the peak in the selected cut, **Auto-center** to
   snap the cut onto the nearest peak, and **Split Peaks** to divide a cut
   spanning several reflections.
5. Save the current set of cuts as a **template** and apply it to other
   files, or enable *Auto-apply to new files*.

See [CUT_FEATURE_GUIDE.md](CUT_FEATURE_GUIDE.md) for a detailed walkthrough
of the cut feature.

Your session (workspace files, cuts, dock layout) is saved automatically to
`config/session.json` and restored on the next start.

### Scripting with the `acidd` package

The GUI is built on an importable package you can use directly:

```python
from acidd import ImgReader

with ImgReader("path/to/your/file.img") as reader:
    print(reader.get_shape())
    print(reader.get_pixel_info(x=100, y=150))
```

`example_usage.py` is a small command-line demo:

```bash
python example_usage.py path/to/your/file.img 100 150
```

## Troubleshooting

- **File won't open**: ACIDD reads images through fabio. Check that fabio can
  read your file:

  ```bash
  python -c "import fabio; img = fabio.open(r'path\to\your\file.img'); print(img.data.shape)"
  ```

- **No HKL coordinates**: the pixel → HKL mapping needs the `.dcunwarp` and
  `.par` files produced alongside CrysAlisPro unwarp layers. Without them
  ACIDD still works in pixel coordinates.
- **Still failing?** Note the exact error message shown in the console or GUI
  dialog — it includes the filename and the reason raised by fabio — and
  [open an issue](https://github.com/ammerritt-gh/ACIDD-Arbitrary-Cuts-in-Diffraction-Data/issues).

## Requirements

- Python ≥ 3.13 (the Windows launchers install this automatically)
- fabio, numpy, scipy, Pillow, PySide6, pyqtgraph — see
  [requirements.txt](requirements.txt) (loose) and
  [requirements.lock.txt](requirements.lock.txt) (exact pins)

## Development

- Run the test suite: `python -m pytest tests/`
- Internal design notes live in [docs/dev/](docs/dev/)

## License

ACIDD is free software, released under the
[GNU General Public License v3.0 or later](LICENSE).
