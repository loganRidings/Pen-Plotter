import cv2
import math
import numpy as np
from pathlib import Path
from PIL import Image
import argparse
import sys
from matplotlib import pyplot as plt

def convert_grayscale(image_path, output_path=None):
    """Convert an image to grayscale and optionally save it.

    Pixels with alpha below 127 are treated as full white.

    Args:
        image_path: Path to input image
        output_path: Optional path to save the grayscale image

    Returns:
        PIL Image object in grayscale mode
    """
    img = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"Could not load image: {image_path}")

    if img.ndim == 2:
        gray = img
    else:
        conversion = cv2.COLOR_BGRA2GRAY if img.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        gray = cv2.cvtColor(img, conversion)
    if gray.dtype == np.uint16:
        gray = (gray >> 8).astype(np.uint8)
    if img.ndim == 3 and img.shape[2] == 4:
        alpha = img[:, :, 3]
        if alpha.dtype == np.uint16:
            alpha = (alpha >> 8).astype(np.uint8)
        gray[alpha < 127] = 255
    output_img = Image.fromarray(gray)
    if output_path:
        output_img.save(output_path)
    return output_img

def generate_cells(gray, cell_size):
    """Yield grayscale cell averages and their top-left coordinates."""
    if cell_size < 1:
        raise ValueError("cell_size must be positive")
    height, width = gray.shape
    for y in range(0, height, cell_size):
        for x in range(0, width, cell_size):
            cell = gray[y:min(y + cell_size, height), x:min(x + cell_size, width)]
            yield x, y, float(np.mean(cell))

def generate_levels(cells, intensity_levels):
    """Yield cell coordinates and quantized grayscale levels."""
    if intensity_levels < 1:
        raise ValueError("intensity_levels must be positive")
    
    for x, y, intensity in cells:
        level = round((255 - intensity) * intensity_levels / 255)
        yield x, y, level

def plot_levels(levels):
    """Plot quantized grayscale levels as a cell grid."""
    if not levels:
        return
    cell_size = 5
    width = max(x for x, _, _ in levels) + cell_size
    height = max(y for _, y, _ in levels) + cell_size
    image = np.full((height, width), 255, dtype=np.uint8)
    for x, y, level in levels:
        image[y:min(y + cell_size, height), x:min(x + cell_size, width)] = (
            255 - round(level * 255 / max(level for _, _, level in levels))
        )
    plt.imshow(image, cmap='gray', vmin=0, vmax=255)
    plt.axis('off')
    plt.show()

def hatch_line_count(max_level):
    """Return the number of parallel lines in the densest hatch direction."""
    return (max_level + 1) // 2

def hatch_spacing(cell_size, max_lines, angle):
    """Return the perpendicular spacing in pixels for a hatch direction."""
    radians = math.radians(angle)
    return cell_size * (abs(math.sin(radians)) + abs(math.cos(radians))) / max_lines

def generate_hatch_segments(levels, angle1, angle2, cell_size=None, image_size=None):
    """
    Yield hatch line segments, with a second direction for darker levels.
    The intensity level should determine the number of parallel hatch lines per cell.
    The lines share a global lattice and are merged across adjacent cells.
    The maximum observed level determines the densest pattern; its lines are split
    between the two directions, with the first direction receiving any extra line.

    Args:
        levels: Iterable of (x, y, level) cell coordinates and quantized levels.
        angle1: Angle in degrees for the first hatch direction.
        angle2: Angle in degrees for the second hatch direction.
        cell_size: Optional known cell size; otherwise inferred from the coordinates.
        image_size: Optional (width, height) to clip partial edge cells.

    Yields:
        (x1, y1, x2, y2) endpoints of each continuous hatch segment.

    Without a supplied cell size, the grid is used (default: 5 for a single cell).
    """
    if not math.isfinite(angle1) or not math.isfinite(angle2):
        raise ValueError("hatch angles must be finite")
    if cell_size is not None and cell_size < 1:
        raise ValueError("cell_size must be positive")
    if image_size is not None and any(size <= 0 for size in image_size):
        raise ValueError("image dimensions must be positive")
    cells = list(levels)
    if not cells:
        return

    if cell_size is None:
        cell_size = 0
        for axis in (0, 1):
            positions = sorted({cell[axis] for cell in cells})
            for first, second in zip(positions, positions[1:]):
                cell_size = math.gcd(cell_size, second - first)
        cell_size = cell_size or 5

    max_level = max(level for _, _, level in cells)
    if max_level < 1:
        return
    max_lines = hatch_line_count(max_level)
    line_order = [0]
    while len(line_order) < max_lines:
        ordered = sorted(line_order)
        gaps = [(ordered[(i + 1) % len(ordered)] - start
                 if i + 1 < len(ordered) else max_lines + ordered[0] - start,
                 start) for i, start in enumerate(ordered)]
        gap, start = max(gaps, key=lambda item: item[0])
        line_order.append((start + gap // 2) % max_lines)
    line_ranks = {index: rank for rank, index in enumerate(line_order)}

    lines = {}
    for x, y, level in cells:
        if level <= 0:
            continue
        right, bottom = x + cell_size, y + cell_size
        if image_size is not None:
            right, bottom = min(right, image_size[0]), min(bottom, image_size[1])
        if right <= x or bottom <= y:
            continue
        for family, (angle, count) in enumerate(((angle1, min(level, max_lines)),
                                                  (angle2, max(0, level - max_lines)))):
            if count == 0:
                continue
            radians = math.radians(angle)
            direction = (math.cos(radians), math.sin(radians))
            normal = (-direction[1], direction[0])
            spacing = hatch_spacing(cell_size, max_lines, angle)
            offsets = (normal[0] * x + normal[1] * y,
                       normal[0] * right + normal[1] * y,
                       normal[0] * x + normal[1] * bottom,
                       normal[0] * right + normal[1] * bottom)
            phase = spacing / 4
            first = math.ceil((min(offsets) - phase) / spacing - 1e-10)
            last = math.floor((max(offsets) - phase) / spacing + 1e-10)
            for line_index in range(first, last + 1):
                if line_ranks[line_index % max_lines] >= count:
                    continue
                offset = phase + line_index * spacing
                start, end = -math.inf, math.inf
                for origin, delta, low, high in (
                        (normal[0] * offset, direction[0], x, right),
                        (normal[1] * offset, direction[1], y, bottom)):
                    if abs(delta) < 1e-12:
                        if origin < low - 1e-10 or origin > high + 1e-10:
                            break
                        continue
                    first_limit, last_limit = sorted(((low - origin) / delta,
                                                      (high - origin) / delta))
                    start, end = max(start, first_limit), min(end, last_limit)
                else:
                    if end - start <= 1e-10:
                        continue
                    key = (family, line_index)
                    if key not in lines:
                        lines[key] = (normal, direction, offset, [])
                    lines[key][3].append((start, end))

    for normal, direction, offset, intervals in lines.values():
        intervals.sort()
        start, end = intervals[0]
        for next_start, next_end in intervals[1:]:
            if next_start <= end + 1e-10:
                end = max(end, next_end)
                continue
            yield (round(normal[0] * offset + direction[0] * start, 12),
                   round(normal[1] * offset + direction[1] * start, 12),
                   round(normal[0] * offset + direction[0] * end, 12),
                   round(normal[1] * offset + direction[1] * end, 12))
            start, end = next_start, next_end
        yield (round(normal[0] * offset + direction[0] * start, 12),
               round(normal[1] * offset + direction[1] * start, 12),
               round(normal[0] * offset + direction[0] * end, 12),
               round(normal[1] * offset + direction[1] * end, 12))

def save_hatch_segments(segments, output_path):
    rows = (','.join(map(str, segment)) + '\n' for segment in segments)
    if str(output_path) == '-':
        sys.stdout.writelines(rows)
    else:
        with open(output_path, 'w') as f:
            f.writelines(rows)

def plot_hatch_segments(segments, output_path=None, show=True):
    """Plot hatch segments, optionally saving the figure before showing it."""
    fig, ax = plt.subplots()
    for x1, y1, x2, y2 in segments:
        ax.plot([x1, x2], [y1, y2], color='black')
    ax.invert_yaxis()
    ax.set_aspect('equal', adjustable='box')
    if output_path:
        fig.savefig(output_path, bbox_inches='tight')
    if show:
        plt.show()
    else:
        plt.close(fig)

def plot_grayscale(gray):
    plt.imshow(gray, cmap='gray')
    plt.axis('off')
    plt.show()


def main(argv=None):
    """CLI for generating and plotting cross-hatch segments."""
    parser = argparse.ArgumentParser(description=__doc__ or "Generate and plot cross-hatch segments.")
    parser.add_argument("image", nargs="?", type=Path,
                        help="Input image (default: subject.png)")
    parser.add_argument("-i", "--input", "--image", dest="input_image", type=Path,
                        help="Input image (alternative to the positional argument)")
    parser.add_argument("-o", "--output", type=Path,
                        help="Save segments as CSV; use - for stdout")
    parser.add_argument("-c", "--cell-size", type=int, default=4,
                        help="Shading cell size in pixels (default: 4)")
    parser.add_argument("-l", "--levels", "--intensity-levels", type=int, default=4,
                        help="Number of non-white shading levels (default: 4)")
    parser.add_argument("--angle1", "--angle-1", type=float, default=45,
                        help="First hatch angle in degrees (default: 45)")
    parser.add_argument("--angle2", "--angle-2", type=float, default=135,
                        help="Second hatch angle in degrees (default: 135)")
    plotting = parser.add_mutually_exclusive_group()
    plotting.add_argument("--plot", "--preview", dest="plot", action="store_true",
                          help="Show the hatch preview (default when no output is requested)")
    plotting.add_argument("--no-plot", dest="plot", action="store_false",
                          help="Do not show the preview; without --output, write CSV to stdout")
    parser.set_defaults(plot=None)
    parser.add_argument("--plot-output", type=Path,
                        help="Save the hatch preview to an image without showing it")
    args = parser.parse_args(argv)
    if args.image is not None and args.input_image is not None:
        parser.error("specify the input either positionally or with --input, not both")
    if args.cell_size < 1:
        parser.error("--cell-size must be positive")
    if args.levels < 1:
        parser.error("--levels must be positive")
    if not math.isfinite(args.angle1) or not math.isfinite(args.angle2):
        parser.error("hatch angles must be finite")

    image_path = args.image or args.input_image or Path("subject.png")
    output = args.output
    if output is None and args.plot is False:
        output = Path("-")
    show = args.plot is True or (args.plot is None and output is None and args.plot_output is None)
    try:
        gray = convert_grayscale(image_path)
        cells = generate_cells(np.array(gray), args.cell_size)
        levels = list(generate_levels(cells, args.levels))
        max_lines = hatch_line_count(max(level for _, _, level in levels))
        prefix = "Line spacing at 256 mm on the longest image edge"
        if max_lines:
            scale = 256 / max(gray.size)
            spacings = []
            for name, angle in (("angle1", args.angle1), ("angle2", args.angle2)):
                spacing = hatch_spacing(args.cell_size, max_lines, angle) * scale
                value = f"{spacing:.3f}" if spacing >= 0.001 else f"{spacing:.3g}"
                spacings.append(f"{name}={angle:g}: {value} mm")
            print(f"{prefix}: {'; '.join(spacings)}", file=sys.stderr)
        else:
            print(f"{prefix}: N/A (no hatch lines; image is white)", file=sys.stderr)
        segments = list(generate_hatch_segments(levels, args.angle1, args.angle2,
                                                cell_size=args.cell_size, image_size=gray.size))
        if output is not None:
            save_hatch_segments(segments, output)
        if show or args.plot_output is not None:
            plot_hatch_segments(segments, output_path=args.plot_output, show=show)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())