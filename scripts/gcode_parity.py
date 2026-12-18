# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["svg-to-gcode==1.5.*", "numpy<2"]
# ///
"""Compare the old svg-to-gcode pipeline against the direct GCODE writer.

This script parses a fixed SVG with the old ``svg_to_gcode`` library and
prints the command grammar and bounds. The direct writer in
``jingle_scribble.render.gcode`` must produce the same pen sequence and
command grammar for the same polylines.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from svg_to_gcode.compiler import Compiler, interfaces
from svg_to_gcode.geometry import Vector
from svg_to_gcode.svg_parser import Transformation, parse_root
from xml.etree import ElementTree


class CustomInterface(interfaces.Gcode):
    def laser_off(self) -> str:
        return "G0 Z0;"

    def set_laser_power(self, power: float) -> str:
        return "G0 Z0;" if power < 0.5 else "G0 Z5;"

    def linear_move(self, x: float | None = None, y: float | None = None, z: float | None = None) -> str:
        if self._next_speed is None:
            raise ValueError("undefined movement speed")
        if x is None and y is None and z is None:
            return ""
        command = "G1" if self._next_speed > 0 else "G0"
        if self._current_speed != self._next_speed:
            self._current_speed = self._next_speed
            command += f" F{self._current_speed}" if self._current_speed > 0 else ""
        if x is not None:
            command += f" X{x:.{self.precision}f}"
        if y is not None:
            command += f" Y{y:.{self.precision}f}"
        if z is not None:
            command += f" Z{z:.{self.precision}f}"
        if self.position is not None or (x is not None and y is not None):
            if x is None:
                x = self.position.x
            if y is None:
                y = self.position.y
            self.position = Vector(x, y)
        return command + ";"


def main() -> int:
    svg_path = Path(sys.argv[1])
    root = ElementTree.fromstring(svg_path.read_text())
    t = Transformation()
    t.add_scale(1, -1)
    curves = parse_root(root, False, None, False, True, t)
    compiler = Compiler(
        CustomInterface,
        cutting_speed=2000,
        movement_speed=-1,
        pass_depth=0,
        custom_footer=["G0 Z0;", "G0 X0 Y0 Z0;"],
    )
    compiler.append_curves(curves)
    gcode = compiler.compile()
    commands = [line for line in gcode.splitlines() if line.strip()]
    grammar = sorted({re.match(r"^[A-Z]\d+", line).group(0) for line in commands if re.match(r"^[A-Z]\d+", line)})
    pen = sum(1 for line in commands if line in {"G0 Z0;", "G0 Z5;"})
    print(f"commands={len(commands)} pen_toggles={pen} grammar={grammar}")
    print("last three", commands[-3:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
