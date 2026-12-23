import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from cross_hatch import convert_grayscale, generate_cells, generate_hatch_segments, generate_levels, main


class HatchSegmentsTests(unittest.TestCase):
    def test_cli_exports_segments_and_clips_partial_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            output = Path(directory) / 'drawing.csv'
            Image.new('L', (10, 10), 0).save(source)
            with mock.patch('cross_hatch.plot_hatch_segments') as plot:
                self.assertEqual(main([str(source), '--output', str(output), '--cell-size', '4',
                                       '--levels', '4', '--angle1', '0', '--angle2', '90']), 0)
                plot.assert_not_called()
            rows = [tuple(map(float, row.split(','))) for row in output.read_text().splitlines()]
            self.assertTrue(rows)
            self.assertTrue(all(0 <= value <= 10 for row in rows for value in row))
            self.assertTrue(all(row[0] == row[2] or row[1] == row[3] for row in rows))

    def test_cli_preview_and_stdout(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            Image.new('L', (8, 8), 0).save(source)
            with mock.patch('cross_hatch.plot_hatch_segments') as plot:
                self.assertEqual(main(['--input', str(source)]), 0)
                plot.assert_called_once()
                self.assertTrue(plot.call_args.args[0])
                self.assertTrue(plot.call_args.kwargs['show'])
            stdout = StringIO()
            with redirect_stdout(stdout), mock.patch('cross_hatch.plot_hatch_segments') as plot:
                self.assertEqual(main([str(source), '--no-plot']), 0)
                plot.assert_not_called()
            self.assertTrue(stdout.getvalue().strip())
            self.assertTrue(all(len(row.split(',')) == 4 for row in stdout.getvalue().splitlines()))

    def test_cli_reports_spacing_for_both_angles_without_changing_stdout(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            Image.new('L', (8, 16), 0).save(source)
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(main([str(source), '--no-plot', '--cell-size', '4',
                                       '--levels', '4', '--angle1', '0', '--angle2', '45']), 0)
            self.assertTrue(stdout.getvalue().strip())
            self.assertTrue(all(len(row.split(',')) == 4 for row in stdout.getvalue().splitlines()))
            self.assertEqual(stderr.getvalue().strip(),
                             'Line spacing at 256 mm on the longest image edge: '
                             'angle1=0: 32.000 mm; angle2=45: 45.255 mm')

    def test_cli_spacing_uses_longest_edge_and_observed_level(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            Image.new('L', (16, 8), 127).save(source)
            stderr = StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(main([str(source), '--output', str(Path(directory) / 'drawing.csv'),
                                       '--cell-size', '4', '--levels', '4',
                                       '--angle1', '45', '--angle2', '135']), 0)
            self.assertEqual(stderr.getvalue().strip(),
                             'Line spacing at 256 mm on the longest image edge: '
                             'angle1=45: 90.510 mm; angle2=135: 90.510 mm')

    def test_cli_spacing_uses_the_densest_direction_for_odd_levels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            output = Path(directory) / 'drawing.csv'
            Image.new('L', (16, 8), 64).save(source)
            stderr = StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(main([str(source), '--output', str(output), '--cell-size', '4',
                                       '--levels', '4', '--angle1', '0', '--angle2', '90']), 0)
            self.assertEqual(stderr.getvalue().strip(),
                             'Line spacing at 256 mm on the longest image edge: '
                             'angle1=0: 32.000 mm; angle2=90: 32.000 mm')

    def test_cli_reports_no_spacing_for_a_white_image(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            Image.new('L', (8, 8), 255).save(source)
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(main([str(source), '--output', '-']), 0)
            self.assertEqual(stdout.getvalue(), '')
            self.assertEqual(stderr.getvalue().strip(),
                             'Line spacing at 256 mm on the longest image edge: '
                             'N/A (no hatch lines; image is white)')

    def test_cli_saves_preview_without_showing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            output = Path(directory) / 'preview.png'
            Image.new('L', (8, 8), 0).save(source)
            with mock.patch('cross_hatch.plt.show') as show:
                self.assertEqual(main([str(source), '--plot-output', str(output)]), 0)
                show.assert_not_called()
            self.assertTrue(output.is_file())

    def test_cli_rejects_invalid_options(self):
        for args, message in ((['--cell-size', '0'], '--cell-size'),
                              (['--levels', '0'], '--levels'),
                              (['--angle1', 'nan'], 'finite')):
            with self.subTest(args=args), redirect_stdout(StringIO()):
                with self.assertRaises(SystemExit) as error, mock.patch('sys.stderr', new_callable=StringIO) as stderr:
                    main(args)
                self.assertEqual(error.exception.code, 2)
                self.assertIn(message, stderr.getvalue())

    def test_grayscale_treats_alpha_below_127_as_white(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            output = Path(directory) / 'output.png'
            pixels = [(0, 0, 0, 0), (0, 0, 0, 126), (0, 0, 0, 127),
                      (0, 0, 0, 128), (0, 0, 0, 255), (255, 0, 0, 126),
                      (255, 0, 0, 127), (255, 0, 0, 255)]
            image = Image.new('RGBA', (len(pixels), 1))
            image.putdata(pixels)
            image.save(source)
            result = convert_grayscale(source, output)
            self.assertEqual(result.mode, 'L')
            self.assertEqual(np.asarray(result).ravel().tolist(),
                             [255, 255, 0, 0, 0, 255, 76, 76])
            with Image.open(output) as saved:
                self.assertEqual(saved.mode, 'L')
                np.testing.assert_array_equal(np.asarray(saved), np.asarray(result))

    def test_grayscale_without_alpha_keeps_ordinary_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.png'
            Image.new('RGB', (3, 1)).save(source)
            self.assertEqual(np.asarray(convert_grayscale(source)).ravel().tolist(), [0, 0, 0])
            Image.new('L', (3, 1), 128).save(source)
            self.assertEqual(np.asarray(convert_grayscale(source)).ravel().tolist(),
                             [128, 128, 128])

    def test_levels_add_parallel_lines_and_a_second_direction(self):
        levels = [(0, 0, 1), (10, 0, 2), (20, 0, 3), (30, 0, 4), (0, 5, 0)]
        segments = list(generate_hatch_segments(levels, 0, 90))
        for x, count in ((0, 1), (10, 2), (20, 3), (30, 4)):
            in_cell = [line for line in segments
                       if (line[0] + line[2]) / 2 >= x
                       and (line[0] + line[2]) / 2 <= x + 5
                       and (line[1] + line[3]) / 2 >= 0
                       and (line[1] + line[3]) / 2 <= 5]
            self.assertEqual(len(in_cell), count)
        self.assertTrue(all(line[1] == line[3] for line in segments
                            if line[0] != line[2]))
        self.assertTrue(all(line[0] == line[2] for line in segments
                            if line[1] != line[3]))

    def test_adjacent_cells_merge_and_gaps_do_not_bridge(self):
        levels = [(0, 0, 1), (5, 0, 1), (10, 0, 0), (15, 0, 1)]
        segments = list(generate_hatch_segments(levels, 0, 90))
        self.assertEqual(segments, [(0, 1.25, 10, 1.25), (15, 1.25, 20, 1.25)])

    def test_diagonal_lines_continue_at_shared_cell_boundaries(self):
        levels = [(0, 0, 4), (5, 0, 4), (0, 5, 4), (5, 5, 4)]
        segments = list(generate_hatch_segments(levels, 45, 135))
        self.assertTrue(segments)
        self.assertTrue(all(abs(abs(line[2] - line[0]) - abs(line[3] - line[1])) < 1e-9
                            for line in segments))
        self.assertTrue(any(math.dist(line[:2], line[2:]) > 5 for line in segments))

    def test_generator_input_and_inferred_cell_size(self):
        levels = generate_levels(generate_cells(np.full((10, 20), 0), 10), 4)
        segments = list(generate_hatch_segments(levels, 0, 90))
        self.assertTrue(segments)
        self.assertTrue(all(0 <= value <= 20 for line in segments for value in line))
        self.assertTrue(any(line[0] == 0 and line[2] == 20 for line in segments))

    def test_empty_white_and_single_cell(self):
        self.assertEqual(list(generate_hatch_segments([], 45, 135)), [])
        self.assertEqual(list(generate_hatch_segments([(0, 0, 0)], 45, 135)), [])
        self.assertTrue(list(generate_hatch_segments([(0, 0, 1)], 45, 135)))
        with self.assertRaisesRegex(ValueError, 'finite'):
            list(generate_hatch_segments([(0, 0, 1)], float('nan'), 135))


if __name__ == '__main__':
    unittest.main()
