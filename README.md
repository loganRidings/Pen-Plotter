# Bambu Lab A1 Pen Plotter

Convert images to G-code for drawing with a pen attached to a Bambu Lab A1 3D printer.

## Overview

This project converts images into cross-hatched line segments and then writes pen-plotter G-code for a Bambu Lab A1. The preferred workflow uses two scripts and does not require an intermediate raster image or contour tracing:

1. **`cross_hatch.py`** - Convert an image to grayscale, sample it into cells, and generate hatch segments.
2. **`cross_hatch_to_gcode.py`** - Read those segments and write pen-up/pen-down G-code directly.

Use **`visualize_gcode.py`** to inspect the XY toolhead path in the generated G-code.

## Project Structure

```
├── cross_hatch.py              # Image sampling and cross-hatch segment generation
├── cross_hatch_to_gcode.py     # Segment-to-G-code conversion
├── visualize_gcode.py          # XY toolhead path visualization
├── calibrate_line_spacing.py   # Optional pen-spacing calibration
└── README.md
```

`cross_hatch_converter.py` and `image_to_gcode.py` are separate raster/contour tools; they are not needed for this workflow.

## Installation

### Requirements

- Python 3.14 (the version targeted by `Pipfile`)
- OpenCV (cv2)
- Pillow (PIL)
- NumPy
- Matplotlib (for previews)

### Setup

1. Clone or download this repository
2. Install dependencies:

```bash
pip install opencv-python pillow numpy matplotlib
```

If you use Pipenv, run `pipenv install` and prefix the commands below with `pipenv run`.

## Usage

### Step 1: Generate cross-hatch segments

Preview `subject.png` when run directly, or pass another image:

```bash
python cross_hatch.py
python cross_hatch.py photo.png --plot
```

Export hatch segments as CSV and optionally show or save a preview:

```bash
python cross_hatch.py photo.png --cell-size 4 --levels 4 --angle1 45 --angle2 135 \
  --output drawing.csv --plot
python cross_hatch.py photo.png --output drawing.csv --plot-output preview.png
```

The CSV contains one `x1,y1,x2,y2` row per continuous segment, without a header. Coordinates are in source-image pixels. With no output, the script shows a preview by default; with an output, it runs without opening a window unless `--plot` is passed. `--no-plot` suppresses the preview and writes CSV to stdout if no `--output` is given. Use `--output -` explicitly for stdout, or `--plot-output preview.png` to save a preview without opening a window. `--input` (or `-i`) is an alternative to the positional image path.

The CLI also prints the perpendicular line spacing for each hatch direction to stderr, assuming the image's longest edge is 256 mm. It uses the darkest level actually observed; for a fully white image it reports that there is no hatch spacing. The CSV and preview are unchanged. The spacing is for parallel lines in a single direction at the densest pattern; the two directions can cross, and the second direction is only drawn at darker levels.

Parameters to adjust:

- `--cell-size 4` (or `-c`): Size of the shading cells in pixels; smaller values retain finer detail, while larger values produce coarser hatching.
- `--levels 4` (or `-l`, `--intensity-levels`): Number of non-white shading levels; `0` is white/no hatch. The darkest observed level determines the densest pattern.
- `--angle1 45`, `--angle2 135`: The two hatch directions in degrees. The second direction is used for darker levels.
- PNG pixels with alpha below `127` become full white; pixels at `127` or above retain their grayscale value. Images without alpha are converted normally.

### Step 2: Convert segments to G-code

```bash
python cross_hatch_to_gcode.py --input drawing.csv --center --output drawing.gcode
```

`--input` (or `-i`) reads the CSV from Step 1; it also accepts JSON segment arrays or `-` for standard input. The default output, if `--output` is omitted, is `cross_hatch.gcode`. The converter automatically fits the drawing within the bed, preserving its proportions, and prints an estimated time in the command line. It does not open a preview; use `cross_hatch.py --plot` from Step 1 to inspect the drawing first.

#### G-code options

```bash
python cross_hatch_to_gcode.py --input drawing.csv --scale 0.5 --center \
  --pen-up 4 --pen-down 1 --draw-feed 1800 --output drawing.gcode
```

| Option | Meaning |
| --- | --- |
| `--scale`, or positional scale | Multiplier of the automatic uniform bed fit; default `1` fills the limiting axis. Use `0.5` for half the fitted size; values above `1` may exceed the bed and are rejected. |
| `--center` | Centers the scaled drawing within the bed before offsets are applied. |
| `--offset-x`, `--offset-y` | Add offsets in mm after scaling/centering; both default to `0`. |
| `--bed-width`, `--bed-height` | Available bed size in mm; defaults are `256` by `256`. Out-of-bounds endpoints are rejected. |
| `--pen-up`, `--pen-down` | Z travel/drawing heights in mm; defaults are `4` and `1`. Calibrate these for your mount. |
| `--travel-feed`, `--draw-feed`, `--z-feed` | XY travel, XY drawing and Z move rates in mm/min; defaults are `6000`, `1800` and `600`. |
| `--min-line-length` | Omits lines shorter than this many millimetres after scaling; default `0.2`. Use `0` to keep all non-zero lines. |
| `--no-home` | Omits `G28` when a separate printer start template already homes the axes. |
| `--output -` | Writes G-code to standard output instead of a file. |

The converter translates the drawing's minimum X and Y to the bed origin unless `--center` is used; it does not flip Y. The fit is based on all non-zero input segments, even if short lines are subsequently omitted; if no lines meet the minimum, the converter reports an error. If the drawing should be mirrored vertically relative to the source image, transform the segment Y coordinates before exporting. The generated file uses absolute XYZ moves in millimetres and lifts the pen between segments; it does not include extrusion or heating commands. The time estimate includes XY travel/drawing and Z pen moves, assuming a starting position of `(0, 0, 0)`; it excludes homing, acceleration and printer overhead. With `--output -`, G-code stays on stdout and the estimate is printed to stderr. Review the file in Bambu Studio and verify clearance and pen contact before running it on the printer.

### Step 3: Visualize the XY toolhead path

```bash
python visualize_gcode.py
python visualize_gcode.py drawing.gcode --output toolhead_path.png
python visualize_gcode.py --input drawing.gcode --output toolhead_path.png --plot
```

With no input, the script reads `drawing.gcode` next to the script. It opens an interactive plot unless `--output` is given; `--plot` opens it as well when saving. The plot shows drawing moves in dark lines, pen-up travel in orange, and the start and end in green and red. Use `--hide-travel` to inspect only drawing moves. The default bed outline is 256 x 256 mm; change it with `--bed-width` and `--bed-height`, or hide it with `--no-bed`. The script also prints drawing and travel distances in millimetres.

The visualizer follows G0/G1 linear moves, G90/G91 absolute/relative positioning, G20/G21 inch/millimetre units, G92 coordinate resets and G28 homing. Homing is shown as a straight travel segment if XY changes; the actual homing route may differ. It uses explicit pen heights in comments or `--pen-up`/`--pen-down` (provide both, in mm), otherwise it infers them from distinct Z-only moves when possible. Without known pen heights, G0 is treated as travel and G1 as drawing. Arc moves (G2/G3) are reported as unsupported rather than silently skipped. The visualization is not a printer simulator; verify clearance and bed geometry before running G-code.

## Hardware Setup

### Pen Attachment

Mount a pen to your A1's toolhead. Common options:
- Ballpoint pen in a 3D-printed holder
- Marker/brush in a custom cage
- Servo-controlled pen lift mechanism

### Pen Control Methods

`cross_hatch_to_gcode.py` uses Z-axis movement to lift and lower the pen. It emits `G0 Z...` for travel and `G1 Z...` for drawing; configure the actual heights with `--pen-up` and `--pen-down`. The defaults are `4` and `1` mm, respectively, and are not calibrated for any specific mount. The script does not emit solenoid (`M106`) or custom servo (`M280`) commands.

## Tips & Best Practices

### Image Preparation

1. **Contrast**: Use images with clear light and dark areas; very low contrast may produce few hatch lines.
2. **Format**: PNG and JPG/JPEG are accepted. For a PNG with transparency, alpha below `127` is treated as white.
3. **Resolution**: Higher-resolution images retain finer detail, but choose a scale that fits the bed.
4. **Pen width**: Larger `cell_size` values help avoid strokes merging when using a thick pen.

### Cross-Hatch Conversion

- **Fine detail**: Try `--cell-size 3` or `4` for a finer hatch grid.
- **Large areas**: Increase `--cell-size` for coarser hatching and fewer moves.
- **Subtle shading**: Increase `--levels` to distinguish more gray tones; keep it low if strokes begin to merge.
- **Hatch direction**: Change `--angle1` and `--angle2`; `45` and `135` give the default diagonal cross-hatch.

### G-Code Generation

- **Preview first**: Run `cross_hatch.py photo.png --plot` and inspect the G-code in Bambu Studio.
- **Fit the bed**: Fitting is automatic; use `--scale 0.5` for a smaller drawing or `--center` to center it. The script rejects endpoints outside the configured bed.
- **Smooth lines**: Lower `--draw-feed` for more controlled strokes, and test on scrap paper.
- **Pen clearance**: Verify `--pen-up` and `--pen-down` with your mount before running the drawing.

### Printing Tips

1. Tape your paper down securely to the print bed
2. Test pen pressure/marker tip before full drawing
3. Use light pressure to avoid paper damage
4. Start with the default drawing feed and lower it if the lines skip or smear.
5. Use `--center` and verify that the drawing fits the bed in Bambu Studio.

## Troubleshooting

### Too many small marks/noise
- Increase `cell_size` to average more pixels per shading cell.
- Try fewer `intensity_levels` to simplify the shading.

### Missing lines or incomplete drawing
- Check image contrast and that `segments` contains data before exporting.
- For a PNG, remember that alpha below `127` is treated as white.
- If the preview has lines but the pen does not draw them, calibrate `--pen-down`.

### File too large / too many commands
- Increase `cell_size` to reduce the number of shading cells.
- Try fewer `intensity_levels` or a simpler source image.

### Pen control not working
- Verify that your mount works with Z-axis pen control.
- Check Z movement in Bambu Studio and test `--pen-up`/`--pen-down` values on scrap paper.

### Drawing goes off bed
- Check `--bed-width` and `--bed-height`; the converter rejects endpoints outside those bounds.
- Lower `--scale`, or use `--center` and suitable offsets.

### Lines not connecting smoothly
- The hatch generator merges continuous segments where the same global line is present in adjacent cells.
- Gaps can occur where shading removes a line or when a pen stroke is too light; inspect the preview and calibrate the pen.

## Output Formats

- **`drawing.csv`**: One `x1,y1,x2,y2` row per hatch segment, written by `save_hatch_segments()`.
- **`drawing.gcode`**: Standard RepRap/Bambu G-code written by `cross_hatch_to_gcode.py`, with explicit pen-up and pen-down moves.
- **Preview**: `plot_hatch_segments()` displays the segments; it does not save a PNG.
- **Toolhead path**: `visualize_gcode.py` displays or saves a plot of XY travel and drawing moves from G-code.

## Example G-Code Preview

```gcode
; Pen plotter G-code for Bambu A1 - no extrusion or heating
; scale=0.5; pen up=4 mm; pen down=1 mm
G90 ; absolute XYZ coordinates
G21 ; millimetres
G28 ; home all axes
G0 Z4 F600 ; pen up
G0 X50 Y75 F6000
G1 Z1 F600 ; pen down
G1 X52 Y77 F1800
G0 Z4 F600 ; pen up
M400 ; wait for moves to finish
; end of pen plot
```

## Performance

- Runtime and file size depend on image dimensions, cell size, shading levels and segment count.
- Print time depends on drawing size, feed rates, and the number of pen lifts.

## Limitations

- Clear contrast and suitable cell size improve shading.
- Very small details may be lost depending on source resolution and pen width.
- The hatch generator does not trace image contours or output SVG.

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
- **Image conversion**: Check contrast, alpha and `cell_size`.
- **G-code generation**: Preview the hatch segments and verify scale and bed bounds.
- **Printer issues**: Test movements in Bambu Studio before printing
- **Hardware**: Ensure pen attachment is secure and calibrated

## Credits

Made for Bambu Lab A1 pen plotter projects.

---

**Happy plotting!** 🎨
