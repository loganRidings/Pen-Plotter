#!/usr/bin/env python3
"""
Convert a black and white image to G-code for pen plotter on Bambu Lab A1.
Traces black lines/areas with pen up/down control.
"""

import cv2
import numpy as np
from pathlib import Path
import argparse


class ImageToPenGCode:
    """Convert image contours to G-code for pen plotter."""
    
    def __init__(self, image_path, bed_width=256, bed_depth=256, pen_control="servo"):
        """
        Initialize pen plotter converter.
        
        Args:
            image_path: Path to input image
            bed_width: Printer bed width in mm (default: 256 for A1)
            bed_depth: Printer bed depth in mm (default: 256 for A1)
            pen_control: "servo" for Z-axis servo, "m106" for fan control, or "custom"
        """
        self.image_path = image_path
        self.bed_width = bed_width
        self.bed_depth = bed_depth
        self.pen_control = pen_control
        
        # Load and process image
        self.img = cv2.imread(str(image_path))
        if self.img is None:
            raise FileNotFoundError(f"Could not load image: {image_path}")
        
        self.gray = cv2.cvtColor(self.img, cv2.COLOR_BGR2GRAY)
        self.height, self.width = self.gray.shape
        
        self.gcode_commands = []
        self.scale_x = bed_width / self.width
        self.scale_y = bed_depth / self.height
    def pen_down(self):
        """Generate command to lower pen."""
        if self.pen_control == "servo":
            # Z-axis servo: lower pen (Z0)
            self.gcode_commands.append("G0 Z0 ; Pen down")
        elif self.pen_control == "m106":
            # Fan control: enable pen solenoid
            self.gcode_commands.append("M106 S255 ; Pen down (solenoid on)")
        elif self.pen_control == "custom":
            # Custom M-command for pen control
            self.gcode_commands.append("M280 P0 S10 ; Pen down (servo)")
    
    def pen_up(self):
        """Generate command to raise pen."""
        if self.pen_control == "servo":
            # Z-axis servo: raise pen (Z10)
            self.gcode_commands.append("G0 Z10 ; Pen up")
        elif self.pen_control == "m106":
            # Fan control: disable pen solenoid
            self.gcode_commands.append("M106 S0 ; Pen up (solenoid off)")
        elif self.pen_control == "custom":
            # Custom M-command for pen control
            self.gcode_commands.append("M280 P0 S90 ; Pen up (servo)")
    
    def find_contours(self, threshold=127, min_area=50, dilate=0):
        """
        Find black line contours in image.
        
        Args:
            threshold: Threshold value for binary image
            min_area: Minimum contour area to include (pixels squared)
            dilate: Dilation iterations to thicken thin lines (0 = no dilation)
        
        Returns:
            List of contours
        """
        # Threshold image (black = 0, white = 255)
        _, binary = cv2.threshold(self.gray, threshold, 255, cv2.THRESH_BINARY_INV)
        
        # Dilate to thicken thin 1-pixel lines
        if dilate > 0:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            binary = cv2.dilate(binary, kernel, iterations=dilate)
        
        # Find contours
        contours, _ = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        
        # Filter by minimum area
        filtered_contours = [
            cnt for cnt in contours
            if cv2.contourArea(cnt) >= min_area
        ]
        
        return filtered_contours
    
    def image_to_print_coords(self, x, y):
        """Convert image coordinates to printer coordinates."""
        # Map image coordinates to bed coordinates
        # Flip Y because image Y increases downward, but printer Y should increase upward
        print_x = x * self.scale_x
        print_y = (self.height - y) * self.scale_y
        return print_x, print_y
    
    def add_header(self):
        """Add G-code header."""
        self.gcode_commands.append("; Generated G-code for Bambu Lab A1 Pen Plotter")
        self.gcode_commands.append("; Black & white image to pen plotter conversion")
        self.gcode_commands.append("")
        self.gcode_commands.append("G28 ; Home all axes")
        self.gcode_commands.append("G21 ; Metric units")
        self.gcode_commands.append("G90 ; Absolute positioning")
        self.gcode_commands.append(f"; Pen control mode: {self.pen_control}")
        self.gcode_commands.append("")
    
    def contour_to_gcode(self, contour, speed=50):
        """
        Convert a contour to G-code movement commands.
        
        Args:
            contour: OpenCV contour
            speed: Pen movement speed in mm/min
        """
        # Approximate contour to reduce number of points
        epsilon = 0.02 * cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, epsilon, True)
        
        if len(approx) < 2:
            return
        
        # Raise pen and move to first point
        self.pen_up()
        first_point = approx[0][0]
        x, y = self.image_to_print_coords(float(first_point[0]), float(first_point[1]))
        self.gcode_commands.append(f"G0 F{speed*60} X{x:.2f} Y{y:.2f} ; Move to start")
        
        # Lower pen and draw along contour
        self.pen_down()
        for point in approx[1:]:
            x, y = self.image_to_print_coords(float(point[0][0]), float(point[0][1]))
            self.gcode_commands.append(f"G1 F{speed*60} X{x:.2f} Y{y:.2f} ; Draw")
        
        # Raise pen after contour
        self.pen_up()
        self.gcode_commands.append("")
    
    def add_footer(self):
        """Add G-code footer."""
        self.pen_up()
        self.gcode_commands.append("G0 X0 Y0 ; Return to origin")
        self.gcode_commands.append("M84 ; Disable motors")
        self.gcode_commands.append("; End of G-code")
    
    def generate_gcode(self, threshold=127, min_area=50, speed=50, dilate=0):
        """
        Generate complete G-code from image.
        
        Args:
            threshold: Image threshold value
            min_area: Minimum contour area
            speed: Pen movement speed in mm/min
            dilate: Dilation iterations to thicken thin lines (0 = no dilation)
        
        Returns:
            List of G-code commands
        """
        self.gcode_commands = []
        
        # Add header
        self.add_header()
        
        # Find and convert contours
        contours = self.find_contours(threshold, min_area, dilate)
        print(f"Found {len(contours)} contours")
        
        for i, contour in enumerate(contours):
            self.gcode_commands.append(f"; Contour {i+1}")
            self.contour_to_gcode(contour, speed)
        
        # Add footer
        self.add_footer()
        
        return self.gcode_commands
    
    def save_gcode(self, output_path):
        """Save G-code to file."""
        with open(output_path, 'w') as f:
            for cmd in self.gcode_commands:
                f.write(cmd + '\n')
        print(f"G-code saved to: {output_path}")
    
    def save_preview(self, output_path):
        """Save visualization of traced contours."""
        preview = cv2.cvtColor(self.gray, cv2.COLOR_GRAY2BGR)
        contours = self.find_contours()
        cv2.drawContours(preview, contours, -1, (0, 255, 0), 1)
        cv2.imwrite(str(output_path), preview)
        print(f"Preview saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Convert black and white image to G-code for Bambu Lab A1 pen plotter"
    )
    parser.add_argument(
        "input_image",
        help="Path to input image (black lines on white background)"
    )
    parser.add_argument(
        "-o", "--output",
        help="Path to save G-code (default: input_name.gcode)"
    )
    parser.add_argument(
        "-p", "--preview",
        help="Save contour preview image"
    )
    parser.add_argument(
        "-t", "--threshold",
        type=int,
        default=127,
        help="Binary threshold value (default: 127)"
    )
    parser.add_argument(
        "-a", "--min-area",
        type=int,
        default=50,
        help="Minimum contour area in pixels (default: 50)"
    )
    parser.add_argument(
        "-w", "--bed-width",
        type=float,
        default=256,
        help="Bed width in mm (default: 256)"
    )
    parser.add_argument(
        "-d", "--bed-depth",
        type=float,
        default=256,
        help="Bed depth in mm (default: 256)"
    )
    parser.add_argument(
        "-s", "--speed",
        type=int,
        default=50,
        help="Pen movement speed in mm/min (default: 50)"
    )
    parser.add_argument(
        "-dil", "--dilate",
        type=int,
        default=0,
        help="Dilation iterations to thicken thin lines (default: 0, try 1-2 for edge-detected images)"
    )
    parser.add_argument(
        "-pc", "--pen-control",
        choices=["servo", "m106", "custom"],
        default="servo",
        help="Pen control method: servo (Z-axis), m106 (solenoid), or custom M-command (default: servo)"
    )
    
    args = parser.parse_args()
    
    input_path = Path(args.input_image)
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return
    
    # Determine output paths
    if args.output:
        output_path = args.output
    else:
        output_path = input_path.parent / f"{input_path.stem}.gcode"
    
    if args.preview:
        preview_path = args.preview
    else:
        preview_path = input_path.parent / f"{input_path.stem}_preview.png"
    
    try:
        # Convert image to G-code
        converter = ImageToPenGCode(
            input_path,
            bed_width=args.bed_width,
            bed_depth=args.bed_depth,
            pen_control=args.pen_control
        )
        
        gcode = converter.generate_gcode(
            threshold=args.threshold,
            min_area=args.min_area,
            speed=args.speed,
            dilate=args.dilate
        )
        
        converter.save_gcode(output_path)
        converter.save_preview(preview_path)
        
        print(f"Generated {len(gcode)} G-code commands")
        print(f"Pen control mode: {args.pen_control}")
        print("Done!")
        
    except Exception as e:
        print(f"Error: {e}")
        return


if __name__ == "__main__":
    main()
