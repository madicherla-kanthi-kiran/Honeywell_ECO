"""
Tests for the MCP server validation tool and new tools.
"""

import pytest
from mcp_server.validation_tool import ValidationTool
from mcp_server.weather_tool import WeatherTool
from mcp_server.energy_tool import EnergyTool
from mcp_server.log_parser import LogParserTool


class TestValidationTool:
    def test_valid_action(self):
        tool = ValidationTool()
        result = tool.execute(
            cooling_setpoint=24.0,
            heating_setpoint=21.0,
            ventilation_rate=0.6
        )
        assert result["is_valid"] is True
        assert result["status"] == "VALID"

    def test_invalid_cooling_below_min(self):
        tool = ValidationTool()
        result = tool.execute(cooling_setpoint=20.0, heating_setpoint=21.0)
        assert result["is_valid"] is False
        assert len(result["issues"]) > 0

    def test_deadband_violation(self):
        tool = ValidationTool()
        result = tool.execute(cooling_setpoint=22.0, heating_setpoint=22.0)
        assert result["is_valid"] is False
        assert any("Deadband" in issue for issue in result["issues"])

    def test_low_ventilation_occupied(self):
        tool = ValidationTool()
        result = tool.execute(
            cooling_setpoint=24.0, heating_setpoint=21.0,
            ventilation_rate=0.1, occupancy=30
        )
        assert result["is_valid"] is False


class TestWeatherTool:
    def test_weather_read(self):
        tool = WeatherTool()
        result = tool.execute(current_hour=12.0, forecast_hours=4)
        assert result["status"] == "SUCCESS"
        assert "current_conditions" in result
        assert "forecast" in result
        assert len(result["forecast"]) == 5


class TestLogParserTool:
    def test_clean_log(self, tmp_path):
        # Create an empty error log
        err_file = tmp_path / "eplusout.err"
        err_file.write_text("EnergyPlus completed successfully.\n")

        tool = LogParserTool()
        result = tool.execute(str(err_file))
        assert result["status"] == "SUCCESS"
        assert result["severity"] == "CLEAN"

    def test_warning_log(self, tmp_path):
        err_file = tmp_path / "eplusout.err"
        err_file.write_text("** Warning ** Setpoint issue\n** Warning ** Another issue\n")

        tool = LogParserTool()
        result = tool.execute(str(err_file))
        assert result["severity"] in ["LOW", "MODERATE"]
