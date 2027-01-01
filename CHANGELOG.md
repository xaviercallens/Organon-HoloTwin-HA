# Changelog

## [v4.1.0] - 2027-01-01
### Added
- **Home Assistant `berre_digital_twin.simulate_year` action**: Run full 12-month / 4-season coupled simulations (vegetable garden & orchard harvest, 40 m³ rainwater cistern balance, 3-phase solar production & EDF Tempo bill, RC calorific heating/cooling) with custom hypotheses directly from Home Assistant automations.
- **Docker & Docker Compose deployment (`Dockerfile`, `docker-compose.yml`)**: 1-command containerized deployment of the 3D Holo-Twin server alongside Home Assistant.
- **Unified CI & Automated Test Suite (`scripts/test_suite.py`, `.github/workflows/ci.yml`)**.

## [v4.0.0] - 2027-01-01
### Added
- Futuristic **HOLO-TWIN 3D WebGL Cockpit** (`web/index.html`) with LiDAR terraced terrain, X-Ray multi-floor cutaway (`R-1 / RDC / R+1`), architectural blueprint viewer, animated 3D energy/water flow particles, and 14-parameter live Hypotheses Laboratory.
- Coupled **4-Season / 12-Month Simulation Engine** (`simulator/seasonal.py`).

## [v3.0.0] - 2027-01-01
### Added
- 3-Phase Linky algebraic phase balance, 5-tier **Electricity Cistern (`163.9 kWh` + `9.7 kWh_th` DHW)**, multi-node RC calorific balance, and full household + `40 m³` rainwater cistern water model.
