# Cut Feature Guide

The cut feature allows you to make arbitrary line cuts through your image data with precise integration and binning controls.

## Overview

A "cut" is a line drawn through the image where the program integrates pixel intensities in rectangular boxes along that line. This is useful for:
- Analyzing intensity profiles along arbitrary directions
- Studying features that don't align with image axes
- Extracting 1D data from 2D images

## How to Use

### 1. Load an Image

First, load an `.img` file using the **Add files** button in the Files dock, then select it in the workspace list.

### 2. Open the Cuts Dock

The Cuts dock should be visible on the right side of the window. If not, go to **View → Cuts** in the menu bar.

### 3. Create a Cut

1. Click the **"Make Cut"** button in the Cuts dock. A teal crosshair will follow your mouse to preview exactly where the next click will land.
2. Click once on the image to place the **Start** marker (green with a label)
3. Move the mouse to preview the cut direction (a cyan dashed guide line connects the Start marker to your cursor) and click again to place the **End** marker (magenta with a label)
4. A red dashed line will appear connecting the markers, and the cut profile will be computed automatically

### 4. Adjust the Cut

- **Drag the markers**: After creating a cut—or when recalling one from the list—you can drag either the Start or End marker to reposition it. The cut profile and saved coordinates update instantly.
- **Adjust cut width**: Use the **Cut width (⊥)** spinbox to control the width of integration boxes perpendicular to the cut line
- **Adjust step size**: Use the **Step along cut (∥)** spinbox to control the length of integration boxes parallel to the cut line (distance between consecutive boxes)
- **Units**: switch the spinboxes between **Pixels** and **HKL (r.l.u.)** with the Units radio buttons

### 5. View the Results

The cut profile is displayed in the "Cut Profile" plot showing:
- **X-axis**: Bin number (starting from 0)
- **Y-axis**: Integrated intensity for each bin

### 6. Visual Feedback

- **Green "Start" marker**: Indicates the first endpoint (draggable)
- **Magenta "End" marker**: Indicates the second endpoint (draggable)
- **Cyan dashed preview line**: Shows the prospective cut direction between the Start marker and your cursor while placing the End marker
- **Teal crosshair box**: Follows the cursor during cut placement to show exactly where the next click will land
- **Red dashed line**: The final cut line connecting the markers
- **Yellow dotted boxes**: Visual representation of the integration boxes (limited to 50 for performance)

### 7. Manage Multiple Cuts

- After creating a cut, it's automatically added to the "Active Cuts" list
- Select a cut from the list to view and modify it
- Click **"Delete Cut"** to remove the selected cut, or **"Delete All"** to clear the list
- Create multiple cuts by clicking "Make Cut" again

### 8. Fit, Auto-center, and Templates

- **Fit Cut** fits a peak to the selected cut profile and reports position,
  height, FWHM, and integrated intensity
- **Auto-center** snaps the selected cut onto the nearest peak
- **Split Peaks** divides a cut that spans several reflections into one cut
  per peak (with a confirmation dialog)
- **Save as template…** stores the current set of cuts; **Apply** recreates
  them on another file (or enable *Auto-apply to new files*)
- Cut profiles can be exported to CSV

## Parameters Explained

### Cut Width
The **width** of the integration box perpendicular to the cut line.
- Larger values integrate over a wider area around the line
- Smaller values provide more localized measurements
- Default: 1.0 pixel

### Step Size
The **length** of each integration box parallel to the cut line.
- Also the distance between consecutive boxes
- Larger values provide fewer, broader samples
- Smaller values provide more detailed profiles
- Default: 1.0 pixel

## Technical Details

### Partial Pixel Coverage
The integration algorithm accounts for partial pixel coverage using sub-pixel sampling:
- Each pixel is sampled on a 5×5 grid
- Only the portions of pixels inside the integration box are counted
- This provides more accurate results, especially for small bin/step sizes

### Integration Boxes
Each point on the cut profile represents the integrated intensity over a rectangular box:
- The box is centered on the cut line
- Width = bin size (perpendicular to line)
- Length = step size (parallel to line)
- Boxes are placed consecutively along the line

## Tips

1. **Start with default values**: The default cut width and step size (1.0) are a good starting point
2. **Adjust for noise**: Increase the cut width to average over more pixels if data is noisy
3. **Fine detail**: Decrease step size to capture fine details along the cut
4. **Check the boxes**: The yellow dotted boxes show where integration is happening - verify they cover your feature of interest
5. **Real-time updates**: All parameters update the profile in real-time, so experiment freely

## Example Workflow

1. Load your image
2. Identify a feature you want to analyze
3. Click "Make Cut" and place markers at the start and end of the feature
4. Adjust markers by dragging if needed
5. Adjust cut width / step size to optimize signal-to-noise and resolution
6. Read integrated intensities from the cut profile plot
7. Create additional cuts to compare different directions or features

## Keyboard Shortcuts

- **ESC** (while placing markers): Cancel cut creation mode

## Troubleshooting

**Cut profile is flat/zero**:
- Check that your cut line passes through regions with non-zero intensity
- Verify the image loaded correctly
- Try increasing the cut width to integrate over a larger area

**Performance issues**:
- The visualization limits box display to 50 boxes for performance
- All boxes are still computed for the profile, only the visualization is limited
- For very long cuts, consider increasing step size

**Markers not visible**:
- Markers are labeled circles (green for Start, magenta for End) and may be small if you're zoomed out
- Try zooming in on your cut region
- Check that the Cuts dock is visible (View → Cuts)

## Future Enhancements

Potential future additions to the cut feature:
- Uncertainty/error estimates
- Integration along curved paths
