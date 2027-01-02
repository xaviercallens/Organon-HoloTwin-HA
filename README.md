# Organon Holo-Twin HA v4.2 — Futuristic 3D House Digital Twin & Biophysical Autonomy Simulator

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom%20Integration-orange.svg)](https://hacs.xyz)
[![Release](https://img.shields.io/badge/Release-v4.2.0-emerald.svg)](https://github.com/xaviercallens/Organon-HoloTwin-HA/releases)

Open-source **Futuristic 3D Holographic Digital Twin (Three.js)**, **Multi-Node RC Calorific & Psychrometric Physics Engine**, **4-Season Agro-Ecology / Rainwater / Solar / Heating Simulator**, and **Native Home Assistant + ESPHome Integration** designed for Mediterranean hillside properties on 3-phase grids (EDF Tempo).

---

## Key Capabilities

1. **Futuristic Holographic 3D Cockpit (`web/index.html`)**
   - **LiDAR 3D Terraced Terrain (`restanques`)** + UV-registered site texture, X-Ray multi-floor cutaway (`R-1 Semi-Buried Cave 120 m² & Isolated Workshop 30 m²`, `RDC Villa 200 m²`, `R+1 Tower`), `12 × 6 m` swimming pool, `40 m³` rainwater cistern, `60° SW` solar array, greenhouse, and animated 3D energy/water particle streams.
   - Built-in **Architectural Blueprint Viewer** (`RDC & Pool`, `R-1 Cave & Canadian Well`, `Topographic Site Plan`).
   - **17-Parameter Live Hypotheses Laboratory** (*surface, U_bat insulation, Daikin setpoint, occupants, PV kWp, PV soiling %, telework days/wk, EV daily km, cistern m³, rainfall drought/wet factor, mulching efficiency, garden/greenhouse m², fruit/olive trees, maturity year 1–5, living-soil BRF/compost amendment*) with 1-click JSON export.

2. **Upgraded Scientific Physics Engines (`simulator/` v4.2.0)**
   - **Advanced Photovoltaic Yield Engine (`solar_pv_engine.py`, adapting `pvlib-python` & `gsee`)**: Spencer extraterrestrial radiation, Hay-Davies (1980) anisotropic POA sky transposition, Martin-Ruiz (2001/2013) beam & diffuse IAM, Faiman (2008) wind-cooled cell temperature, Huld et al. (2010) c-Si efficiency, and NREL PVWatts v5 part-load inverter curve.
   - **Biophysical Organic Plant Growth & Living-Soil Engine (`organic_growth_engine.py`, adapting `PyETo`, `pcse` WOFOST/LINTUL3 & `aquacrop`)**: Exact FAO-56 Penman-Monteith `ET0`, Method-3 Growing Degree Days (`GDD`), Beer-Lambert PAR canopy interception (`LAI`), convex AquaCrop root-zone stomatal water-stress (`Ks`), 5-year living-soil humus/BRF organic nitrogen nutrition (`SOM %`, `NNI`), nutritional `kcal/yr`, and `CO₂e` sequestration.
   - **Bottom-Up Residential Electricity Load Engine (`electric_load_engine.py`, adapting `oemof-demand` BDEW H0, `RAMP` & `homeassistant-powercalc`)**: 11-category household consumption across 3-phase Linky (`L1/L2/L3`), `12 kVA` phase-current diagnostics, smart flexible load-shifting, and 300B/43W/22R EDF Tempo tariff simulation.
   - **Electricity Production & 3-Phase Linky Algebraic Balance**: `60° SW` LiFePO4 solar array (`2 → 5 kWc`), `24 V` off-grid workshop solar array, optional `3 kWc` 3-phase micro-inverter array, and EDF Tempo tariff arbitrage.
   - **Unified 5-Tier "Electricity Cistern" (`163.9 kWh` electrical + `9.7 kWh_th` DHW)**: Daily LiFePO4 buffer (`4.5 kWh`), 24 V workshop lead-acid C20 bank (`1.26 kWh` above 50% DoD), bidirectional PHEV V2L/48V CC-CV MPPT buffer (`14.0 kWh`), strategic 60 L fuel batch reserve (`144.2 kWh` → **65+ days critical blackout autonomy**), and `200 L` DHW power-to-heat tank.
   - **Heating & Multi-Node RC Calorific Balance**: Conductive wall/glazing/ground fluxes, air renewal, passive solar window gains, inverter heat-pump COP curves, Magnus-Tetens psychrometrics ($P_{\text{sat}}, HA, T_d$), and bimodal R290 dehumidification (`+413 W` winter latent+sensible) / Canadian-well cooling (`-804 W` summer cave depression).
   - **Water Consumption & `40 m³` Gravity Rainwater Cistern**: Full household water split (DHW showers, NSF gravity drinking filtration, rainwater WC, appliances) + ET0-driven mulched drip irrigation + pool evaporation makeup across all 12 months.
   - **4-Season Food Production Simulator**: Monthly yield (`kg/month`, bio market value, `%` produce autonomy) across sun/shade vegetable gardens, bamboo pergola, greenhouse, berry terraces, orchard, olive grove, and mushroom logs (*Shiitake*, *Pleurotus*).

3. **Native Home Assistant Custom Component (`custom_components/berre_digital_twin/`) & ESPHome**
   - **HACS-ready** (`hacs.json` at repository root): exposes **39 sensors**, **6 binary alerts**, virtual controls, and both `berre_digital_twin.simulate_scenario` (24h) and `berre_digital_twin.simulate_year` (12-month) services.
   - Includes ready-to-use Home Assistant automation packages (`homeassistant/packages/`), Lovelace 3D dashboard (`homeassistant/dashboards/`), and **ESPHome Magnus-Tetens Differential Hygrostat firmware** (`homeassistant/esphome/`).

---

## Quick Start

### 1. Run the 3D Holographic Cockpit & Simulation API Locally
```bash
git clone https://github.com/xaviercallens/Organon-HoloTwin-HA.git
cd Organon-HoloTwin-HA
python3 -m simulator.server --host 0.0.0.0 --port 8765
```
Open **`http://127.0.0.1:8765`** in your browser.

### 2. Install in Home Assistant via HACS (1-Click)
1. In Home Assistant, open **HACS → Integrations → ⋮ (top right) → Custom repositories**.
2. Paste `https://github.com/xaviercallens/Organon-HoloTwin-HA` with category **Integration**, then install **Organon Holo-Twin** (`v4.0.0`) and restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Organon Holo-Twin**.

---

## Verification & Quality Gates

```bash
python3 scripts/check_public_sanitization.py
python3 scripts/test_suite.py
```

## License

Released under the [MIT License](LICENSE).
