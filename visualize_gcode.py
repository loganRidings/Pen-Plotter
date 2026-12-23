"""Visualize the XY toolhead path from pen-plotter G-code."""

import argparse
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path


DEFAULT_INPUT = Path(__file__).resolve().with_name("drawing.gcode")
WORD = re.compile(r"([A-Za-z])\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))")
PEN_HEIGHT = re.compile(r"\bpen[\s_-]*(up|down)\s*(?:=|:|\s)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))", re.I)
PEN_STATE = re.compile(r"\bpen[\s_-]*(up|down)\b", re.I)
PARENTHESES = re.compile(r"\([^)]*\)")
AXES = "XYZ"


@dataclass(frozen=True)
class Move:
    start: tuple[float, float]
    end: tuple[float, float]
    drawing: bool
    line: int


def _commands(lines):
    for number, raw in enumerate(lines, 1):
        code, _, comment = raw.partition(";")
        comment = " ".join((*PARENTHESES.findall(code), comment))
        code = PARENTHESES.sub("", code).split("*", 1)[0]
        words = [(letter.upper(), float(value)) for letter, value in WORD.findall(code)]
        if not words:
            yield number, None, {}, comment
            continue
        command = next(((letter, value) for letter, value in words if letter in "GM"), None)
        if command is None:
            continue
        parameters = {letter: value for letter, value in words if letter in AXES}
        if command == ("G", 28):
            for axis in re.findall(r"\b([XYZ])\b", code):
                parameters.setdefault(axis, 0.0)
        if any(not math.isfinite(value) for _, value in words):
            raise ValueError(f"line {number}: G-code values must be finite")
        yield number, command, parameters, comment


def _heights(commands, pen_up, pen_down):
    if pen_up is not None and pen_down is not None and pen_up <= pen_down:
        raise ValueError("pen-up height must be greater than pen-down height")
    heights = {"up": pen_up, "down": pen_down}
    z_moves = set()
    units = 1.0
    for _, command, parameters, comment in commands:
        if command in (("G", 20), ("G", 21)):
            units = 25.4 if command[1] == 20 else 1.0
        for state, value in PEN_HEIGHT.findall(comment):
            state = state.lower()
            if heights[state] is None:
                heights[state] = float(value)
        state = PEN_STATE.search(comment)
        if state and command in (("G", 0), ("G", 1)) and "Z" in parameters and not any(
                axis in parameters for axis in "XY"):
            state = state.group(1).lower()
            if heights[state] is None:
                heights[state] = parameters["Z"] * units
        if command in (("G", 0), ("G", 1)) and "Z" in parameters and not any(
                axis in parameters for axis in "XY"):
            z_moves.add(parameters["Z"] * units)
    if len(z_moves) >= 2:
        if heights["down"] is None:
            heights["down"] = min(z_moves)
        if heights["up"] is None:
            heights["up"] = max(z_moves)
    if heights["up"] is not None and heights["down"] is not None and heights["up"] <= heights["down"]:
        raise ValueError("pen-up height must be greater than pen-down height")
    return heights


def _pen_state(z, heights):
    if z is None:
        return None
    if heights["down"] is not None and z <= heights["down"]:
        return "down"
    if heights["up"] is not None and z >= heights["up"]:
        return "up"
    return None


def read_moves(lines, *, pen_up=None, pen_down=None):
    """Return XY motion segments, classified as drawing or travel."""
    commands = list(_commands(lines))
    heights = _heights(commands, pen_up, pen_down)
    position = dict.fromkeys(AXES, 0.0)
    z_known = False
    absolute = True
    units = 1.0
    moves = []
    for number, command, parameters, comment in commands:
        if command is None:
            continue
        letter, value = command
        if letter != "G":
            continue
        if value in (20, 21):
            units = 25.4 if value == 20 else 1.0
        elif value in (90, 91):
            absolute = value == 90
        elif value == 92:
            if not parameters:
                raise ValueError(f"line {number}: G92 requires axis coordinates")
            for axis, coordinate in parameters.items():
                position[axis] = coordinate * units
                if axis == "Z":
                    z_known = True
        elif value == 28:
            axes = set(parameters) if parameters else set(AXES)
            start = (position["X"], position["Y"])
            for axis in axes:
                position[axis] = 0.0
                if axis == "Z":
                    z_known = True
            end = (position["X"], position["Y"])
            if start != end:
                moves.append(Move(start, end, False, number))
        elif value in (0, 1):
            start = (position["X"], position["Y"])
            for axis, coordinate in parameters.items():
                coordinate *= units
                if absolute:
                    position[axis] = coordinate
                else:
                    position[axis] += coordinate
                if axis == "Z":
                    z_known = True
            end = (position["X"], position["Y"])
            if start == end:
                continue
            state = _pen_state(position["Z"] if z_known else None, heights)
            if "Z" in parameters:
                explicit_state = PEN_STATE.search(comment)
                if explicit_state:
                    state = explicit_state.group(1).lower()
            drawing = state == "down" if state is not None else value == 1
            moves.append(Move(start, end, drawing, number))
        elif value in (2, 3):
            raise ValueError(f"line {number}: G{value:g} arc moves are not supported; only G0/G1 XY moves can be plotted")
    return moves


def path_lengths(moves):
    """Return (drawing, travel) distances in millimetres."""
    lengths = {True: 0.0, False: 0.0}
    for move in moves:
        lengths[move.drawing] += math.dist(move.start, move.end)
    return lengths[True], lengths[False]


def plot_moves(moves, *, bed_width=256, bed_height=256, hide_travel=False):
    """Build and return a Matplotlib figure and axes for XY moves."""
    from matplotlib import pyplot as plt
    from matplotlib.collections import LineCollection

    figure, ax = plt.subplots(figsize=(8, 8), layout="constrained")
    ax.set_aspect("equal", adjustable="box")
    ax.set(xlabel="X (mm)", ylabel="Y (mm)", title="Toolhead XY path")
    ax.grid(True, alpha=0.25)
    ax.set_axisbelow(True)
    if bed_width is not None and bed_height is not None:
        ax.add_patch(plt.Rectangle((0, 0), bed_width, bed_height, fill=False,
                                   edgecolor="0.65", linestyle="--", label="Bed"))
    if not hide_travel:
        travel = [(move.start, move.end) for move in moves if not move.drawing]
        if travel:
            ax.add_collection(LineCollection(travel, colors="#e08a28", linewidths=0.65,
                                             alpha=0.5, label="Travel (pen up)"))
    drawing = [(move.start, move.end) for move in moves if move.drawing]
    if drawing:
        ax.add_collection(LineCollection(drawing, colors="#171b24", linewidths=0.9,
                                         label="Drawing (pen down)"))
    if moves:
        ax.scatter(*moves[0].start, color="#167a45", marker="o", s=28, zorder=3, label="Start")
        ax.scatter(*moves[-1].end, color="#b33045", marker="x", s=35, zorder=3, label="End")
    ax.autoscale_view()
    ax.margins(0.05)
    if bed_width is not None and bed_height is not None:
        x_min, x_max = ax.get_xlim()
        y_min, y_max = ax.get_ylim()
        ax.set_xlim(min(0, x_min), max(bed_width, x_max))
        ax.set_ylim(min(0, y_min), max(bed_height, y_max))
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="best")
    return figure, ax


def _positive(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("bed dimensions must be positive and finite")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gcode", nargs="?", type=Path, help="G-code input (default: drawing.gcode)")
    parser.add_argument("-i", "--input", type=Path, help="G-code input (alternative to the positional path)")
    parser.add_argument("-o", "--output", type=Path, help="save the plot instead of opening a window")
    parser.add_argument("--plot", action="store_true", help="also open a window when saving a plot")
    parser.add_argument("--hide-travel", action="store_true", help="hide travel moves from the plot")
    parser.add_argument("--pen-up", type=float, help="Z height for pen-up moves (mm)")
    parser.add_argument("--pen-down", type=float, help="Z height for pen-down moves (mm)")
    parser.add_argument("--bed-width", type=_positive, default=256, help="bed width in mm (default: 256)")
    parser.add_argument("--bed-height", type=_positive, default=256, help="bed height in mm (default: 256)")
    parser.add_argument("--no-bed", action="store_true", help="do not show the bed outline")
    args = parser.parse_args(argv)
    if args.gcode and args.input:
        parser.error("use either the positional G-code path or --input, not both")
    if (args.pen_up is None) != (args.pen_down is None):
        parser.error("--pen-up and --pen-down must be provided together")
    if args.pen_up is not None and (not math.isfinite(args.pen_up) or not math.isfinite(args.pen_down)
                                    or args.pen_up <= args.pen_down):
        parser.error("pen heights must be finite and pen-up must be greater than pen-down")
    source = args.input or args.gcode or DEFAULT_INPUT
    try:
        if str(source) == "-":
            moves = read_moves(sys.stdin, pen_up=args.pen_up, pen_down=args.pen_down)
        else:
            with source.open(encoding="utf-8-sig") as lines:
                moves = read_moves(lines, pen_up=args.pen_up, pen_down=args.pen_down)
        if not moves:
            raise ValueError("no XY moves were found in the G-code")
        figure, _ = plot_moves(moves, bed_width=None if args.no_bed else args.bed_width,
                               bed_height=None if args.no_bed else args.bed_height,
                               hide_travel=args.hide_travel)
        try:
            if args.output:
                figure.savefig(args.output, dpi=160)
                print(f"Saved XY path to {args.output}")
            if args.plot or not args.output:
                from matplotlib import pyplot as plt
                plt.show()
        finally:
            from matplotlib import pyplot as plt
            plt.close(figure)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    drawing, travel = path_lengths(moves)
    print(f"Drawing: {drawing:.2f} mm; travel: {travel:.2f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
