# Changelog

## [v4.2.0] - 2027-01-02
### Added
- **Advanced Solar PV Yield Engine (`simulator/solar_pv_engine.py`)** adapting `pvlib/pvlib-python` & `renewables-ninja/gsee`: Spencer extraterrestrial irradiance, Hay-Davies (1980) anisotropic sky transposition, Martin-Ruiz (2001/2013) beam & diffuse angular reflection (IAM), Faiman (2008) wind-cooled cell temperature, Huld et al. (2010) low-light/thermal c-Si efficiency, Saharan dust/pollen seasonal soiling, olive-canopy horizon shading, and NREL PVWatts v5 part-load MPPT/inverter efficiency curve (PVGIS-calibrated `~1 454 kWh/kWc/yr`, `PR ~ 76.5 %`).
- **Biophysical Organic Plant Growth & Living-Soil Engine (`simulator/organic_growth_engine.py`)** adapting `woodcrafty/PyETo`, `ajwdewit/pcse` (WOFOST/LINTUL3), and `aquacropos/aquacrop`: exact FAO-56 Penman-Monteith `ET0` at `414.6 m`, AquaCrop Method-3 Growing Degree Days (`GDD`), Beer-Lambert canopy PAR interception (`LAI`), convex root-zone stomatal water-stress (`Ks`) coupled to the `40 m³` rainwater cistern, 5-year living-soil humus/BRF organic nitrogen nutrition (`SOM %`, `NNI`), nutritional `kcal/yr`, and biogenic `CO₂e` sequestration across 6 organic guilds.
- **Bottom-Up Residential Electricity Consumption & Triphasé Load Engine (`simulator/electric_load_engine.py`)** adapting `oemof/oemof-demand` (BDEW Dynamic `H0`), `RAMP-project/RAMP`, and `bramstroker/homeassistant-powercalc`: 11-category household consumption breakdown across Linky phases `L1/L2/L3`, `12 kVA` phase-current & imbalance diagnostics, smart flexible load-shifting (`~52 %` shiftable load), and exact 300 Blue / 43 White / 22 Red EDF Tempo tariff simulation.
- **9 New Open-Source Forks & Local Clones (`19 total` in `scripts/sync_forks.sh`)**: `pvlib-python`, `gsee`, `pcse`, `aquacrop`, `PyETo`, `HAsmartirrigation`, `homeassistant-powercalc`, `RAMP`, and `oemof-demand`.
- **6 New Home Assistant Sensors (`v4.2.0`)** & **17-Hypothesis Live 3D Holo-Twin Cockpit (`web/index.html`)**.

## [v4.1.0] - 2027-01-01
### Added
- **Home Assistant `berre_digital_twin.simulate_year` action**: Run full 12-month / 4-season coupled simulations directly from Home Assistant automations.
- **Docker & Docker Compose deployment (`Dockerfile`, `docker-compose.yml`)** & **GitHub Actions CI (`scripts/test_suite.py`)**.

## [v4.0.0] - 2027-01-01
### Added
- Futuristic **HOLO-TWIN 3D WebGL Cockpit** (`web/index.html`) and coupled **4-Season Simulation Engine** (`simulator/seasonal.py`).
