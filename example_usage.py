#!/usr/bin/env python3
"""
Example script demonstrating the usage of Arby-Cut ImgReader.

This script shows how to:
- Open a .img file
- Get internal (x, y) coordinates
- Get external (H, K, L) coordinates
- Read pixel values
"""

import sys
from arby_cut import ImgReader


def main():
    """Main function to demonstrate ImgReader usage."""
    
    if len(sys.argv) < 2:
        print("Usage: python example_usage.py <path_to_img_file> [x] [y]")
        print("\nExample:")
        print("  python example_usage.py data.img")
        print("  python example_usage.py data.img 100 150")
        sys.exit(1)
    
    filepath = sys.argv[1]
    
    # Open the .img file
    print(f"Opening file: {filepath}")
    reader = ImgReader(filepath)
    
    # Display basic information
    print(f"\nImage shape: {reader.get_shape()}")
    print(f"Dimensions: {reader.get_shape()[1]} x {reader.get_shape()[0]} (width x height)")
    
    # Display header information
    header = reader.get_header()
    if header:
        print(f"\nHeader keys: {list(header.keys())[:10]}...")  # Show first 10 keys
    
    # If coordinates are provided, show pixel information
    if len(sys.argv) >= 4:
        x = int(sys.argv[2])
        y = int(sys.argv[3])
        
        print(f"\n{'='*60}")
        print(f"Pixel information at position ({x}, {y}):")
        print(f"{'='*60}")
        
        try:
            pixel_info = reader.get_pixel_info(x, y)
            
            print(f"\nInternal coordinates:")
            print(f"  x: {pixel_info['internal']['x']}")
            print(f"  y: {pixel_info['internal']['y']}")
            
            print(f"\nExternal coordinates (H, K, L):")
            print(f"  H: {pixel_info['external']['H']:.6f}")
            print(f"  K: {pixel_info['external']['K']:.6f}")
            print(f"  L: {pixel_info['external']['L']:.6f}")
            
            print(f"\nPixel value: {pixel_info['value']}")
            
        except IndexError as e:
            print(f"\nError: {e}")
    else:
        # Show information for a few sample pixels
        print(f"\n{'='*60}")
        print("Sample pixel information:")
        print(f"{'='*60}")
        
        height, width = reader.get_shape()
        sample_coords = [
            (0, 0),
            (width // 2, height // 2),
            (width - 1, height - 1)
        ]
        
        for x, y in sample_coords:
            try:
                pixel_info = reader.get_pixel_info(x, y)
                print(f"\nPixel at ({x}, {y}):")
                print(f"  External (H, K, L): ({pixel_info['external']['H']:.2f}, "
                      f"{pixel_info['external']['K']:.2f}, {pixel_info['external']['L']:.2f})")
                print(f"  Value: {pixel_info['value']}")
            except Exception as e:
                print(f"\nError reading pixel at ({x}, {y}): {e}")
    
    # Close the reader
    reader.close()
    print(f"\n{'='*60}")
    print("Done!")


if __name__ == "__main__":
    main()
