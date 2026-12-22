import tempfile
import unittest
import math
import subprocess
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from cross_hatch_converter import convert_to_cross_hatch


class CrossHatchTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.input_path = Path(self.temp_dir.name) / 'input.png'

    def convert(self, image, **kwargs):
        Image.fromarray(np.asarray(image, dtype=np.uint8)).save(self.input_path)
        return np.asarray(convert_to_cross_hatch(self.input_path, **kwargs))

    def svg_lines(self, image, **kwargs):
        output = Path(self.temp_dir.name) / 'output.svg'
        self.convert(image, output_path=output, **kwargs)
        root = ET.parse(output).getroot()
        self.assertEqual(root.attrib['viewBox'], f'0 0 {image.shape[1]} {image.shape[0]}')
        return [tuple(float(line.attrib[key]) for key in ('x1', 'y1', 'x2', 'y2'))
                for line in root.findall('.//{http://www.w3.org/2000/svg}line')]

    def test_default_shading_gets_darker_without_filling_black(self):
        coverages = []
        for gray in (255, 192, 128, 64, 0):
            with self.subTest(gray=gray):
                result = self.convert(np.full((80, 80), gray))
                self.assertEqual(result.shape, (80, 80, 3))
                self.assertTrue(np.all((result == 0) | (result == 255)))
                coverages.append(np.mean(result == 0))

        self.assertEqual(coverages[0], 0)
        self.assertTrue(all(a < b for a, b in zip(coverages, coverages[1:])))
        self.assertGreater(coverages[-1], 0.4)
        self.assertLess(coverages[-1], 0.7)
        self.assertLess(coverages[2], 0.5)

    def test_darkest_keeps_every_line_and_spacing_is_independent_of_cell_size(self):
        for cell_size in (3, 5, 10):
            with self.subTest(cell_size=cell_size):
                lines = self.svg_lines(np.zeros((40, 40)), cell_size=cell_size, spacing=10)
                self.assertTrue(lines)
                for line in lines:
                    x1, y1, x2, y2 = line
                    self.assertTrue(abs(abs(x2 - x1) - abs(y2 - y1)) < 0.01)
                    self.assertTrue((x1 in (0, 40) or y1 in (0, 40)) and
                                    (x2 in (0, 40) or y2 in (0, 40)))
                if cell_size == 3:
                    baseline = lines
                else:
                    self.assertEqual(lines, baseline)

    def test_lighter_tones_remove_segments_not_whole_lines(self):
        dark = self.svg_lines(np.zeros((80, 80)))
        light = self.svg_lines(np.full((80, 80), 192))
        self.assertGreater(len(light), len(dark))
        self.assertLess(sum(math.dist(line[:2], line[2:]) for line in light),
                        sum(math.dist(line[:2], line[2:]) for line in dark) / 2)
        self.assertEqual(self.svg_lines(np.full((80, 80), 255)), [])

    def test_angle_offset_rotates_both_directions(self):
        lines = self.svg_lines(np.zeros((80, 80)), angle_offset=30)
        slopes = {round((y2 - y1) / (x2 - x1), 3) for x1, y1, x2, y2 in lines
                  if abs(x2 - x1) > 0.1}
        self.assertEqual(slopes, {-1.732, 0.577})

    def test_adjacent_cells_do_not_draw_in_white(self):
        source = np.zeros((20, 40), dtype=np.uint8)
        source[:, :20] = 255
        result = self.convert(source)
        self.assertTrue(np.all(result[:, :18] == 255))
        self.assertTrue(np.any(result[:, 20:] == 0))

        uniform = self.convert(np.zeros((20, 40)))
        np.testing.assert_array_equal(result[:, 24:], uniform[:, 24:])

    def test_intensity_levels_and_output_path(self):
        source = np.full((50, 50), 64)
        output_path = Path(self.temp_dir.name) / 'output.png'
        svg_path = Path(self.temp_dir.name) / 'output.svg'
        result = self.convert(source, intensity_levels=1, output_path=output_path,
                              svg_path=svg_path)
        self.assertTrue(output_path.is_file())
        self.assertTrue(svg_path.is_file())
        np.testing.assert_array_equal(result, np.asarray(Image.open(output_path)))
        self.assertGreater(np.mean(result == 0), 0.4)
        self.assertLess(np.mean(result == 0), 0.7)

        light = self.convert(np.full((50, 50), 192), intensity_levels=8)
        dark = self.convert(np.full((50, 50), 64), intensity_levels=8)
        self.assertLess(np.mean(light == 0), np.mean(dark == 0))

    def test_invalid_hatching_parameters(self):
        for option in ('cell_size', 'intensity_levels', 'line_width'):
            with self.subTest(option=option):
                with self.assertRaisesRegex(ValueError, option):
                    self.convert(np.zeros((10, 10)), **{option: 0})
        with self.assertRaisesRegex(ValueError, 'spacing'):
            self.convert(np.zeros((10, 10)), spacing=2)
        with self.assertRaisesRegex(ValueError, 'angle'):
            self.convert(np.zeros((10, 10)), angle=float('nan'))

    def test_cli_writes_png_and_svg_by_default(self):
        Image.new('L', (30, 30), 0).save(self.input_path)
        script = Path(__file__).with_name('cross_hatch_converter.py')
        result = subprocess.run([sys.executable, str(script), str(self.input_path),
                                 '--angle-offset', '30', '--spacing', '10'],
                                capture_output=True, text=True, check=True)
        self.assertIn('Cross-hatched SVG saved', result.stdout)
        self.assertTrue(self.input_path.with_name('input_crosshatch.png').is_file())
        svg = self.input_path.with_name('input_crosshatch.svg')
        self.assertTrue(svg.is_file())
        self.assertTrue(ET.parse(svg).findall('.//{http://www.w3.org/2000/svg}line'))


if __name__ == '__main__':
    unittest.main()
