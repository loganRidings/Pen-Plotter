#!/usr/bin/env python3
"""
Convert an image to a cross-hatched line representation.
Uses directional line patterns to represent image intensity/edges.
"""

import cv2
import math
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw
import argparse
import xml.etree.ElementTree as ET


def _hatch_threshold(line_index, segment_index):
    """Disperse segment removals along each line, with a stable phase per line."""
    return ((segment_index * 73 + line_index * 37) % 256 + 0.5) / 256


def _line_limits(width, height, normal, direction, offset):
    """Clip an infinite hatch line to the image, returning its parameter limits."""
    start, end = -math.inf, math.inf
    for origin, delta, size in ((normal[0] * offset, direction[0], width),
                                (normal[1] * offset, direction[1], height)):
        if abs(delta) < 1e-12:
            if origin < 0 or origin > size:
                return None
            continue
        first, last = sorted((-origin / delta, (size - origin) / delta))
        start, end = max(start, first), min(end, last)
    if end - start < 1e-9:
        return None
    return start, end


def _segment_breaks(start, end, normal, direction, offset, cell_size):
    """Split a hatch segment wherever it crosses a shading-cell boundary."""
    breaks = {start, end}
    for origin, delta in ((normal[0] * offset, direction[0]),
                          (normal[1] * offset, direction[1])):
        if abs(delta) < 1e-12:
            continue
        low, high = sorted((origin + delta * start, origin + delta * end))
        for boundary in range(math.floor(low / cell_size) + 1, math.ceil(high / cell_size)):
            position = (boundary * cell_size - origin) / delta
            if start < position < end:
                breaks.add(position)
    return sorted(breaks)


def _hatch_segments(gray, cell_size, intensity_levels, spacing, angle):
    """Yield connected visible segments of globally aligned hatch lines."""
    height, width = gray.shape
    levels = np.zeros(((height + cell_size - 1) // cell_size,
                       (width + cell_size - 1) // cell_size), dtype=int)
    for row, y in enumerate(range(0, height, cell_size)):
        for col, x in enumerate(range(0, width, cell_size)):
            cell = gray[y:y+cell_size, x:x+cell_size]
            darkness = (255 - float(np.mean(cell))) / 255
            levels[row, col] = int(darkness * intensity_levels + 0.5)

    for family in range(2):
        radians = math.radians(angle + family * 90)
        direction = (math.cos(radians), math.sin(radians))
        normal = (-direction[1], direction[0])
        corners = (0, normal[0] * width, normal[1] * height,
                   normal[0] * width + normal[1] * height)
        first = math.ceil(min(corners) / spacing)
        last = math.floor(max(corners) / spacing)
        for line_index in range(first, last + 1):
            offset = line_index * spacing
            limits = _line_limits(width, height, normal, direction, offset)
            if limits is None:
                continue
            start, end = limits
            segment_start = None
            segment_end = None
            for segment_index in range(math.floor(start / cell_size),
                                       math.ceil(end / cell_size)):
                left = max(start, segment_index * cell_size)
                right = min(end, (segment_index + 1) * cell_size)
                if right - left < 1e-9:
                    continue
                breaks = _segment_breaks(left, right, normal, direction, offset, cell_size)
                for part_start, part_end in zip(breaks, breaks[1:]):
                    middle = (part_start + part_end) / 2
                    x = normal[0] * offset + direction[0] * middle
                    y = normal[1] * offset + direction[1] * middle
                    col = min(int(x // cell_size), levels.shape[1] - 1)
                    row = min(int(y // cell_size), levels.shape[0] - 1)
                    col, row = max(col, 0), max(row, 0)
                    density = levels[row, col]
                    threshold = _hatch_threshold(line_index + family * 5, segment_index)
                    visible = density > 0 and threshold < density / intensity_levels
                    if visible:
                        if segment_start is None:
                            segment_start = part_start
                        segment_end = part_end
                    elif segment_start is not None:
                        yield ((normal[0] * offset + direction[0] * segment_start,
                                normal[1] * offset + direction[1] * segment_start),
                               (normal[0] * offset + direction[0] * segment_end,
                                normal[1] * offset + direction[1] * segment_end))
                        segment_start = segment_end = None
            if segment_start is not None:
                yield ((normal[0] * offset + direction[0] * segment_start,
                        normal[1] * offset + direction[1] * segment_start),
                       (normal[0] * offset + direction[0] * segment_end,
                        normal[1] * offset + direction[1] * segment_end))


def _save_svg(output_path, width, height, line_width, segments):
    namespace = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', namespace)
    root = ET.Element(f'{{{namespace}}}svg', {
        'width': str(width), 'height': str(height), 'viewBox': f'0 0 {width} {height}'
    })
    ET.SubElement(root, f'{{{namespace}}}rect', {
        'width': str(width), 'height': str(height), 'fill': 'white'
    })
    group = ET.SubElement(root, f'{{{namespace}}}g', {
        'fill': 'none', 'stroke': 'black', 'stroke-width': str(line_width),
        'stroke-linecap': 'butt'
    })
    for (x1, y1), (x2, y2) in segments:
        ET.SubElement(group, f'{{{namespace}}}line', {
            'x1': f'{x1:.3f}', 'y1': f'{y1:.3f}',
            'x2': f'{x2:.3f}', 'y2': f'{y2:.3f}'
        })
    ET.ElementTree(root).write(output_path, encoding='utf-8', xml_declaration=True)


def convert_to_cross_hatch(image_path, output_path=None, cell_size=5, intensity_levels=4,
                           line_width=2, spacing=8, angle=45, angle_offset=None, svg_path=None):
    """
    Convert an image to fixed-spacing cross-hatched line segments.
    
    Args:
        image_path: Path to input image
        output_path: Optional PNG or SVG path (format is inferred from the extension)
        cell_size: Size of shading samples and removable segments (pixels)
        intensity_levels: Number of non-white shading levels
        line_width: Thickness of output lines in pixels (default: 2 to match pen width)
        spacing: Fixed perpendicular distance between lines in pixels (default: 8)
        angle: First hatch direction in degrees from horizontal (default: 45)
        angle_offset: Alias for angle
        svg_path: Optional additional SVG path when writing a raster output
    
    Returns:
        PIL RGB image with cross-hatching, even when the saved output is SVG
    """
    if cell_size < 1 or intensity_levels < 1 or line_width < 1:
        raise ValueError("cell_size, intensity_levels and line_width must be positive")
    if not math.isfinite(spacing) or spacing <= line_width:
        raise ValueError("spacing must be finite and greater than line_width")
    if angle_offset is not None:
        angle = angle_offset
    if not math.isfinite(angle):
        raise ValueError("angle must be finite")

    # Read and convert image to grayscale
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Could not load image: {image_path}")
    
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape

    output_img = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(output_img)
    segments = list(_hatch_segments(gray, cell_size, intensity_levels, spacing, angle))
    for start, end in segments:
        draw.line([start, end], fill='black', width=line_width)

    if output_path:
        if Path(output_path).suffix.lower() == '.svg':
            _save_svg(output_path, width, height, line_width, segments)
        else:
            output_img.save(output_path)
        print(f"Cross-hatched image saved to: {output_path}")
    if svg_path:
        _save_svg(svg_path, width, height, line_width, segments)
        print(f"Cross-hatched SVG saved to: {svg_path}")
    
    return output_img


def convert_with_edge_detection(image_path, output_path=None, blur_kernel=5, line_width=2):
    """
    Alternative method: Use edge detection for a line-based representation.
    
    Args:
        image_path: Path to input image
        output_path: Path to save output image (optional)
        blur_kernel: Kernel size for Gaussian blur (should be odd)
        line_width: Thickness of output lines in pixels (default: 2 to match pen width)
    
    Returns:
        PIL Image object with edge-detected lines
    """
    
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Could not load image: {image_path}")
    
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Apply Gaussian blur
    blurred = cv2.GaussianBlur(gray, (blur_kernel, blur_kernel), 0)
    
    # Apply Canny edge detection
    edges = cv2.Canny(blurred, 50, 150)
    
    # Thicken lines to match pen width
    if line_width > 1:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (line_width, line_width))
        edges = cv2.dilate(edges, kernel, iterations=1)
    
    # Invert so lines are black on white
    inverted = 255 - edges
    
    # Convert to PIL Image
    output_img = Image.fromarray(inverted)
    
    if output_path:
        output_img.save(output_path)
        print(f"Edge-detected image saved to: {output_path}")
    
    return output_img


def main():
    parser = argparse.ArgumentParser(
        description="Convert an image to a cross-hatched line representation"
    )
    parser.add_argument(
        "input_image",
        help="Path to input image"
    )
    parser.add_argument(
        "-o", "--output",
        help="Output path (.svg or a raster format for crosshatch; default: input_name_crosshatch.png and .svg)"
    )
    parser.add_argument(
        "-m", "--method",
        choices=["crosshatch", "edge"],
        default="crosshatch",
        help="Conversion method (default: crosshatch)"
    )
    parser.add_argument(
        "-c", "--cell-size",
        type=int,
        default=5,
        help="Shading sample and removable segment size in pixels (default: 5)"
    )
    parser.add_argument(
        "-l", "--levels",
        type=int,
        default=4,
        help="Number of non-white shading levels for cross-hatching (default: 4)"
    )
    parser.add_argument(
        "-b", "--blur",
        type=int,
        default=5,
        help="Blur kernel size for edge detection (default: 5)"
    )
    parser.add_argument(
        "-lw", "--line-width",
        type=int,
        default=2,
        help="Thickness of output lines in pixels to match pen width (default: 2)"
    )
    parser.add_argument(
        "-s", "--spacing", "--line-spacing",
        type=float,
        default=8,
        help="Fixed perpendicular hatch spacing in pixels (default: 8)"
    )
    parser.add_argument(
        "--angle", "--angle-offset",
        type=float,
        default=45,
        help="First hatch angle in degrees from horizontal; second is perpendicular (default: 45)"
    )
    
    args = parser.parse_args()
    
    input_path = Path(args.input_image)
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return
    if args.method == "edge" and args.output and Path(args.output).suffix.lower() == '.svg':
        parser.error("SVG output is only available for crosshatch; use a raster format for edge detection")
    if args.method == "crosshatch":
        if args.cell_size < 1 or args.levels < 1 or args.line_width < 1:
            parser.error("cell size, levels and line width must be positive")
        if not math.isfinite(args.spacing) or args.spacing <= args.line_width:
            parser.error("spacing must be finite and greater than line width")
        if not math.isfinite(args.angle):
            parser.error("angle must be finite")
    
    # Determine output path
    svg_path = None
    if args.output:
        output_path = args.output
    elif args.method == "crosshatch":
        output_path = input_path.parent / f"{input_path.stem}_crosshatch.png"
        svg_path = output_path.with_suffix('.svg')
    else:
        output_path = input_path.parent / f"{input_path.stem}_crosshatch.png"
    
    # Ensure kernel size is odd for Gaussian blur
    if args.blur % 2 == 0:
        args.blur += 1
    
    # Apply conversion
    if args.method == "crosshatch":
        print(f"Converting {input_path} using cross-hatching method...")
        convert_to_cross_hatch(
            input_path,
            output_path,
            cell_size=args.cell_size,
            intensity_levels=args.levels,
            line_width=args.line_width,
            spacing=args.spacing,
            angle=args.angle,
            svg_path=svg_path
        )
    else:  # edge detection
        print(f"Converting {input_path} using edge detection method...")
        convert_with_edge_detection(input_path, output_path, blur_kernel=args.blur, line_width=args.line_width)
    
    print("Done!")


if __name__ == "__main__":
    main()
