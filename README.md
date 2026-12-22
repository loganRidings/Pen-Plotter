# Bambu Lab A1 Pen Plotter

Convert images to G-code for drawing with a pen attached to a Bambu Lab A1 3D printer.

## Overview

This project provides tools to transform images into toolpaths for a pen plotter setup on a Bambu Lab A1. The workflow consists of two main steps:

1. **Cross-Hatch Converter** - Convert photos/complex images into line-based representations
2. **Image to G-Code** - Convert line drawings to printer-compatible G-code

## Project Structure

```
├── cross_hatch_converter.py    # Convert images to cross-hatched line art
├── image_to_gcode.py           # Convert line drawings to G-code
└── README.md                   # This file
```

## Installation

### Requirements

- Python 3.7+
- OpenCV (cv2)
- Pillow (PIL)
- NumPy

### Setup

1. Clone or download this repository
2. Install dependencies:

```bash
pip install opencv-python pillow numpy
```

## Usage

### Step 1: Prepare Your Image with Cross-Hatch Converter

Convert a photo or complex image into a line-based representation:

```bash
python cross_hatch_converter.py image.jpg
```

This generates `image_crosshatch.png` with black lines on a white background.

#### Cross-Hatch Options

```bash
python cross_hatch_converter.py image.jpg \
  -o output.png \           # Output filename
  -c 3 \                    # Cell size (smaller = more detail)
  -l 6 \                    # Intensity levels (higher = more variation)
  -m edge                   # Method: "crosshatch" or "edge"
```

**Parameters:**
- `-c, --cell-size`: Cell size in pixels (default: 5) - smaller values create finer detail
- `-l, --levels`: Hatching intensity levels (default: 4) - more levels = more shading gradations
- `-m, --method`: Choose between "crosshatch" or "edge" detection (default: crosshatch)
- `-b, --blur`: Blur kernel for edge detection (default: 5) - only used with `-m edge`

**Methods:**
- **crosshatch**: Creates directional hatching (diagonal, horizontal, vertical) - good for artistic effect
- **edge**: Uses Canny edge detection - good for outlines and line drawings

### Step 2: Convert to G-Code

Convert your line drawing to G-code for the pen plotter:

```bash
python image_to_gcode.py image_crosshatch.png
```

This generates `image_crosshatch.gcode` ready for printing.

#### G-Code Options

```bash
python image_to_gcode.py image.png \
  -o drawing.gcode \        # Output filename
  -s 50 \                   # Movement speed (mm/min)
  -pc servo \               # Pen control mode
  -t 127 \                  # Threshold for black detection
  -a 50 \                   # Minimum contour area (pixels)
  -w 256 \                  # Bed width (mm)
  -d 256                    # Bed depth (mm)
```

**Parameters:**
- `-s, --speed`: Pen movement speed in mm/min (default: 50) - lower = more precise, slower
- `-pc, --pen-control`: Pen control method (default: servo)
  - `servo`: Z-axis servo control (Z0=down, Z10=up)
  - `m106`: Solenoid via M106 fan command
  - `custom`: Custom M280 servo commands
- `-t, --threshold`: Binary threshold for black detection (0-255, default: 127) - lower = detect lighter lines
- `-a, --min-area`: Minimum contour size in pixels (default: 50) - filters out small noise
- `-w, --bed-width`: Bed width in mm (default: 256 for A1)
- `-d, --bed-depth`: Bed depth in mm (default: 256 for A1)
- `-p, --preview`: Save contour preview image for verification

## Complete Workflow Example

```bash
# 1. Convert photo to cross-hatched line art
python cross_hatch_converter.py photo.jpg -c 4 -l 5 -o drawing_art.png

# 2. Preview the detected contours before converting
python image_to_gcode.py drawing_art.png -p contours_preview.png

# 3. Generate G-code with optimized settings
python image_to_gcode.py drawing_art.png -o final_drawing.gcode -s 60 -pc servo

# 4. Load final_drawing.gcode in Bambu Studio and print
```

## Hardware Setup

### Pen Attachment

Mount a pen to your A1's toolhead. Common options:
- Ballpoint pen in a 3D-printed holder
- Marker/brush in a custom cage
- Servo-controlled pen lift mechanism

### Pen Control Methods

**Servo Control (Recommended)**
- Uses Z-axis movement to lift/lower pen
- Z0 = Pen down
- Z10 = Pen up
- Simple mechanical design

**Solenoid Control**
- Uses M106 fan command to toggle solenoid on/off
- Requires additional electronics
- Faster pen control

**Custom M-Commands**
- Uses M280 P0 servo commands
- Flexible for any servo setup
- Requires firmware customization

## Tips & Best Practices

### Image Preparation

1. **High contrast**: Use images with clear black lines on white background
2. **Vector format**: SVG/PDF images work best - convert to PNG first if needed
3. **Resolution**: 1024x1024 or higher recommended for good detail
4. **Line weight**: Clean, consistent line thickness produces better results

### Cross-Hatch Conversion

- **Photos**: Use `-m crosshatch` for artistic hatching effect
- **Line drawings**: Use `-m edge` for clean outlines
- **Fine detail**: Decrease `-c` cell size (try 2-3)
- **Large areas**: Increase `-c` cell size to reduce file size
- **High contrast**: Lower `-t` threshold (try 100-120)
- **Subtle shading**: Increase `-l` levels (try 6-8)

### G-Code Generation

- **Preview first**: Always use `-p` to verify contours before printing
- **Smooth lines**: Use lower speed (30-40 mm/min) for precision
- **Large areas**: Use higher speed (80-100 mm/min) for efficiency
- **Noise removal**: Increase `-a` min-area if getting unwanted dots
- **Line quality**: Test speed and pen pressure on scrap paper first

### Printing Tips

1. Tape your paper down securely to the print bed
2. Test pen pressure/marker tip before full drawing
3. Use light pressure to avoid paper damage
4. Start with moderate speeds (50-60 mm/min)
5. For detailed work, reduce speed to 30-40 mm/min
6. Check contour preview to avoid drawing off-bed areas

## Troubleshooting

### Too many small marks/noise
- Increase `-a` (minimum contour area)
- Increase `-t` (threshold) to only detect darker lines
- Smooth input image with Gaussian blur first

### Missing lines or incomplete drawing
- Lower `-t` (threshold) to detect lighter areas
- Check image contrast - ensure black lines are truly black
- Increase `-c` (cell size) in cross-hatch if too fragmented

### File too large / too many commands
- Increase `-a` (minimum contour area)
- Increase `-c` (cell size) in cross-hatch
- Use simpler source image

### Pen control not working
- Verify pen control mode matches your hardware setup
- Check Z-axis movement in Bambu Studio preview
- Test pen servo with simple G-code: `G0 Z0` (down) / `G0 Z10` (up)

### Drawing goes off bed
- Verify bed dimensions with `-w` and `-d` parameters
- Check image coordinates in preview image
- Ensure image is centered properly

### Lines not connecting smoothly
- Lower threshold value `-t` to connect nearby segments
- Use edge detection method `-m edge` for better connectivity
- Increase `-l` levels in cross-hatch for more detail

## Output Formats

### Cross-Hatch Converter Output
- **PNG image**: Black lines on white background
- Ready for immediate G-code conversion
- Smaller file sizes than original photos

### Image to G-Code Output
- **G-code file**: Standard RepRap/Bambu format
- **Preview PNG**: Visual verification of detected contours
- Commands include pen up/down with movement instructions

## Example G-Code Preview

```gcode
; Generated G-code for Bambu Lab A1 Pen Plotter
; Black & white image to pen plotter conversion

G28 ; Home all axes
G21 ; Metric units
G90 ; Absolute positioning
; Pen control mode: servo

; Contour 1
G0 Z10 ; Pen up
G0 F3000 X50.0 Y75.0 ; Move to start
G0 Z0 ; Pen down
G1 F3000 X52.1 Y77.3 ; Draw
G1 F3000 X54.2 Y79.5 ; Draw
G0 Z10 ; Pen up

G0 X0 Y0 ; Return to origin
M84 ; Disable motors
; End of G-code
```

## Performance

- **Conversion speed**: < 1 second for typical images
- **G-code generation**: < 2 seconds for most drawings
- **File sizes**: Typically 100KB-5MB depending on complexity
- **Print time**: 5-30 minutes depending on image size and speed

## Limitations

- Best results with line art and clear images
- Complex photos may require heavy processing
- Very small details may be lost depending on resolution
- Contour-based approach works best for distinct shapes

## Future Enhancements

Potential improvements:
- Stroke width optimization
- Multi-layer/multi-color support
- Automatic speed optimization based on complexity
- Path optimization to minimize travel moves
- Support for different printer models

## License

Feel free to use and modify for your projects.

## Support

For issues with:
- **Image conversion**: Check image contrast and try different thresholds
- **G-code generation**: Verify preview image looks correct
- **Printer issues**: Test movements in Bambu Studio before printing
- **Hardware**: Ensure pen attachment is secure and calibrated

## Credits

Made for Bambu Lab A1 pen plotter projects.

---

**Happy plotting!** 🎨
