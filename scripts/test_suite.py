#!/usr/bin/env python3
"""Automated Test Suite for Organon-HoloTwin-HA v4.0."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from simulator.physics import BerreDigitalTwinEngine, psychrometrics_magnus_tetens  # noqa: E402
from simulator.seasonal import run_annual_4seasons_simulation  # noqa: E402


def main() -> None:
    # 1. AST & Schema checks
    py_files = list(ROOT.rglob("*.py"))
    for pf in py_files:
        ast.parse(pf.read_text(encoding="utf-8"), filename=str(pf))

    json_files = list(ROOT.rglob("*.json"))
    for jf in json_files:
        json.loads(jf.read_text(encoding="utf-8"))

    yaml_files = list(ROOT.rglob("*.yaml")) + list(ROOT.rglob("*.yml"))
    for yf in yaml_files:
        yaml.safe_load(yf.read_text(encoding="utf-8").replace("!secret ", ""))

    # 2. HACS layout verification
    assert (ROOT / "hacs.json").exists(), "Missing root hacs.json"
    manifest = json.loads((ROOT / "custom_components" / "berre_digital_twin" / "manifest.json").read_text())
    assert manifest["domain"] == "berre_digital_twin" and manifest["version"] == "4.1.0"

    # 3. Physics & Psychrometric verification
    p_ext = psychrometrics_magnus_tetens(10.8, 81.0)
    p_int = psychrometrics_magnus_tetens(15.3, 55.0)
    assert p_ext["abs_humidity_gm3"] > p_int["abs_humidity_gm3"]

    eng = BerreDigitalTwinEngine()
    snap = eng.evaluate_snapshot(ecoflow_soc_pct=100.0, outlander_soc_pct=100.0, v24_voltage=27.4) if False else eng.evaluate_snapshot(
        ecoflow_soc_pct=100.0, outlander_soc_pct=100.0, ecoworthy_24v_voltage=27.4, fuel_reserve_liters=60.0
    )
    assert abs(snap["electricity_cistern"]["total_available_kwh"] - 163.94) < 0.05

    # 4. 4-Season Simulator verification
    yr = run_annual_4seasons_simulation()
    assert len(yr["monthly"]) == 12 and len(yr["seasons_summary"]) == 4
    assert yr["annual_kpis"]["food_total_kg"] > 500
    assert yr["annual_kpis"]["pv_production_kwh"] > 4000

    print(
        f"[OK TEST SUITE] {len(py_files)} py, {len(json_files)} json, {len(yaml_files)} yaml validated | "
        f"Annual PV={yr['annual_kpis']['pv_production_kwh']} kWh, Food={yr['annual_kpis']['food_total_kg']} kg"
    )


if __name__ == "__main__":
    main()
