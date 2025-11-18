#!/usr/bin/env python3
"""
Simple test to verify cut computation logic works correctly.
"""

import numpy as np
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from arby_cut.view_model import ImgReaderViewModel


def test_cut_computation():
    """Test the cut computation with a synthetic image."""
    print("Testing cut computation logic...")
    
    # Create a simple test image
    width, height = 100, 100
    test_data = np.ones((height, width), dtype=np.float32) * 10.0
    
    # Add a bright spot in the middle
    test_data[45:55, 45:55] = 100.0
    
    # Create a ViewModel and monkey-patch the data
    vm = ImgReaderViewModel()
    vm.image_size = (width, height)
    
    # Monkey-patch get_data to return our test data

    vm.get_data = lambda: test_data
    
    # Test cut computation - horizontal cut through the bright spot
    x1, y1 = 20.0, 50.0
    x2, y2 = 80.0, 50.0
    bin_size = 5.0
    step_size = 2.0
    
    print(f"\nComputing cut from ({x1}, {y1}) to ({x2}, {y2})")
    print(f"Bin size: {bin_size}, Step size: {step_size}")
    
    try:
        bin_numbers, intensities = vm.compute_cut(x1, y1, x2, y2, bin_size, step_size)
        
        print(f"\nResults:")
        print(f"  Number of bins: {len(bin_numbers)}")
        print(f"  Intensity range: [{intensities.min():.2f}, {intensities.max():.2f}]")
        print(f"  Mean intensity: {intensities.mean():.2f}")
        
        # Check that we got reasonable results
        assert len(bin_numbers) > 0, "No bins computed"
        assert len(bin_numbers) == len(intensities), "Mismatch in array lengths"
        assert intensities.min() >= 0, "Negative intensities found"
        
        # The cut should pass through the bright spot, so max intensity should be higher
        max_intensity = intensities.max()
        # Compute baseline intensity using the actual integration function over a uniform region
        # We'll use a box at the left edge, away from the bright spot
        baseline_center_x, baseline_center_y = 10.0, 10.0
        # Use the same orientation as the cut (horizontal)
        ux, uy = (x2 - x1), (y2 - y1)
        norm = np.hypot(ux, uy)
        ux, uy = ux / norm, uy / norm
        # Perpendicular vector
        px, py = -uy, ux
        baseline_intensity = vm._integrate_box(
            test_data, test_data.shape[1], test_data.shape[0],
            baseline_center_x, baseline_center_y,
            ux, uy, px, py,
            bin_size, step_size
        )
        print(f"  Baseline intensity (edge): ~{baseline_intensity:.2f}")
        print(f"  Max intensity (through bright spot): {max_intensity:.2f}")
        
        # Verify that passing through the bright spot increases intensity
        assert max_intensity > baseline_intensity * 2, "Cut did not detect bright spot"
        
        print("\n✓ Cut computation test passed!")
        return True
        
    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_partial_pixel_coverage():
    """Test the partial pixel coverage algorithm."""
    print("\nTesting partial pixel coverage...")
    
    vm = ImgReaderViewModel()
    
    # Test point-in-polygon
    square = [(0, 0), (1, 0), (1, 1), (0, 1)]
    
    # Point clearly inside
    assert vm._point_in_polygon(0.5, 0.5, square), "Point inside square not detected"
    
    # Point clearly outside
    assert not vm._point_in_polygon(2.0, 2.0, square), "Point outside square incorrectly detected"
    
    # Point on edge (behavior may vary)
    edge_test = vm._point_in_polygon(0.0, 0.5, square)
    print(f"  Point on edge: {edge_test} (algorithm-dependent)")
    
    print("✓ Partial pixel coverage test passed!")
    return True


def test_integration_box():
    """Test the integration box calculation."""
    print("\nTesting integration box...")
    
    # Create a uniform image
    test_data = np.ones((50, 50), dtype=np.float32) * 5.0
    
    vm = ImgReaderViewModel()
    vm.get_data = lambda: test_data
    
    # Test a simple box in the center
    width, height = 50, 50
    center_x, center_y = 25.0, 25.0
    ux, uy = 1.0, 0.0  # Horizontal
    px, py = 0.0, 1.0  # Vertical
    length, width_perp = 10.0, 10.0
    
    result = vm._integrate_box(
        test_data, width, height,
        center_x, center_y,
        ux, uy, px, py,
        length, width_perp
    )
    
    # Expected: area * value = 10*10*5 = 500 (approximately, due to partial pixels)
    expected = length * width_perp * 5.0
    print(f"  Integrated intensity: {result:.2f}")
    print(f"  Expected (approximate): {expected:.2f}")
    
    # Allow some tolerance due to edge effects and sub-pixel sampling
    tolerance = expected * 0.2  # 20% tolerance
    assert abs(result - expected) < tolerance, f"Integration result {result} too far from expected {expected}"
    
    print("✓ Integration box test passed!")
    return True


if __name__ == "__main__":
    print("="*60)
    print("Cut Feature Unit Tests")
    print("="*60)
    
    all_passed = True
    all_passed &= test_partial_pixel_coverage()
    all_passed &= test_integration_box()
    all_passed &= test_cut_computation()
    
    print("\n" + "="*60)
    if all_passed:
        print("All tests passed! ✓")
        sys.exit(0)
    else:
        print("Some tests failed! ✗")
        sys.exit(1)
