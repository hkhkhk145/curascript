import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

for package in (
    "cura",
    "cura.plugins",
    "cura.plugins.PostProcessingPlugin",
    "cura.plugins.PostProcessingPlugin.scripts",
):
    module = types.ModuleType(package)
    module.__path__ = []
    sys.modules[package] = module

script_module = types.ModuleType("cura.plugins.PostProcessingPlugin.Script")


class Script:
    def __init__(self):
        self.values = {}

    def getSettingValueByKey(self, key):
        return self.values.get(key)


script_module.Script = Script
sys.modules[script_module.__name__] = script_module

spec = importlib.util.spec_from_file_location(
    "cura.plugins.PostProcessingPlugin.scripts.PlotterPen",
    ROOT / "PlotterPen.py",
)
plotter_pen_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plotter_pen_module
spec.loader.exec_module(plotter_pen_module)


class PlotterPenTest(unittest.TestCase):
    def process(self, gcode, settings=None):
        plugin = plotter_pen_module.PlotterPen()
        if settings:
            plugin.values.update(settings)
        return plugin.execute([gcode])[0].splitlines()

    def test_settings_use_cura_definition_version(self):
        plugin = plotter_pen_module.PlotterPen()
        settings = json.loads(plugin.getSettingDataString())
        self.assertEqual(settings["version"], 2)

    def test_temperature_and_prime_line_are_removed(self):
        lines = self.process(
            """M104 S200
M109 S200
M140 S60
M190 S60
M105
M116
G90
G1 X5 Y5 E1
;LAYER_COUNT:1
;LAYER:0
;TYPE:SKIRT
G0 X1 Y1
G1 X2 Y1 E2
;TYPE:BRIM
G0 X3 Y3
G1 X4 Y3 E3
;TYPE:INNER WALL
G0 Z0.2
G0 X10 Y10
G1 X20 Y10 E4
"""
        )
        self.assertFalse(any(line.startswith(("M104", "M105", "M109", "M116", "M140", "M190")) for line in lines))
        self.assertNotIn("G1 X5 Y5 E1", lines)
        self.assertNotIn("G1 X2 Y1 E2", lines)
        self.assertNotIn("G1 X4 Y3 E3", lines)
        self.assertIn("G1 X20 Y10 E4", lines)

    def test_first_path_and_travels_are_pen_controlled(self):
        lines = self.process(
            """G90
M82
;LAYER:0
;TYPE:INNER WALL
G0 Z0.2
G0 X10 Y10
G1 X20 Y10 E1
G0 X20 Y20
G1 X30 Y20 E2
"""
        )
        first_travel = lines.index("G0 X10 Y10")
        self.assertEqual(lines[first_travel - 1], "G0 Z2")
        first_path = lines.index("G1 X20 Y10 E1")
        self.assertEqual(lines[first_path - 1], "G0 Z0.2")
        second_travel = lines.index("G0 X20 Y20")
        self.assertEqual(lines[second_travel - 1], "G0 Z2")
        second_path = lines.index("G1 X30 Y20 E2")
        self.assertEqual(lines[second_path - 1], "G0 Z0.2")

    def test_mid_print_homing_is_safe_and_restores_xy(self):
        lines = self.process(
            """G90
M82
;LAYER:0
;TYPE:INNER WALL
G0 Z0.2
G0 X10 Y10
G1 X20 Y10 E1
G28
G0 X30 Y30
G1 X40 Y30 E2
"""
        )
        homing = lines.index("G28 X Y")
        self.assertEqual(lines[homing - 1], "G0 Z2")
        self.assertEqual(lines[homing + 1], "G0 X0 Y0")
        self.assertEqual(lines[homing + 2], "G28 Z")
        self.assertEqual(lines[homing + 3], "G0 Z2")
        self.assertEqual(lines[homing + 4], "G0 X20 Y10")
        self.assertNotIn("G28", lines)

    def test_combined_travel_z_is_deferred(self):
        lines = self.process(
            """G90
M82
;LAYER:0
;TYPE:INNER WALL
G0 X10 Y10 Z0.2
G1 X20 Y10 E1
"""
        )
        self.assertIn("G0 X10 Y10", lines)
        self.assertNotIn("G0 X10 Y10 Z0.2", lines)
        path = lines.index("G1 X20 Y10 E1")
        self.assertEqual(lines[path - 1], "G0 Z0.2")
        self.assertEqual(lines[path - 2], "G0 X10 Y10")

    def test_end_raises_pen_before_final_commands(self):
        lines = self.process(
            """G90
M82
;LAYER:0
;TYPE:INNER WALL
G0 Z0.2
G0 X10 Y10
G1 X20 Y10 E1
M84
"""
        )
        self.assertEqual(lines[-2:], ["G0 Z2", "M84"])

    def test_relative_extrusion_travel_is_not_drawn(self):
        lines = self.process(
            """G90
M83
;LAYER:0
;TYPE:INNER WALL
G0 Z0.2
G0 X10 Y10
G1 X20 Y10 E1
G1 X20 Y20 E-1
G1 X30 Y20 E1
"""
        )
        travel = lines.index("G1 X20 Y20 E-1")
        self.assertEqual(lines[travel - 1], "G0 Z2")
        path = lines.index("G1 X30 Y20 E1")
        self.assertEqual(lines[path - 1], "G0 Z0.2")

    def test_unsafe_z_settings_are_clamped(self):
        lines = self.process(
            """G90
M82
;LAYER:0
;TYPE:INNER WALL
G0 X10 Y10
G1 X20 Y10 E1
""",
            {"safe_z": 0.5, "fallback_write_z": 1.5},
        )
        self.assertIn("G0 Z1", lines)
        self.assertIn("G0 Z0.999", lines)


if __name__ == "__main__":
    unittest.main()
