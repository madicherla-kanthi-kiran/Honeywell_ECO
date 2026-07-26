"""
Unit tests for IDFParser module.
"""

import os
import pytest
from src.engine.idf_parser import IDFParser

def test_idf_parsing():
    idf_path = "models/baseline_building.idf"
    assert os.path.exists(idf_path)

    parser = IDFParser(idf_path)
    info = parser.get_building_info()

    assert info["building_name"] == "Campus_Office_Zone_Baseline"
    assert info["zone_count"] == 1
    assert "Main_Office_Zone" in info["zones"]

def test_forward_control_injection(tmp_path):
    idf_path = "models/baseline_building.idf"
    parser = IDFParser(idf_path)

    out_idf = os.path.join(tmp_path, "test_modified.idf")
    success = parser.inject_dynamic_setpoints(
        output_path=out_idf,
        heating_setpoint=20.0,
        cooling_setpoint=25.5
    )

    assert success
    assert os.path.exists(out_idf)

    # Verify injected content in output IDF
    with open(out_idf, 'r') as f:
        content = f.read()
    assert "25.50;" in content or "25.5;" in content

def test_error_log_parser(tmp_path):
    err_file = os.path.join(tmp_path, "eplusout.err")
    with open(err_file, 'w') as f:
        f.write("** Warning ** Setpoint out of bounds in Zone 1\n** Severe  ** Convergence failure\n")

    logs = IDFParser.extract_simulation_error_logs(err_file)
    assert logs["file_exists"] is True
    assert logs["warnings"] == 1
    assert logs["severe_errors"] == 1
    assert logs["status"] == "FAIL"
