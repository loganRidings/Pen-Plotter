import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from visualize_gcode import Move, main, path_lengths, read_moves


class GCodePathTests(unittest.TestCase):
    def test_distinguishes_travel_and_drawing_and_ignores_z_only(self):
        moves = read_moves(StringIO("""
; pen up=4 mm; pen down=1 mm
G90
G28 X Y
G0 X0 Y0
G28 Z
G0 Z4 ; pen up
G0 X3 Y4 F15000
G1 Z1 ; pen down
G1 X6 Y8 F4000
G0 Z4 ; pen up
G0 X6 Y8
M400
"""))
        self.assertEqual(moves, [Move((0, 0), (3, 4), False, 8),
                                 Move((3, 4), (6, 8), True, 10)])
        self.assertEqual(path_lengths(moves), (5, 5))

    def test_gcode_order_comments_units_and_relative_coordinates(self):
        moves = read_moves(StringIO("""
N10 G01 X10 Y10 ; draw
G91
G1X-2Y3
G20
G0 X1
G21
G90
G0 Y0 (inline comment)
G92 X0 Y0
G1 X2
"""))
        self.assertEqual(moves, [Move((0, 0), (10, 10), True, 2),
                                 Move((10, 10), (8, 13), True, 4),
                                 Move((8, 13), (33.4, 13), False, 6),
                                 Move((33.4, 13), (33.4, 0), False, 9),
                                 Move((0, 0), (2, 0), True, 11)])

    def test_pen_height_infers_z_only_and_classifies_by_physical_state(self):
        moves = read_moves(StringIO("""
G0 Z10
G1 X2
G0 Z0
G0 X4
G1 Z10
G1 Y3
"""))
        self.assertEqual([move.drawing for move in moves], [False, True, False])
        moves = read_moves(StringIO("G0 Z5\nG1 X2\nG1 Z2\nG1 X4\n"),
                           pen_up=5, pen_down=2)
        self.assertEqual([move.drawing for move in moves], [False, True])

    def test_homing_only_changes_selected_axes_and_reports_xy_homing(self):
        moves = read_moves(StringIO("G1 X8 Y9\nG28 X\nG28 Z\nG0 Y0\n"))
        self.assertEqual(moves, [Move((0, 0), (8, 9), True, 1),
                                 Move((8, 9), (0, 9), False, 2),
                                 Move((0, 9), (0, 0), False, 4)])

    def test_rejects_arc_moves_instead_of_silently_omitting_them(self):
        with self.assertRaisesRegex(ValueError, "line 2: G2 arc moves are not supported"):
            read_moves(StringIO("G1 X1\nG2 X2 Y3 I1\n"))

    def test_cli_saves_png_and_prints_distances(self):
        import matplotlib
        matplotlib.use("Agg")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.gcode"
            output = Path(directory) / "path.png"
            source.write_text("G0 X3 Y4\nG1 X6 Y8\n", encoding="utf-8")
            stdout = StringIO()
            with redirect_stdout(stdout), patch("matplotlib.pyplot.show") as show:
                self.assertEqual(main([str(source), "--output", str(output)]), 0)
            show.assert_not_called()
            self.assertEqual(output.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertIn("Drawing: 5.00 mm; travel: 5.00 mm", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
