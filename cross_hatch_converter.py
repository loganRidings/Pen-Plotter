#!/usr/bin/env python3
"""
Convert an image to a cross-hatched line representation.
Uses directional line patterns to represent image intensity/edges.
"""

import cv2
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw
import argparse


def convert_to_cross_hatch(image_path, output_path=None, cell_size=5, intensity_levels=4, line_width=2):
    """
    Convert an image to cross-hatched line representation.
    
    Args:
        image_path: Path to input image
        output_path: Path to save output image (optional)
        cell_size: Size of cells for hatching pattern (pixels)
        intensity_levels: Number of intensity levels for hatching density
        line_width: Thickness of output lines in pixels (default: 2 to match pen width)
    
    Returns:
        PIL Image object with cross-hatching
    """
    
    # Read and convert image to grayscale
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Could not load image: {image_path}")
    
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    
    # Create output image (white background)
    output_img = Image.new('RGB', (width, height), color='white')
    draw = ImageDraw.Draw(output_img)
    
    # Process image in cells
    for y in range(0, height, cell_size):
        for x in range(0, width, cell_size):
            # Get average intensity in this cell
            cell = gray[y:min(y+cell_size, height), x:min(x+cell_size, width)]
            avg_intensity = np.mean(cell)
            
            # Determine hatching density (0-intensity_levels)
            density = int((255 - avg_intensity) / 255 * intensity_levels)
            
            # Define hatch directions and line parameters
            cell_x1, cell_y1 = x, y
            cell_x2 = min(x + cell_size, width)
            cell_y2 = min(y + cell_size, height)
            
            # Draw hatching lines based on density
            line_color = (0, 0, 0)  # Black lines
            
            if density >= 1:
                # Diagonal lines (top-left to bottom-right)
                for i in range(0, cell_size, 2):
                    draw.line(
                        [(cell_x1 + i, cell_y1), (cell_x1 + cell_size, cell_y1 + cell_size - i)],
                        fill=line_color,
                        width=line_width
                    )
            
            if density >= 2:
                # Horizontal lines
                for i in range(cell_y1, cell_y2, 3):
                    draw.line([(cell_x1, i), (cell_x2, i)], fill=line_color, width=line_width)
            
            if density >= 3:
                # Diagonal lines (top-right to bottom-left)
                for i in range(0, cell_size, 2):
                    draw.line(
                        [(cell_x1 + cell_size - i, cell_y1), (cell_x1, cell_y1 + cell_size - i)],
                        fill=line_color,
                        width=line_width
                    )
            
            if density >= 4:
                # Vertical lines
                for i in range(cell_x1, cell_x2, 3):
                    draw.line([(i, cell_y1), (i, cell_y2)], fill=line_color, width=line_width)
    
    # Save output if path provided
    if output_path:
        output_img.save(output_path)
        print(f"Cross-hatched image saved to: {output_path}")
    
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
        help="Path to save output image (default: input_name_crosshatch.png)"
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
        help="Cell size for cross-hatching (default: 5)"
    )
    parser.add_argument(
        "-l", "--levels",
        type=int,
        default=4,
        help="Intensity levels for hatching density (default: 4)"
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
    
    args = parser.parse_args()
    
    input_path = Path(args.input_image)
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return
    
    # Determine output path
    if args.output:
        output_path = args.output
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
            line_width=args.line_width
        )
    else:  # edge detection
        print(f"Converting {input_path} using edge detection method...")
        convert_with_edge_detection(input_path, output_path, blur_kernel=args.blur, line_width=args.line_width)
    
    print("Done!")


if __name__ == "__main__":
    main()
