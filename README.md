# ACIDD — Arbitrary Cuts In Diffraction Data
Make arbitrary cuts in xy slices with binning.

## Overview

ACIDD provides tools for working with .img files using the fabio library. It allows users to:
- Open .img files
- View external (H, K, L) coordinates for each pixel
- View internal (x, y) coordinates for each pixel
- Read pixel values at specific coordinates
- **Create arbitrary line cuts with precise integration and binning** ✨ NEW!

## Quick start (Windows — no Python needed)

Double-click **`run.bat`** (or run `.\run.ps1` in PowerShell).

On the first run it downloads everything it needs — a small tool called
[uv](https://docs.astral.sh/uv/), its own Python 3.13, and the required
packages — into a local `.venv`. **Nothing has to be preinstalled**, not even
Python. Internet is required only the first time; later runs are fast and work
offline. If setup fails, the window stays open showing the error.

## Installation (developers)

If you already manage your own Python environment:

```bash
pip install -r requirements.txt
```

Or install in development mode:

```bash
pip install -e .
```

## Usage

### Basic Usage

```python
from acidd import ImgReader

# Open an .img file
reader = ImgReader("path/to/your/file.img")

# Get image dimensions
shape = reader.get_shape()
print(f"Image shape: {shape}")

# Get pixel value at internal coordinates (x, y)
value = reader.get_pixel_value(x=100, y=150)
print(f"Pixel value: {value}")

# Get internal coordinates
internal = reader.get_internal_coordinates(x=100, y=150)
print(f"Internal coords: {internal}")  # {'x': 100, 'y': 150}

# Get external (H, K, L) coordinates
external = reader.get_external_coordinates(x=100, y=150)
print(f"External coords: {external}")  # {'H': ..., 'K': ..., 'L': ...}

# Get complete pixel information
pixel_info = reader.get_pixel_info(x=100, y=150)
print(pixel_info)
# {
#   'internal': {'x': 100, 'y': 150},
#   'external': {'H': ..., 'K': ..., 'L': ...},
#   'value': ...
# }

# Close the reader when done
reader.close()
```

### Using Context Manager

```python
from acidd import ImgReader

with ImgReader("path/to/your/file.img") as reader:
    pixel_info = reader.get_pixel_info(x=100, y=150)
    print(pixel_info)
# File is automatically closed
```

### Command Line Example

Run the example script:

```bash
python example_usage.py path/to/your/file.img

# Or with specific coordinates
python example_usage.py path/to/your/file.img 100 150
```

### GUI Launcher

Start a PySide6 interface with dockable panels for loading `.img`
files via the standard file dialog:

```bash
python main.py
```

Once running, click **Load .img File** to open a dialog, choose a file, and the
window will display:

- A grayscale preview of the image (auto-scaled to fit the window) in a dockable panel
- Live coordinate readouts as you move the mouse (x/y, H/K/L, and pixel value)
- Image dimensions, pixel statistics (min/max/mean/center), and a header preview in a dockable file information panel
- Min/Max intensity sliders (actual pixel values) plus a linear/log display toggle in a dockable view controls panel
- **Cuts dock** for creating arbitrary line cuts with adjustable binning parameters

The interface uses QDockWidget, allowing you to rearrange, float, and resize panels as needed.

### Cut Feature

Create arbitrary line cuts through your image data with precise integration:

1. Click **Make Cut** in the Cuts dock (a teal crosshair follows your cursor while cut mode is active)
2. Click to place the green **Start** marker, move the mouse to preview the cyan guide line, then click to place the magenta **End** marker
3. Drag either marker at any time to refine the cut—saved cuts update automatically
4. Adjust bin size (width) and step size (spacing) with the spinboxes
5. View the integrated intensity profile in real-time

See [CUT_FEATURE_GUIDE.md](CUT_FEATURE_GUIDE.md) for detailed usage instructions.

## Troubleshooting

- **Fabio missing**: The `ImgReader` relies on the [fabio](https://www.silx.org/doc/fabio/latest/getting_started.html)
    library. Install all dependencies with `pip install -r requirements.txt`.
- **Verify your file**: Run the quick check below. If it prints the shape and a
    sample pixel value, fabio can read your file and the GUI should work as well.

```bash
python -c "import fabio; img = fabio.open(r'data/TaSe2_2_0002_0035_unwarp_1_030_0p8.img'); print('shape:', img.data.shape); print('center pixel:', img.data[img.data.shape[0]//2, img.data.shape[1]//2])"
```

- **Still failing?** Note the exact error message shown in the console or GUI
    dialog and share it; the message already includes the filename and the reason
    raised by fabio.

## API Reference

### ImgReader Class

#### Methods

- `__init__(filepath=None)`: Initialize reader, optionally opening a file
- `open(filepath)`: Open a .img file
- `get_data()`: Get raw image data as numpy array
- `get_shape()`: Get image dimensions (height, width)
- `get_pixel_value(x, y)`: Get pixel value at internal coordinates
- `get_internal_coordinates(x, y)`: Get validated internal (x, y) coordinates
- `get_external_coordinates(x, y)`: Get external (H, K, L) coordinates
- `get_pixel_info(x, y)`: Get complete pixel information (coordinates + value)
- `get_header()`: Get image header metadata
- `close()`: Close the image and free resources

## External Coordinates

The `get_external_coordinates()` method attempts to compute reciprocal space coordinates (H, K, L) based on image header metadata. The transformation depends on your experimental setup.

By default, the method looks for these header keys:
- `H_START`, `H_STEP`: For H coordinate calculation
- `K_START`, `K_STEP`: For K coordinate calculation  
- `L_START` or `L_VALUE`: For L coordinate

You may need to customize the coordinate transformation based on your specific instrument and experimental setup.

## Requirements

- Python >= 3.7
- fabio >= 0.14.0
- numpy >= 1.20.0

## License

See repository for license information.
