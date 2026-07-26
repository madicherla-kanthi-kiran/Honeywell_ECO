"""
IDF Parser and Forward Control Injector for EnergyPlus files.
Handles reading, AST manipulation, setpoint injection, and error log extraction.
"""

import os
import re
from typing import Dict, Any, List, Optional, Tuple

class IDFParser:
    """
    Parses EnergyPlus .idf files, manages schedule modifications,
    injects AI dynamic setpoints, and extracts execution logs.
    """

    def __init__(self, idf_path: str):
        self.idf_path = idf_path
        self.content = ""
        self.objects: Dict[str, List[Dict[str, Any]]] = {}
        self.use_eppy = False
        self.idf_eppy = None

        if os.path.exists(idf_path):
            self.read_file()
            self._try_init_eppy()

    def read_file(self) -> str:
        """Reads the raw IDF file content."""
        with open(self.idf_path, 'r', encoding='utf-8', errors='ignore') as f:
            self.content = f.read()
        self._parse_raw_objects()
        return self.content

    def _try_init_eppy(self):
        """Attempts to initialize eppy if available."""
        try:
            from eppy.modeleditor import IDF
            # Set dummy idd if not set
            if not hasattr(IDF, 'iddname') or not IDF.iddname:
                # Eppy requires IDD file if full validation is performed
                pass
            # We can use eppy or regex AST
            self.use_eppy = True
        except Exception:
            self.use_eppy = False

    def _parse_raw_objects(self):
        """Regex-based robust AST parser for IDF objects."""
        self.objects = {}
        # Remove comments starting with !
        clean_lines = []
        for line in self.content.splitlines():
            line_no_comment = line.split('!')[0].strip()
            if line_no_comment:
                clean_lines.append(line_no_comment)

        clean_content = " ".join(clean_lines)
        blocks = [b.strip() for b in clean_content.split(';') if b.strip()]

        for block in blocks:
            tokens = [t.strip() for t in block.split(',') if t.strip()]
            if not tokens:
                continue
            obj_type = tokens[0]
            obj_name = tokens[1] if len(tokens) > 1 else "Unnamed"
            
            if obj_type not in self.objects:
                self.objects[obj_type] = []
            
            self.objects[obj_type].append({
                "name": obj_name,
                "fields": tokens[1:],
                "raw": block + ";"
            })

    def get_building_info(self) -> Dict[str, Any]:
        """Extracts general building information from IDF."""
        bldg_name = "Unknown Building"
        if "Building" in self.objects and self.objects["Building"]:
            bldg_name = self.objects["Building"][0]["name"]

        zones = [z["name"] for z in self.objects.get("Zone", [])]
        schedules = [s["name"] for s in self.objects.get("Schedule:Compact", [])]
        thermostats = [t["name"] for t in self.objects.get("ThermostatSetpoint:DualSetpoint", [])]

        return {
            "building_name": bldg_name,
            "zone_count": len(zones),
            "zones": zones,
            "schedules": schedules,
            "thermostats": thermostats
        }

    def inject_dynamic_setpoints(
        self,
        output_path: str,
        heating_setpoint: float,
        cooling_setpoint: float,
        schedule_name_suffix: str = "AI"
    ) -> bool:
        """
        Forward Control Injection: Updates heating and cooling setpoints
        and saves modified EnergyPlus IDF file.
        """
        modified_content = self.content

        # Update Cooling Schedule in content
        cool_pattern = r"(Schedule:Compact,\s*Cooling_Setpoint_Schedule_AI,[\s\S]*?Until:\s*24:00,\s*)([\d\.]+);"
        if re.search(cool_pattern, modified_content):
            modified_content = re.sub(
                cool_pattern,
                rf"\g<1>{cooling_setpoint:.2f};",
                modified_content
            )
        else:
            # Fallback replace standard cooling schedule setpoint
            modified_content = re.sub(
                r"(Schedule:Compact,\s*Cooling_Setpoint_Schedule,[\s\S]*?Until:\s*24:00,\s*)([\d\.]+);",
                rf"\g<1>{cooling_setpoint:.2f};",
                modified_content
            )

        # Update Heating Schedule in content
        heat_pattern = r"(Schedule:Compact,\s*Heating_Setpoint_Schedule_AI,[\s\S]*?Until:\s*24:00,\s*)([\d\.]+);"
        if re.search(heat_pattern, modified_content):
            modified_content = re.sub(
                heat_pattern,
                rf"\g<1>{heating_setpoint:.2f};",
                modified_content
            )
        else:
            modified_content = re.sub(
                r"(Schedule:Compact,\s*Heating_Setpoint_Schedule,[\s\S]*?Until:\s*24:00,\s*)([\d\.]+);",
                rf"\g<1>{heating_setpoint:.2f};",
                modified_content
            )

        # Write to destination output path
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(modified_content)

        return True

    @staticmethod
    def extract_simulation_error_logs(err_filepath: str) -> Dict[str, Any]:
        """
        Parses EnergyPlus .eplusout.err files to detect warnings,
        severe errors, fatal crashes, or setpoint out-of-bound notices.
        """
        if not os.path.exists(err_filepath):
            return {
                "file_exists": False,
                "warnings": 0,
                "severe_errors": 0,
                "fatal_errors": 0,
                "logs": ["No error file found."]
            }

        warnings = 0
        severe = 0
        fatal = 0
        log_messages = []

        with open(err_filepath, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line_str = line.strip()
                if "** Warning **" in line_str:
                    warnings += 1
                    log_messages.append(line_str)
                elif "** Severe  **" in line_str:
                    severe += 1
                    log_messages.append(line_str)
                elif "** Fatal   **" in line_str:
                    fatal += 1
                    log_messages.append(line_str)

        return {
            "file_exists": True,
            "warnings": warnings,
            "severe_errors": severe,
            "fatal_errors": fatal,
            "log_summary": log_messages[:10],
            "status": "PASS" if (severe == 0 and fatal == 0) else "FAIL"
        }
