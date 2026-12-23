import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from cross_hatch_to_gcode import estimate_print_time, generate_gcode, main


class GCodeScalingTests(unittest.TestCase):
    def test_fits_both_axes_uniformly_and_translates_origin(self):
        gcode = generate_gcode([(10, 20, 410, 120)], bed_width=256, bed_height=128)
        self.assertIn('G0 X0 Y0 F6000', gcode)
        self.assertIn('G1 X256 Y64 F1800', gcode)
        self.assertIn('scale=0.64; fit factor=1', gcode)

        gcode = generate_gcode([(10, 20, 110, 220)], bed_width=256, bed_height=128)
        self.assertIn('G1 X64 Y128 F1800', gcode)

    def test_scale_is_a_multiplier_of_the_fit_and_small_drawings_are_enlarged(self):
        gcode = generate_gcode([(0, 0, 10, 5)], scale=0.5, bed_width=200, bed_height=200)
        self.assertIn('scale=10; fit factor=0.5', gcode)
        self.assertIn('G1 X100 Y50 F1800', gcode)
        with self.assertRaisesRegex(ValueError, 'outside the bed'):
            generate_gcode([(0, 0, 10, 5)], scale=2, bed_width=200, bed_height=200)

    def test_centering_offsets_and_degenerate_axes(self):
        gcode = generate_gcode([(10, 20, 110, 20)], center=True,
                               bed_width=200, bed_height=100)
        self.assertIn('G0 X0 Y50 F6000', gcode)
        self.assertIn('G1 X200 Y50 F1800', gcode)
        gcode = generate_gcode([(10, 20, 110, 70)], scale=0.5, center=True,
                               offset_x=5, offset_y=-5, bed_width=200, bed_height=100)
        self.assertIn('G0 X55 Y20 F6000', gcode)
        self.assertIn('G1 X155 Y70 F1800', gcode)

    def test_estimate_includes_travel_draw_and_pen_moves(self):
        segments = [(0, 0, 10, 0), (20, 0, 30, 0)]
        seconds = estimate_print_time(segments, bed_width=30, bed_height=10,
                                      pen_up=4, pen_down=1,
                                      travel_feed=60, draw_feed=60, z_feed=60)
        self.assertEqual(seconds, 46)
        self.assertTrue(math.isfinite(seconds))

    def test_omits_short_scaled_lines_but_keeps_exact_and_diagonal_lengths(self):
        segments = [(0, 0, 10, 0), (1, 1, 1.199, 1),
                    (2, 1, 2.2, 1), (3, 1, 3.12, 1.16),
                    (4, 1, 4.119, 1.159), (5, 1, 5.201, 1)]
        gcode = generate_gcode(segments, bed_width=10, bed_height=10)
        self.assertEqual(gcode.count('; pen down\n'), 4)
        self.assertNotIn('G1 X1.199 Y1', gcode)
        self.assertNotIn('G1 X4.119 Y1.159', gcode)
        self.assertIn('G0 X2.2 Y1', gcode)
        self.assertIn('G1 X2 Y1', gcode)
        self.assertIn('G0 X3.12 Y1.16', gcode)
        self.assertIn('G1 X3 Y1', gcode)
        self.assertIn('G0 X5.201 Y1', gcode)
        self.assertIn('G1 X5 Y1', gcode)
        self.assertEqual(estimate_print_time(segments, bed_width=10, bed_height=10),
                         estimate_print_time([segments[i] for i in (0, 2, 3, 5)],
                                             bed_width=10, bed_height=10))

    def test_filter_uses_effective_scale_and_preserves_the_original_fit(self):
        segments = [(0, 0, 10, 0), (0, 5, 0.5, 5)]
        gcode = generate_gcode(segments, scale=0.5, bed_width=10, bed_height=10)
        self.assertIn('scale=0.5; fit factor=0.5', gcode)
        self.assertEqual(gcode.count('; pen down\n'), 2)
        gcode = generate_gcode(segments, scale=0.2, bed_width=10, bed_height=10)
        self.assertIn('scale=0.2; fit factor=0.2', gcode)
        self.assertEqual(gcode.count('; pen down\n'), 1)
        self.assertIn('G1 X2 Y0', gcode)
        gcode = generate_gcode(segments, scale=0.2, bed_width=10, bed_height=10,
                               min_line_length=0)
        self.assertEqual(gcode.count('; pen down\n'), 2)
        gcode = generate_gcode(segments, bed_width=10, bed_height=10,
                               min_line_length=1)
        self.assertEqual(gcode.count('; pen down\n'), 1)

    def test_all_short_lines_report_no_drawable_segments(self):
        with self.assertRaisesRegex(ValueError, 'no line segments at least 0.2 mm to plot'):
            generate_gcode([(0, 0, 0.1, 0)], bed_width=0.1, bed_height=10)
        with self.assertRaisesRegex(ValueError, 'no non-zero line segments to plot'):
            generate_gcode([(0, 0, 0, 0)])
        with self.assertRaisesRegex(ValueError, 'minimum line length must be non-negative'):
            generate_gcode([(0, 0, 1, 0)], min_line_length=-1)

    def test_cli_prints_estimate_to_terminal_or_stderr_for_stdout_gcode(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'drawing.csv'
            output = Path(directory) / 'drawing.gcode'
            source.write_text('0,0,400,200\n', encoding='utf-8')
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(['--input', str(source), '--output', str(output),
                                       '--bed-width', '256', '--bed-height', '128']), 0)
            self.assertIn('Estimated print time: 00:', stdout.getvalue())
            self.assertIn('G1 X256 Y128 F1800', output.read_text())
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(main(['--input', str(source), '--output', '-',
                                       '--bed-width', '256', '--bed-height', '128']), 0)
            self.assertIn('G90', stdout.getvalue())
            self.assertNotIn('Estimated print time', stdout.getvalue())
            self.assertIn('Estimated print time: 00:', stderr.getvalue())

    def test_cli_filters_short_lines_and_accepts_custom_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'drawing.csv'
            source.write_text('0,0,10,0\n0,1,0.3,1\n', encoding='utf-8')
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(['--input', str(source), '--output', '-',
                                       '--bed-width', '10', '--bed-height', '10']), 0)
            self.assertEqual(stdout.getvalue().count('; pen down\n'), 2)
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(['--input', str(source), '--output', '-',
                                       '--bed-width', '10', '--bed-height', '10',
                                       '--min-line-length', '0.5']), 0)
            self.assertEqual(stdout.getvalue().count('; pen down\n'), 1)
            self.assertNotIn('G1 X0.3 Y1', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
