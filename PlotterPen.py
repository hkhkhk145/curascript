import re
from typing import Dict, List, Optional

from ..Script import Script


class PlotterPen(Script):
    _temperature_commands = {
        "M104",
        "M105",
        "M109",
        "M116",
        "M140",
        "M141",
        "M155",
        "M190",
        "M191",
    }
    _motion_commands = {"G0", "G1", "G2", "G3"}
    _command_pattern = re.compile(r"^\s*(?:N\d+\s+)?([A-Za-z])(\d+)")
    _parameter_pattern = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))")

    def __init__(self):
        super().__init__()

    def getSettingDataString(self):
        return """{
            "name": "Plotter Pen",
            "key": "PlotterPen",
            "metadata": {},
            "version": 2,
            "settings": {
                "safe_z": {
                    "label": "Safe Z (Pen up)",
                    "description": "Z height used whenever the pen must not touch the paper.",
                    "type": "float",
                    "default_value": 2.0,
                    "minimum_value": 1.0,
                    "maximum_value": 20.0,
                    "unit": "mm"
                },
                "write_below": {
                    "label": "Pen down below Z",
                    "description": "Below this Z threshold, XY movement can draw.",
                    "type": "float",
                    "default_value": 1.0,
                    "minimum_value": 0.1,
                    "maximum_value": 10.0,
                    "unit": "mm"
                },
                "fallback_write_z": {
                    "label": "Fallback writing Z",
                    "description": "Used for the first drawing move if the G-code contains no earlier writing Z height.",
                    "type": "float",
                    "default_value": 0.2,
                    "minimum_value": 0.0,
                    "maximum_value": 10.0,
                    "unit": "mm"
                },
                "remove_prime_line": {
                    "label": "Remove prime line, skirt and brim",
                    "description": "Removes motion commands before the first layer and the complete skirt and brim sections.",
                    "type": "bool",
                    "default_value": true
                }
            }
        }"""

    def execute(self, data: List[str]) -> List[str]:
        if not data:
            return data
        lines = []
        for chunk in data:
            lines.extend(chunk.splitlines())
        filtered = self._filter_lines(lines)
        processed = self._process(filtered)
        return ["\n".join(processed) + "\n"]

    def _setting(self, key: str, default):
        value = self.getSettingValueByKey(key)
        return default if value is None else value

    def _command(self, line: str) -> str:
        match = self._command_pattern.match(line)
        if match is None:
            return ""
        return f"{match.group(1).upper()}{int(match.group(2))}"

    def _parameters(self, line: str) -> Dict[str, float]:
        code = line.split(";", 1)[0]
        command_match = self._command_pattern.match(code)
        if command_match is None:
            return {}
        parameters = {}
        for match in self._parameter_pattern.finditer(code, command_match.end()):
            parameters[match.group(1).upper()] = float(match.group(2))
        return parameters

    def _number(self, value: float) -> str:
        return f"{value:.5f}".rstrip("0").rstrip(".")

    def _move(self, command: str, parameters: Dict[str, float]) -> str:
        parts = [command]
        for key, value in parameters.items():
            parts.append(f"{key}{self._number(value)}")
        return " ".join(parts)

    def _without_parameter(self, line: str, command: str, excluded: str) -> str:
        parameters = self._parameters(line)
        parts = [command]
        for key, value in parameters.items():
            if key != excluded:
                parts.append(f"{key}{self._number(value)}")
        if ";" in line:
            parts.append(line[line.index(";") :].strip())
        return " ".join(parts)

    def _filter_lines(self, lines: List[str]) -> List[str]:
        remove_prime_line = bool(self._setting("remove_prime_line", True))
        first_layer_index: Optional[int] = None
        if remove_prime_line:
            for index, line in enumerate(lines):
                if re.match(r"^\s*;LAYER:0\s*$", line, re.IGNORECASE):
                    first_layer_index = index
                    break
        filtered = []
        skipping_section = False
        for index, line in enumerate(lines):
            upper = line.strip().upper()
            command = self._command(line)
            if command in self._temperature_commands:
                continue
            if remove_prime_line:
                if re.match(r"^;TYPE:(SKIRT|BRIM)\b", upper):
                    skipping_section = True
                    continue
                if skipping_section:
                    if upper.startswith(";TYPE:") or re.match(r"^;LAYER:\d+", upper):
                        skipping_section = False
                    else:
                        continue
                if (
                    first_layer_index is not None
                    and index < first_layer_index
                    and command in self._motion_commands
                ):
                    continue
            filtered.append(line)
        return filtered

    def _process(self, lines: List[str]) -> List[str]:
        write_below = float(self._setting("write_below", 1.0))
        safe_z = max(float(self._setting("safe_z", 2.0)), write_below)
        fallback_write_z = max(
            0.0,
            min(float(self._setting("fallback_write_z", 0.2)), write_below - 0.001),
        )
        absolute_xyz = True
        absolute_e = True
        x = 0.0
        y = 0.0
        z = 0.0
        e = 0.0
        pen_down = False
        pending_z: Optional[float] = None
        last_write_z: Optional[float] = None
        seen_motion = False
        output = []

        for line in lines:
            command = self._command(line)
            parameters = self._parameters(line)
            if not command:
                output.append(line)
                continue
            if command == "G90":
                absolute_xyz = True
                output.append(line)
                continue
            if command == "G91":
                absolute_xyz = False
                output.append(line)
                continue
            if command == "M82":
                absolute_e = True
                output.append(line)
                continue
            if command == "M83":
                absolute_e = False
                output.append(line)
                continue
            if command == "G92":
                x = parameters.get("X", x)
                y = parameters.get("Y", y)
                z = parameters.get("Z", z)
                e = parameters.get("E", e)
                output.append(line)
                continue
            if command == "G28":
                resume_x = x
                resume_y = y
                restore_xy = seen_motion
                output.extend(
                    [
                        "G90",
                        self._move("G0", {"Z": safe_z}),
                        "G28 X Y",
                        self._move("G0", {"X": 0.0, "Y": 0.0}),
                        "G28 Z",
                        self._move("G0", {"Z": safe_z}),
                    ]
                )
                if restore_xy:
                    output.append(self._move("G0", {"X": resume_x, "Y": resume_y}))
                if not absolute_xyz:
                    output.append("G91")
                x = resume_x if restore_xy else 0.0
                y = resume_y if restore_xy else 0.0
                z = safe_z
                pen_down = False
                pending_z = None
                continue
            if command in self._motion_commands:
                if "X" in parameters or "Y" in parameters or "Z" in parameters:
                    seen_motion = True
                target_x = parameters.get("X", x) if absolute_xyz else x + parameters.get("X", 0.0)
                target_y = parameters.get("Y", y) if absolute_xyz else y + parameters.get("Y", 0.0)
                target_z = parameters.get("Z", z) if absolute_xyz else z + parameters.get("Z", 0.0)
                xy_move = "X" in parameters or "Y" in parameters
                e_delta = 0.0
                if "E" in parameters:
                    if absolute_e:
                        e_delta = parameters["E"] - e
                        e = parameters["E"]
                    else:
                        e_delta = parameters["E"]
                        e += parameters["E"]
                drawing = xy_move and e_delta > 0.0001
                if "Z" in parameters and target_z >= write_below:
                    drawing = False
                if "Z" in parameters and target_z < write_below:
                    last_write_z = target_z

                if drawing:
                    if not pen_down:
                        if pending_z is not None and pending_z < write_below:
                            draw_z = pending_z
                        elif target_z < write_below:
                            draw_z = target_z
                        elif z < write_below:
                            draw_z = z
                        elif last_write_z is not None:
                            draw_z = last_write_z
                        else:
                            draw_z = fallback_write_z
                        output.append(self._move("G0", {"Z": draw_z}))
                        z = draw_z
                        if "Z" not in parameters:
                            target_z = draw_z
                        pen_down = z < write_below
                        pending_z = None
                    output.append(line)
                    x = target_x
                    y = target_y
                    z = target_z
                    pen_down = z < write_below
                    pending_z = None
                    continue

                if pen_down or z < write_below:
                    output.append(self._move("G0", {"Z": safe_z}))
                    z = safe_z
                    pen_down = False
                    if "Z" not in parameters:
                        target_z = safe_z

                if "Z" in parameters and target_z < write_below:
                    pending_z = target_z
                    if xy_move or "E" in parameters:
                        output.append(self._without_parameter(line, command, "Z"))
                    x = target_x
                    y = target_y
                    continue

                output.append(line)
                x = target_x
                y = target_y
                z = target_z
                pen_down = z < write_below
                if "Z" in parameters and target_z >= write_below:
                    pending_z = None
                continue

            if pen_down and command in {"G29", "G30", "M18", "M84", "M600"}:
                output.append(self._move("G0", {"Z": safe_z}))
                z = safe_z
                pen_down = False
            output.append(line)

        if pen_down or z < write_below:
            output.append(self._move("G0", {"Z": safe_z}))
        return output
