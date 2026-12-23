"""Convert cross_hatch.py line segments to pen-plotter G-code for a Bambu A1.

Example: python cross_hatch_to_gcode.py --input drawing.csv --center --output plot.gcode
Use --help for pen height, feed rate, positioning and cross_hatch.py options.
"""

import argparse
import importlib.util
import inspect
import json
import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path


DEFAULT_SOURCE = Path(__file__).resolve().with_name("cross_hatch.py")
DEFAULT_MIN_LINE_LENGTH = 0.2
FUNCTION_NAMES = (
    "generate_cross_hatch", "generate_cross_hatch_segments", "generate_cross_hatch_lines",
    "generate_crosshatch", "generate_crosshatch_segments", "generate_crosshatch_lines",
    "cross_hatch", "cross_hatch_segments", "cross_hatch_lines", "crosshatch",
    "crosshatch_segments", "crosshatch_lines", "generate_segments", "generate_lines",
    "get_segments", "get_lines", "hatch", "main",
)
DATA_NAMES = (
    "segments", "line_segments", "cross_hatch_segments", "crosshatch_segments",
    "cross_hatch_lines", "crosshatch_lines", "hatch_lines", "lines", "hatches",
    "cross_hatch", "crosshatch", "result",
)


def _sequence(value):
    """Accept lists, tuples, arrays and other finite iterables, but not strings."""
    if isinstance(value, (str, bytes, bytearray, Mapping)):
        return False
    try:
        iter(value)
    except TypeError:
        return False
    return True


def _number(value):
    if isinstance(value, bool):
        raise ValueError("coordinates must be numbers, not booleans")
    try:
        value = float(value)
    except (ValueError, TypeError) as exc:
        raise ValueError("coordinates must be numbers") from exc
    if not math.isfinite(value):
        raise ValueError("coordinates must be finite numbers")
    return value


def _point(value):
    if isinstance(value, Mapping):
        if "x" in value and "y" in value:
            return _number(value["x"]), _number(value["y"])
        if "point" in value:
            return _point(value["point"])
        raise ValueError("point must contain x and y")
    if hasattr(value, "x") and hasattr(value, "y"):
        return _number(value.x), _number(value.y)
    if not _sequence(value):
        raise ValueError("point must contain x and y")
    values = list(value)
    if len(values) < 2:
        raise ValueError("point must contain x and y")
    return _number(values[0]), _number(values[1])


def _is_point(value):
    if isinstance(value, Mapping):
        return "x" in value and "y" in value
    if hasattr(value, "x") and hasattr(value, "y"):
        return True
    if not _sequence(value):
        return False
    values = list(value)
    if len(values) not in (2, 3):
        return False
    try:
        for item in values:
            _number(item)
    except ValueError:
        return False
    return True


def normalize_segments(data):
    """Yield (x1, y1, x2, y2) from common segment or polyline representations."""
    if isinstance(data, Mapping):
        if all(key in data for key in ("x1", "y1", "x2", "y2")):
            yield tuple(_number(data[key]) for key in ("x1", "y1", "x2", "y2"))
            return
        if "start" in data and "end" in data:
            yield (*_point(data["start"]), *_point(data["end"]))
            return
        if "p1" in data and "p2" in data:
            yield (*_point(data["p1"]), *_point(data["p2"]))
            return
        for key in (*DATA_NAMES, "coordinates", "points", "data", "output"):
            if key in data:
                yield from normalize_segments(data[key])
                return
        raise ValueError("unrecognized segment dictionary; use start/end or x1/y1/x2/y2")
    if hasattr(data, "geoms"):
        for geometry in data.geoms:
            yield from normalize_segments(geometry)
        return
    if hasattr(data, "coords"):
        data = data.coords
    elif hasattr(data, "get_data") and callable(data.get_data):
        data = data.get_data()
        if isinstance(data, tuple) and len(data) == 2 and not _is_point(data):
            data = list(zip(*data))
    if not _sequence(data):
        raise ValueError("segments must be an iterable of line segments")
    data = list(data)
    if not data:
        return
    if len(data) in (2, 3) and _is_point(data):
        return  # A single point is not a segment.
    if len(data) == 4 and all(not _sequence(value) for value in data):
        try:
            yield tuple(_number(value) for value in data)
        except ValueError:
            pass
        else:
            return
    if len(data) == 2 and _is_point(data[0]) and _is_point(data[1]):
        yield (*_point(data[0]), *_point(data[1]))
        return
    if all(_is_point(value) for value in data):
        points = [_point(value) for value in data]
        for start, end in zip(points, points[1:]):
            yield (*start, *end)
        return
    for value in data:
        yield from normalize_segments(value)


def _load_module(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError(f"cross_hatch.py not found: {path}")
    module_name = "_pen_plotter_cross_hatch_source"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


def _parse_argument(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def load_cross_hatch(source=DEFAULT_SOURCE, function=None, args=(), kwargs=None):
    """Import the sibling module and call its segment generator (or use exported data)."""
    module = _load_module(source)
    if function:
        target = getattr(module, function, None)
        if target is None:
            raise ValueError(f"{source} does not define {function!r}")
        if not callable(target):
            if args or kwargs:
                raise ValueError(f"{function!r} is data, not a function")
            return target
        return target(*args, **(kwargs or {}))

    for name in FUNCTION_NAMES:
        target = getattr(module, name, None)
        if not callable(target):
            continue
        if name == "main" and not args and not kwargs:
            # A script may use argparse in main; do not hand it our CLI flags.
            try:
                signature = inspect.signature(target)
                signature.bind()
            except (TypeError, ValueError):
                continue
            old_argv = sys.argv
            try:
                sys.argv = [str(source)]
                result = target()
            except SystemExit as exc:
                if exc.code not in (0, None):
                    continue
                result = None
            finally:
                sys.argv = old_argv
            if result is not None:
                return result
            continue
        try:
            inspect.signature(target).bind(*args, **(kwargs or {}))
        except (TypeError, ValueError):
            continue
        result = target(*args, **(kwargs or {}))
        if result is not None:
            return result
    for name in DATA_NAMES:
        target = getattr(module, name, None)
        if target is not None and not callable(target):
            if args or kwargs:
                raise ValueError("arguments were provided, but no matching generator was found")
            return target
    raise ValueError(
        f"no segment generator or data found in {source}; use --function NAME, "
        "or --input FILE for exported JSON/coordinate data"
    )


def read_segments(path):
    """Read JSON segments or whitespace/CSV rows: x1 y1 x2 y2 (optional header)."""
    if str(path) == "-":
        text = sys.stdin.read()
    else:
        text = Path(path).read_text(encoding="utf-8-sig")
    if text.lstrip().startswith(("[", "{")):
        return json.loads(text)
    rows = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        fields = re.split(r"[\s,;]+", line)
        if len(fields) != 4:
            raise ValueError("coordinate rows must contain x1 y1 x2 y2")
        if [field.lower() for field in fields] == ["x1", "y1", "x2", "y2"]:
            continue
        rows.append(tuple(_number(field) for field in fields))
    return rows


def _positive(value, name):
    value = _number(value)
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _coordinate(value):
    return f"{value:.3f}".rstrip("0").rstrip(".") if value else "0"


def _movement_settings(pen_up, pen_down, travel_feed, draw_feed, z_feed):
    pen_up, pen_down = _number(pen_up), _number(pen_down)
    if pen_down < 0 or pen_up <= pen_down:
        raise ValueError("pen heights must satisfy 0 <= pen-down < pen-up")
    return (pen_up, pen_down, _positive(travel_feed, "travel feed"),
            _positive(draw_feed, "draw feed"), _positive(z_feed, "Z feed"))


def _prepare_segments(segments, scale, offset_x, offset_y, center, bed_width, bed_height,
                      min_line_length):
    scale = _positive(scale, "scale")
    offset_x, offset_y = _number(offset_x), _number(offset_y)
    bed_width = _positive(bed_width, "bed width")
    bed_height = _positive(bed_height, "bed height")
    min_line_length = _number(min_line_length)
    if min_line_length < 0:
        raise ValueError("minimum line length must be non-negative")
    source = [segment for segment in normalize_segments(segments)
              if segment[:2] != segment[2:]]
    if not source:
        raise ValueError("no non-zero line segments to plot")

    xs = [coord for segment in source for coord in (segment[0], segment[2])]
    ys = [coord for segment in source for coord in (segment[1], segment[3])]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    width, height = max_x - min_x, max_y - min_y
    if not math.isfinite(width) or not math.isfinite(height):
        raise ValueError("segment extents must be finite")
    fit = min(bed_width / width if width else math.inf,
              bed_height / height if height else math.inf)
    effective_scale = fit * scale
    if not math.isfinite(effective_scale) or effective_scale <= 0:
        raise ValueError("fitted scale must be finite and greater than zero")
    if center:
        offset_x += (bed_width - width * effective_scale) / 2
        offset_y += (bed_height - height * effective_scale) / 2

    def long_enough(segment):
        x1, y1, x2, y2 = segment
        length = math.hypot(x2 - x1, y2 - y1) * effective_scale
        return length >= min_line_length or math.isclose(length, min_line_length,
                                                        rel_tol=0, abs_tol=1e-12)

    source = optimize_order(segment for segment in source if long_enough(segment))
    if not source:
        raise ValueError(f"no line segments at least {min_line_length:g} mm to plot")

    moved = []
    for x1, y1, x2, y2 in source:
        segment = ((x1 - min_x) * effective_scale + offset_x,
                   (y1 - min_y) * effective_scale + offset_y,
                   (x2 - min_x) * effective_scale + offset_x,
                   (y2 - min_y) * effective_scale + offset_y)
        if not all(math.isfinite(value) for value in segment):
            raise ValueError("scaled coordinates must be finite")
        for x, y in ((segment[0], segment[1]), (segment[2], segment[3])):
            if not (-1e-9 <= x <= bed_width + 1e-9 and -1e-9 <= y <= bed_height + 1e-9):
                raise ValueError(
                    f"segment endpoint ({x:.3f}, {y:.3f}) is outside the bed "
                    f"(0..{bed_width:g} x 0..{bed_height:g}); adjust --scale, offsets "
                    "or bed dimensions"
                )
        moved.append(tuple(min(max(value, 0), bed_width if index % 2 == 0 else bed_height)
                            for index, value in enumerate(segment)))
    return moved, effective_scale


def estimate_print_time(segments, scale=1.0, *, pen_up=4.0, pen_down=1.0,
                        travel_feed=6000, draw_feed=1800, z_feed=600,
                        offset_x=0.0, offset_y=0.0, center=False,
                        bed_width=256.0, bed_height=256.0,
                        min_line_length=DEFAULT_MIN_LINE_LENGTH):
    """Estimate seconds from XY and Z moves; assume the starting position is (0, 0, 0)."""
    pen_up, pen_down, travel_feed, draw_feed, z_feed = _movement_settings(
        pen_up, pen_down, travel_feed, draw_feed, z_feed)
    moved, _ = _prepare_segments(segments, scale, offset_x, offset_y, center, bed_width, bed_height,
                                  min_line_length)
    seconds = pen_up / z_feed * 60
    previous = (0, 0)
    for x1, y1, x2, y2 in moved:
        seconds += math.hypot(x1 - previous[0], y1 - previous[1]) / travel_feed * 60
        seconds += (pen_up - pen_down) / z_feed * 60
        seconds += math.hypot(x2 - x1, y2 - y1) / draw_feed * 60
        seconds += (pen_up - pen_down) / z_feed * 60
        previous = (x2, y2)
    return seconds


def _format_time(seconds):
    total = math.ceil(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"

def optimize_order(segments):
    """Greedily order segments by nearest endpoint, reversing them when beneficial."""
    remaining = list(segments)
    ordered = []
    current = (0, 0)
    while remaining:
        index, reverse = min(
            ((i, reverse) for i, (x1, y1, x2, y2) in enumerate(remaining)
             for reverse in (False, True)),
            key=lambda candidate: math.hypot(
                remaining[candidate[0]][2 if candidate[1] else 0] - current[0],
                remaining[candidate[0]][3 if candidate[1] else 1] - current[1]))
        x1, y1, x2, y2 = remaining.pop(index)
        if reverse:
            x1, y1, x2, y2 = x2, y2, x1, y1
        ordered.append((x1, y1, x2, y2))
        current = (x2, y2)
    return ordered



def generate_gcode(segments, scale=1.0, *, pen_up=4.0, pen_down=1.0,
                   travel_feed=6000, draw_feed=1800, z_feed=600,
                   offset_x=0.0, offset_y=0.0, center=False,
                   bed_width=256.0, bed_height=256.0, home=True,
                   min_line_length=DEFAULT_MIN_LINE_LENGTH):
    """Return G-code text; scale multiplies the uniform fit, then offsets are applied.

    Lines shorter than min_line_length millimetres after scaling are omitted.
    """
    pen_up, pen_down, travel_feed, draw_feed, z_feed = _movement_settings(
        pen_up, pen_down, travel_feed, draw_feed, z_feed)
    moved, effective_scale = _prepare_segments(segments, scale, offset_x, offset_y,
                                               center, bed_width, bed_height, min_line_length)
    lines = [
        "; Pen plotter G-code for Bambu A1 - no extrusion or heating",
        f"; scale={effective_scale:g}; fit factor={float(scale):g}; pen up={pen_up:g} mm; pen down={pen_down:g} mm",
        "; Verify pen clearance and bed geometry before running; use a calibrated pen mount.",
        "G90 ; absolute XYZ coordinates",
        "G21 ; millimetres",
    ]
    if home:
        lines.extend((
            "G28 X Y ; home X and Y axes",
            "G0 X0 Y0 F15000",
            "G28 Z ; home Z axis",
            ))
    lines.append(f"G0 Z{_coordinate(pen_up)} F{_coordinate(z_feed)} ; pen up")
    for x1, y1, x2, y2 in moved:
        lines.extend((
            f"G0 X{_coordinate(x1)} Y{_coordinate(y1)} F{_coordinate(travel_feed)}",
            f"G1 Z{_coordinate(pen_down)} F{_coordinate(z_feed)} ; pen down",
            f"G1 X{_coordinate(x2)} Y{_coordinate(y2)} F{_coordinate(draw_feed)}",
            f"G0 Z{_coordinate(pen_up)} F{_coordinate(z_feed)} ; pen up",
        ))
    lines.extend(("M400 ; wait for moves to finish", "; end of pen plot", ""))
    return "\n".join(lines)


segments_to_gcode = generate_gcode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale_factor", nargs="?", type=float,
                        help="positive multiplier of the automatic bed fit (default: 1)")
    parser.add_argument("--scale", "--scale-factor", type=float,
                        help="multiplier of the automatic uniform bed fit (alternative to positional argument)")
    parser.add_argument("-o", "--output", default="cross_hatch.gcode", help="output G-code file; use - for stdout")
    parser.add_argument("--cross-hatch", "--source", type=Path, default=DEFAULT_SOURCE, help="path to cross_hatch.py")
    parser.add_argument("--function", help="name of the segment generator or exported data in cross_hatch.py")
    parser.add_argument("--hatch-args", nargs="*", default=[], help="positional arguments for the generator (JSON values or strings)")
    parser.add_argument("--hatch-kwargs", default="{}", help="JSON object of keyword arguments for the generator")
    parser.add_argument("-i", "--input", help="read segments from JSON or x1 y1 x2 y2 text instead of importing cross_hatch.py; - for stdin")
    parser.add_argument("--pen-up", type=float, default=4.0, help="travel Z height in mm (default: 4)")
    parser.add_argument("--pen-down", type=float, default=1.0, help="drawing Z height in mm (default: 1; calibrate for your pen)")
    parser.add_argument("--travel-feed", type=float, default=15000, help="XY travel speed in mm/min (default: 15000)")
    parser.add_argument("--draw-feed", type=float, default=4000, help="drawing speed in mm/min (default: 4000)")
    parser.add_argument("--z-feed", type=float, default=1500, help="pen lift/lower speed in mm/min (default: 1500)")
    parser.add_argument("--offset-x", type=float, default=0.0, help="X offset in mm (default: 0)")
    parser.add_argument("--offset-y", type=float, default=0.0, help="Y offset in mm (default: 0)")
    parser.add_argument("--center", action="store_true",
                        help="center the fitted drawing on the bed before applying offsets")
    parser.add_argument("--bed-width", type=float, default=256.0, help="available X size in mm (default: 256)")
    parser.add_argument("--bed-height", type=float, default=256.0, help="available Y size in mm (default: 256)")
    parser.add_argument("--min-line-length", type=float, default=DEFAULT_MIN_LINE_LENGTH,
                        help="omit lines shorter than this length in scaled mm (default: 0.2; 0 disables)")
    parser.add_argument("--no-home", action="store_true", help="omit G28 when a printer start template already homes the axes")
    options = parser.parse_args(argv)
    if options.scale_factor is not None and options.scale is not None:
        parser.error("specify the scale either positionally or with --scale, not both")
    scale = options.scale if options.scale is not None else options.scale_factor
    if scale is None:
        scale = 1.0
    try:
        if options.input and (options.function or options.hatch_args or options.hatch_kwargs != "{}"):
            raise ValueError("--input cannot be combined with generator options")
        if options.input:
            data = read_segments(options.input)
        else:
            kwargs = json.loads(options.hatch_kwargs)
            if not isinstance(kwargs, dict):
                raise ValueError("--hatch-kwargs must be a JSON object")
            data = load_cross_hatch(options.cross_hatch, options.function,
                                    [_parse_argument(arg) for arg in options.hatch_args], kwargs)
        data = list(normalize_segments(data))
        settings = dict(pen_up=options.pen_up, pen_down=options.pen_down,
                        travel_feed=options.travel_feed, draw_feed=options.draw_feed,
                        z_feed=options.z_feed, offset_x=options.offset_x,
                        offset_y=options.offset_y, center=options.center,
                        bed_width=options.bed_width, bed_height=options.bed_height,
                        min_line_length=options.min_line_length)
        gcode = generate_gcode(data, scale, home=not options.no_home, **settings)
        estimate = estimate_print_time(data, scale, **settings)
        if options.output == "-":
            sys.stdout.write(gcode)
        else:
            Path(options.output).write_text(gcode, encoding="utf-8")
        print(f"Estimated print time: {_format_time(estimate)} "
              "(excludes homing and acceleration)",
              file=sys.stderr if options.output == "-" else sys.stdout)
    except (ValueError, OSError, TypeError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
