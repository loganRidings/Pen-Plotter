#!/usr/bin/env python3
"""
Calibration script for pen plotter line spacing.
Draws lines with progressively decreasing spacing to find minimum distinct line separation.
"""

import argparse
from pathlib import Path


def generate_calibration_gcode(output_path, start_x=10, start_y=10, line_length=100, 
                               speed=50, spacing_start=10, spacing_end=0.5, num_sets=15,
                               pen_control="servo"):
    """
    Generate G-code for line spacing calibration.
    
    Args:
        output_path: Path to save G-code
        start_x: Starting X position in mm
        start_y: Starting Y position in mm
        line_length: Length of each test line in mm
        speed: Pen movement speed in mm/min
        spacing_start: Largest spacing in mm (default: 10mm)
        spacing_end: Smallest spacing in mm (default: 0.5mm)
        num_sets: Number of test sets (default: 15)
        pen_control: Pen control method ("servo", "m106", or "custom")
    """
    
    gcode = []
    
    # Header
    gcode.append("; Pen Plotter Line Spacing Calibration")
    gcode.append("; Find the minimum distinct line spacing")
    gcode.append("")
    gcode.append("G28 ; Home all axes")
    gcode.append("G21 ; Metric units")
    gcode.append("G90 ; Absolute positioning")
    gcode.append(f"; Pen control mode: {pen_control}")
    gcode.append("")
    
    # Pen up/down helpers based on control mode
    pen_down_cmd = "G0 Z0 ; Pen down" if pen_control == "servo" else \
                   "M106 S255 ; Pen down (solenoid on)" if pen_control == "m106" else \
                   "M280 P0 S10 ; Pen down (servo)"
    
    pen_up_cmd = "G0 Z10 ; Pen up" if pen_control == "servo" else \
                 "M106 S0 ; Pen up (solenoid off)" if pen_control == "m106" else \
                 "M280 P0 S90 ; Pen up (servo)"
    
    # Generate test sets with decreasing spacing
    current_y = start_y
    
    for set_num in range(num_sets):
        # Calculate spacing for this set (logarithmic decrease for better distribution)
        progress = set_num / (num_sets - 1) if num_sets > 1 else 0
        spacing = spacing_start * (spacing_end / spacing_start) ** progress
        
        gcode.append(f"; Test Set {set_num + 1}: Spacing = {spacing:.2f}mm")
        gcode.append("")
        
        # Draw 5 lines per set with current spacing
        num_lines = 5
        for line_num in range(num_lines):
            current_x = start_x + (line_num * spacing)
            
            # Move to line start
            gcode.append(pen_up_cmd)
            gcode.append(f"G0 F{speed*60} X{current_x:.2f} Y{current_y:.2f} ; Move to line start")
            
            # Draw line
            gcode.append(pen_down_cmd)
            gcode.append(f"G1 F{speed*60} X{current_x:.2f} Y{current_y + line_length:.2f} ; Draw line")
        
        # Raise pen after set
        gcode.append(pen_up_cmd)
        gcode.append("")
        
        # Move to next set position
        current_y += line_length + 5  # 5mm gap between sets
    
    # Return to origin and end
    gcode.append("G0 X0 Y0 ; Return to origin")
    gcode.append("M84 ; Disable motors")
    gcode.append("; End of calibration")
    
    # Write to file
    with open(output_path, 'w') as f:
        for cmd in gcode:
            f.write(cmd + '\n')
    
    print(f"Calibration G-code saved to: {output_path}")
    print(f"Generated {num_sets} test sets with spacing from {spacing_start}mm to {spacing_end}mm")
    print("Instructions:")
    print("1. Load this G-code in Bambu Studio")
    print("2. Print on paper")
    print("3. Examine each test set and identify where lines start to blur/merge")
    print("4. The spacing from the last CLEAR set is your minimum distinct spacing")


def generate_advanced_calibration(output_path, start_x=10, start_y=10, line_length=100,
                                  speed=50, pen_control="servo"):
    """
    Generate advanced calibration with multiple parameters.
    Tests different spacing AND different pen speeds.
    
    Args:
        output_path: Path to save G-code
        start_x: Starting X position in mm
        start_y: Starting Y position in mm
        line_length: Length of each test line in mm
        speed: Pen movement speed in mm/min
        pen_control: Pen control method
    """
    
    gcode = []
    
    # Header
    gcode.append("; Advanced Pen Plotter Calibration")
    gcode.append("; Tests line spacing at different speeds")
    gcode.append("")
    gcode.append("G28 ; Home all axes")
    gcode.append("G21 ; Metric units")
    gcode.append("G90 ; Absolute positioning")
    gcode.append("")
    
    pen_down_cmd = "G0 Z0 ; Pen down" if pen_control == "servo" else \
                   "M106 S255 ; Pen down (solenoid on)" if pen_control == "m106" else \
                   "M280 P0 S10 ; Pen down (servo)"
    
    pen_up_cmd = "G0 Z10 ; Pen up" if pen_control == "servo" else \
                 "M106 S0 ; Pen up (solenoid off)" if pen_control == "m106" else \
                 "M280 P0 S90 ; Pen up (servo)"
    
    current_y = start_y
    
    # Test different speeds
    speeds = [30, 50, 75, 100]
    spacings = [5, 2, 1, 0.75, 0.5]
    
    for speed_idx, test_speed in enumerate(speeds):
        gcode.append(f"; Speed Test Section {speed_idx + 1}: {test_speed} mm/min")
        gcode.append("")
        
        for spacing_idx, spacing in enumerate(spacings):
            gcode.append(f"; Speed {test_speed}mm/min - Spacing {spacing}mm")
            
            # Draw test lines
            for line_num in range(4):
                current_x = start_x + (line_num * spacing)
                
                gcode.append(pen_up_cmd)
                gcode.append(f"G0 F{test_speed*60} X{current_x:.2f} Y{current_y:.2f}")
                
                gcode.append(pen_down_cmd)
                gcode.append(f"G1 F{test_speed*60} X{current_x:.2f} Y{current_y + line_length:.2f}")
            
            gcode.append(pen_up_cmd)
            gcode.append("")
            
            current_y += line_length + 3
        
        # Gap between speed sections
        current_y += 5
    
    # Footer
    gcode.append("G0 X0 Y0 ; Return to origin")
    gcode.append("M84 ; Disable motors")
    
    with open(output_path, 'w') as f:
        for cmd in gcode:
            f.write(cmd + '\n')
    
    print(f"Advanced calibration G-code saved to: {output_path}")
    print("Tests 4 speeds × 5 spacings = 20 test groups")
    print("Analyze which speed gives best results at different spacings")


def main():
    parser = argparse.ArgumentParser(
        description="Generate calibration G-code for pen plotter line spacing"
    )
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output G-code filename"
    )
    parser.add_argument(
        "-m", "--mode",
        choices=["simple", "advanced"],
        default="simple",
        help="Calibration mode: simple (spacing only) or advanced (speed + spacing)"
    )
    parser.add_argument(
        "-x", "--start-x",
        type=float,
        default=10,
        help="Starting X position in mm (default: 10)"
    )
    parser.add_argument(
        "-y", "--start-y",
        type=float,
        default=10,
        help="Starting Y position in mm (default: 10)"
    )
    parser.add_argument(
        "-l", "--line-length",
        type=float,
        default=100,
        help="Length of test lines in mm (default: 100)"
    )
    parser.add_argument(
        "-s", "--speed",
        type=float,
        default=50,
        help="Pen movement speed in mm/min (default: 50, only used in simple mode)"
    )
    parser.add_argument(
        "-ss", "--spacing-start",
        type=float,
        default=10,
        help="Largest spacing in mm (default: 10)"
    )
    parser.add_argument(
        "-se", "--spacing-end",
        type=float,
        default=0.5,
        help="Smallest spacing in mm (default: 0.5)"
    )
    parser.add_argument(
        "-n", "--num-sets",
        type=int,
        default=15,
        help="Number of spacing sets to test (default: 15, simple mode only)"
    )
    parser.add_argument(
        "-pc", "--pen-control",
        choices=["servo", "m106", "custom"],
        default="servo",
        help="Pen control method (default: servo)"
    )
    
    args = parser.parse_args()
    
    output_path = Path(args.output)
    
    try:
        if args.mode == "simple":
            generate_calibration_gcode(
                output_path,
                start_x=args.start_x,
                start_y=args.start_y,
                line_length=args.line_length,
                speed=args.speed,
                spacing_start=args.spacing_start,
                spacing_end=args.spacing_end,
                num_sets=args.num_sets,
                pen_control=args.pen_control
            )
        else:  # advanced
            generate_advanced_calibration(
                output_path,
                start_x=args.start_x,
                start_y=args.start_y,
                line_length=args.line_length,
                speed=args.speed,
                pen_control=args.pen_control
            )
        
        print("Done!")
        
    except Exception as e:
        print(f"Error: {e}")
        return


if __name__ == "__main__":
    main()
