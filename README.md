# Arby-Cut
Make arbitrary cuts in xy slices with binning.

## Overview

Arby-Cut provides tools for working with .img files using the fabio library. It allows users to:
- Open .img files
- View external (H, K, L) coordinates for each pixel
- View internal (x, y) coordinates for each pixel
- Read pixel values at specific coordinates

## Installation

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
from arby_cut import ImgReader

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
from arby_cut import ImgReader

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
