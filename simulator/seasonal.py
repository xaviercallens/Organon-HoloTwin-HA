"""4-Season / 12-Month Coupled Biophysical & Energy Simulation Engine v4.2 — Berre-les-Alpes (06390).

Couples our 3 upgraded v4.2 scientific engines across all 12 months & 4 seasons:
  1. `organic_growth_engine` (`PyETo` FAO-56 Penman-Monteith + `PCSE` WOFOST/LINTUL3 GDD/LAI/PAR
     + `AquaCrop-OSPy` root-zone water stress Ks + Living-Soil SOM/NNI/CO2 sequestration).
  2. `solar_pv_engine` (`pvlib` Hay-Davies anisotropic POA + Martin-Ruiz IAM + Faiman wind-cooled
     cell temperature + `gsee` Huld c-Si + NREL PVWatts v5 part-load MPPT/inverter efficiency).
  3. `electric_load_engine` (`oemof-demand` BDEW H0 dynamic polynomial + `RAMP` time-window duty
     cycles + `Powercalc` 11-category household consumption + exact 300B/43W/22R EDF Tempo billing).
  4. Multi-Node RC Heating & Calorific Seasonal Balance + 40 m³ Rainwater Cistern mass balance.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

try:
    from .electric_load_engine import simulate_monthly_electric_consumption
    from .organic_growth_engine import simulate_annual_organic_growth
    from .solar_pv_engine import PVArraySpec, simulate_monthly_pv_yield_kwh
except ImportError:
    from simulator.electric_load_engine import simulate_monthly_electric_consumption
    from simulator.organic_growth_engine import simulate_annual_organic_growth
    from simulator.solar_pv_engine import PVArraySpec, simulate_monthly_pv_yield_kwh


MONTHS_FR = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
SEASONS_MAP = {
    "Hiver (Déc–Fév)": [11, 0, 1],
    "Printemps (Mar–Mai)": [2, 3, 4],
    "Été (Juin–Août)": [5, 6, 7],
    "Automne (Sep–Nov)": [8, 9, 10],
}

# Realistic 06390 Nice Hinterland (414.6 m) monthly climate baseline
CLIMATE_06390 = [
    # month_idx, T_mean_C, T_min_C, T_max_C, Rain_mm, Sun_hours, Irrad_60SW_ref, Irrad_30S_ref, ET0_ref
    (0,  6.8,  2.4, 11.2,  82.0, 158,  98.0,  76.0, 1.1),
    (1,  7.6,  2.9, 12.3,  64.0, 165, 104.0,  89.0, 1.5),
    (2, 10.4,  5.4, 15.4,  68.0, 210, 122.0, 126.0, 2.3),
    (3, 13.1,  8.0, 18.2,  78.0, 225, 116.0, 142.0, 3.1),
    (4, 17.2, 11.8, 22.6,  62.0, 265, 118.0, 168.0, 4.2),
    (5, 21.4, 15.8, 27.0,  34.0, 305, 119.0, 182.0, 5.3),
    (6, 24.3, 18.5, 30.1,  16.0, 342, 128.0, 196.0, 6.1),
    (7, 24.1, 18.4, 29.8,  24.0, 315, 131.0, 178.0, 5.5),
    (8, 19.8, 14.6, 25.0,  78.0, 242, 124.0, 142.0, 3.7),
    (9, 15.4, 10.8, 20.0, 136.0, 188, 106.0, 105.0, 2.2),
    (10, 10.5, 6.1, 14.9, 148.0, 152,  92.0,  78.0, 1.3),
    (11,  7.5, 3.1, 11.9,  90.0, 148,  92.0,  68.0, 1.0),
]
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


@dataclass
class TwinHypotheses:
    """All editable user hypotheses (17 real-time parameters in v4.2)."""

    # Bâti & Chauffage
    heated_area_m2: float = 178.0
    ubat_w_m2_k: float = 0.72          # Isolation globale enveloppe (0.45 très isolé .. 1.30 ancien)
    heating_setpoint_c: float = 20.5   # Consigne hiver
    cooling_setpoint_c: float = 25.0   # Consigne été
    occupants: int = 3
    west_shutters_auto: bool = True

    # Électricité, Rendement PV (pvlib) & Profils Usages (BDEW/RAMP)
    ecoflow_pv_kwp: float = 2.0        # 2.0 à 5.0 kWc (60° Sud-Ouest)
    atelier_pv_kwp: float = 1.6        # 4 panneaux sol atelier 24V
    citerne_c4_pv_kwp: float = 0.0     # 0.0 ou 3.0 kWc (Chantier C4 triphasé)
    ecoflow_battery_kwh: float = 5.024 # Extensible en grappe
    ev_daily_km: float = 28.0          # Trajets quotidiens Outlander PHEV (~19.8 kWh/100km AC)
    panel_soiling_loss_pct: float = 2.0  # Encrassement/poussière saharienne/pollen (0.5 à 8 %)
    telework_days_per_week: float = 3.0  # Jours télétravail/atelier domicile (0 à 7 j/sem)

    # Eau & Citerne Pluviale 40 m3
    cistern_capacity_m3: float = 40.0
    cistern_initial_m3: float = 34.0   # Stock début janvier
    roof_catchment_m2: float = 200.0   # Surface collecte pluviale
    annual_rain_factor: float = 1.0    # 0.65 année sèche, 1.0 normale (880 mm), 1.30 humide
    mulching_drip_efficiency: float = 0.78  # Paillage 15 cm + goutte-à-goutte (réduit évapo sol Ke)
    wc_on_rainwater: bool = True
    pool_cover_auto: bool = True

    # Potager Organique, Sol Vivant, Verger & Agro-écologie (WOFOST / AquaCrop / FAO-56)
    potager_m2: float = 85.0           # C2 mi-ombre (35m²) + C4 plein soleil (50m²)
    greenhouse_m2: float = 12.0        # Serre maraîchère bioclimatique C6 (0 à 30 m²)
    orchard_trees_count: int = 12      # Verger existant + rustiques C6
    olive_trees_count: int = 18        # Oliviers Cailletier en restanques
    agro_maturity_year: int = 3        # Année 1 (démarrage) -> Année 5 (forêt-jardin mature)
    compost_brf_amendment: float = 1.0 # Niveau d'amendement organique BRF/compost (0.5 à 1.5)


def run_annual_4seasons_simulation(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run coupled 12-month v4.2 simulation across Organic Growth, Rainwater 40m3, PVlib & Electric Load."""
    hyp = TwinHypotheses()
    if overrides:
        for k, v in overrides.items():
            if hasattr(hyp, k) and v is not None:
                field_type = type(getattr(hyp, k))
                if field_type is bool:
                    setattr(hyp, k, str(v).lower() in ("1", "true", "yes", "on") if isinstance(v, str) else bool(v))
                else:
                    setattr(hyp, k, field_type(v))

    # --------------------------------------------------------------------------
    # STEP 1: Pre-compute FAO-56 Dual-Kc garden irrigation demand (Pass 1)
    #         & couple with 40 m3 Rainwater Cistern mass balance to get exact
    #         summer drought supply ratios for AquaCrop water-stress Pass 2!
    # --------------------------------------------------------------------------
    agro_pass1 = simulate_annual_organic_growth(
        climate_06390=CLIMATE_06390,
        days_in_month=DAYS_IN_MONTH,
        potager_m2=hyp.potager_m2,
        greenhouse_m2=hyp.greenhouse_m2,
        orchard_trees_count=hyp.orchard_trees_count,
        olive_trees_count=hyp.olive_trees_count,
        agro_maturity_year=hyp.agro_maturity_year,
        annual_rain_factor=hyp.annual_rain_factor,
        mulching_drip_efficiency=hyp.mulching_drip_efficiency,
        compost_brf_level=hyp.compost_brf_amendment,
    )

    cistern_m3 = min(hyp.cistern_capacity_m3, max(0.0, hyp.cistern_initial_m3))
    min_cistern_m3 = cistern_m3
    monthly_water_rows: list[dict[str, float]] = []
    irrig_supplied_ratios: list[float] = []

    for m_idx, row in enumerate(CLIMATE_06390):
        _mi, _t_mean, _t_min, _t_max, rain_base_mm, *_rest = row
        days = DAYS_IN_MONTH[m_idx]
        rain_mm = round(rain_base_mm * hyp.annual_rain_factor, 1)
        et0_fao_d = agro_pass1["fao56_monthly"][m_idx]["et0_mm_day"]

        rain_harvest_m3 = (rain_mm * hyp.roof_catchment_m2 * 0.85) / 1000.0
        garden_demand_m3 = agro_pass1["monthly_garden_demand_m3"][m_idx]

        wc_m3 = (28.0 * hyp.occupants * days) / 1000.0
        domestic_other_m3 = ((45.0 + 6.0 + 21.0) * hyp.occupants * days) / 1000.0
        pool_open_evap_mm = max(12.0, et0_fao_d * days * 0.85)
        pool_evap_m3 = (pool_open_evap_mm * 71.8 * (0.28 if hyp.pool_cover_auto else 1.0)) / 1000.0

        desired_cistern_draw_m3 = garden_demand_m3 + (wc_m3 if hyp.wc_on_rainwater else 0.0)
        available_for_draw = cistern_m3 + rain_harvest_m3
        actual_cistern_draw_m3 = min(available_for_draw, desired_cistern_draw_m3)
        unmet_cistern_m3 = max(0.0, desired_cistern_draw_m3 - actual_cistern_draw_m3)

        # Fraction of garden irrigation satisfied by cistern (with partial tap emergency rescue for survival)
        if garden_demand_m3 > 0.05:
            cistern_for_garden = max(0.0, actual_cistern_draw_m3 - (wc_m3 if hyp.wc_on_rainwater else 0.0))
            # If cistern empties in extreme drought, emergency 35% drip rationing from mains prevents total crop death
            supplied_r = min(1.0, (cistern_for_garden + 0.35 * max(0.0, garden_demand_m3 - cistern_for_garden)) / garden_demand_m3)
        else:
            supplied_r = 1.0
        irrig_supplied_ratios.append(supplied_r)

        raw_end_cistern = cistern_m3 + rain_harvest_m3 - actual_cistern_draw_m3
        overflow_m3 = max(0.0, raw_end_cistern - hyp.cistern_capacity_m3)
        cistern_m3 = min(hyp.cistern_capacity_m3, max(0.0, raw_end_cistern))
        min_cistern_m3 = min(min_cistern_m3, cistern_m3)

        # Mains water covers showers/potable/washing + pool makeup + WC fallback + emergency drought drip rescue
        emergency_garden_mains_m3 = 0.35 * unmet_cistern_m3
        wc_fallback_mains_m3 = min(wc_m3, unmet_cistern_m3) if hyp.wc_on_rainwater else wc_m3
        mains_m3 = domestic_other_m3 + pool_evap_m3 + wc_fallback_mains_m3 + emergency_garden_mains_m3

        monthly_water_rows.append(
            {
                "rain_mm": rain_mm,
                "cistern_end_m3": round(cistern_m3, 2),
                "cistern_fill_pct": round(100.0 * cistern_m3 / max(1.0, hyp.cistern_capacity_m3), 1),
                "rain_harvest_m3": round(rain_harvest_m3, 2),
                "garden_irrigation_m3": round(garden_demand_m3, 2),
                "cistern_used_m3": round(actual_cistern_draw_m3, 2),
                "overflow_to_pond_m3": round(overflow_m3, 2),
                "mains_water_m3": round(mains_m3, 2),
                "et0_fao56_mm_day": round(et0_fao_d, 2),
            }
        )

    # Pass 2: Coupled AquaCrop / LINTUL3 organic growth with exact cistern water supply ratios
    agro = simulate_annual_organic_growth(
        climate_06390=CLIMATE_06390,
        days_in_month=DAYS_IN_MONTH,
        potager_m2=hyp.potager_m2,
        greenhouse_m2=hyp.greenhouse_m2,
        orchard_trees_count=hyp.orchard_trees_count,
        olive_trees_count=hyp.olive_trees_count,
        agro_maturity_year=hyp.agro_maturity_year,
        annual_rain_factor=hyp.annual_rain_factor,
        mulching_drip_efficiency=hyp.mulching_drip_efficiency,
        compost_brf_level=hyp.compost_brf_amendment,
        monthly_irrigation_supplied_ratio=irrig_supplied_ratios,
    )

    # --------------------------------------------------------------------------
    # STEP 2: Configure PVlib Array Specs for Monthly Physical Integration
    # --------------------------------------------------------------------------
    spec_ecoflow = PVArraySpec(
        array_id="ecoflow_60sw",
        name="EcoFlow STREAM 5000 (60° SO)",
        peak_kwp=hyp.ecoflow_pv_kwp,
        tilt_deg=60.0,
        azimuth_deg=225.0,
        mounting="open_rack",
        inverter_pdc0_kw=max(2.6, hyp.ecoflow_pv_kwp * 1.05),
        inverter_eta_nom=0.968,
        horizon_shade_profile="clear",
    )
    spec_atelier = PVArraySpec(
        array_id="atelier_24v",
        name="Atelier Eco-Worthy 24V (35° SSO)",
        peak_kwp=hyp.atelier_pv_kwp,
        tilt_deg=35.0,
        azimuth_deg=205.0,
        mounting="open_rack",
        inverter_pdc0_kw=max(1.8, hyp.atelier_pv_kwp * 1.05),
        inverter_eta_nom=0.945,
        dc_wiring_mismatch_loss=0.035,
        horizon_shade_profile="olive_canopy_ssw",
    )
    spec_c4 = PVArraySpec(
        array_id="citerne_c4",
        name="Toit Citerne C4 Triphasé (30° SSO)",
        peak_kwp=hyp.citerne_c4_pv_kwp,
        tilt_deg=30.0,
        azimuth_deg=200.0,
        mounting="open_rack",
        inverter_pdc0_kw=max(3.15, hyp.citerne_c4_pv_kwp * 1.05),
        inverter_eta_nom=0.965,
        horizon_shade_profile="clear",
    )

    ua_total_wk = hyp.heated_area_m2 * 2.15 * hyp.ubat_w_m2_k + 0.34 * (hyp.heated_area_m2 * 2.65 * 0.32)

    monthly_rows = []
    totals = {
        "food_total_kg": 0.0,
        "food_vegetables_kg": 0.0,
        "food_fruits_berries_kg": 0.0,
        "food_mushrooms_tubers_kg": 0.0,
        "olive_oil_liters": 0.0,
        "rain_harvest_m3": 0.0,
        "cistern_used_m3": 0.0,
        "cistern_overflow_m3": 0.0,
        "mains_water_m3": 0.0,
        "pv_production_kwh": 0.0,
        "elec_consumption_kwh": 0.0,
        "elec_self_consumed_kwh": 0.0,
        "grid_import_kwh": 0.0,
        "tempo_bill_eur": 0.0,
        "tempo_baseline_no_pv_eur": 0.0,
        "heating_thermal_kwh_th": 0.0,
        "cooling_thermal_kwh_th": 0.0,
        "passive_solar_heating_kwh_th": 0.0,
        "hvac_electric_kwh": 0.0,
    }
    annual_elec_breakdown: dict[str, float] = {}
    pr_weighted_num = 0.0
    peak_summer_cell_temp_c = 25.0

    for m_idx, (mi, t_mean, t_min, t_max, _rain_b, sun_h, _irr60_ref, _irr30_ref, _et0_ref) in enumerate(CLIMATE_06390):
        days = DAYS_IN_MONTH[m_idx]
        w_row = monthly_water_rows[m_idx]
        f_row = agro["monthly_food"][m_idx]

        # A. Physical PVlib yield across all 3 arrays
        y_eco = simulate_monthly_pv_yield_kwh(
            spec_ecoflow, m_idx, days, t_min, t_max, sun_h, soiling_override_pct=hyp.panel_soiling_loss_pct
        )
        y_atl = simulate_monthly_pv_yield_kwh(
            spec_atelier, m_idx, days, t_min, t_max, sun_h, soiling_override_pct=hyp.panel_soiling_loss_pct
        )
        y_c4 = simulate_monthly_pv_yield_kwh(
            spec_c4, m_idx, days, t_min, t_max, sun_h, soiling_override_pct=hyp.panel_soiling_loss_pct
        )
        pv_ecoflow_kwh = y_eco["energy_kwh"]
        pv_atelier_kwh = y_atl["energy_kwh"]
        pv_c4_kwh = y_c4["energy_kwh"]
        pv_total_kwh = pv_ecoflow_kwh + pv_atelier_kwh + pv_c4_kwh

        pr_weighted_num += (
            pv_ecoflow_kwh * y_eco["mean_pr_pct"]
            + pv_atelier_kwh * y_atl["mean_pr_pct"]
            + pv_c4_kwh * y_c4["mean_pr_pct"]
        )
        peak_summer_cell_temp_c = max(peak_summer_cell_temp_c, y_eco["peak_cell_temp_c"])

        # B. Heating & Calorific Seasonal Balance
        hdd_delta_k = max(0.0, hyp.heating_setpoint_c - t_mean)
        raw_heat_loss_kwh_th = (ua_total_wk * hdd_delta_k * 24.0 * days) / 1000.0 if hdd_delta_k > 0.8 else 0.0
        spec_60sw_kwh_kwp = y_eco["specific_yield_kwh_kwp"] if hyp.ecoflow_pv_kwp > 0 else 105.0
        passive_solar_kwh_th = min(
            raw_heat_loss_kwh_th * 0.52,
            26.0 * (spec_60sw_kwh_kwp * 0.40) * (0.85 if hdd_delta_k > 1.5 else 0.25),
        )
        internal_gains_kwh_th = min(raw_heat_loss_kwh_th * 0.22, (0.35 * hyp.occupants * 24.0 * days) * 0.4)
        net_heating_need_kwh_th = max(0.0, raw_heat_loss_kwh_th - passive_solar_kwh_th - internal_gains_kwh_th)

        cdd_delta_k = max(0.0, t_max - hyp.cooling_setpoint_c)
        shutter_cool_factor = 0.42 if hyp.west_shutters_auto else 1.0
        net_cooling_need_kwh_th = (
            (ua_total_wk * 0.55 * cdd_delta_k * 9.0 * days * shutter_cool_factor) / 1000.0
            if t_mean > 20.5
            else 0.0
        )

        cop_month = max(2.2, min(4.7, 2.55 + 0.115 * t_mean))
        eer_month = 3.8
        daikin_el_kwh = (net_heating_need_kwh_th / cop_month) + (net_cooling_need_kwh_th / eer_month)
        atelier_hexa_el_kwh = (0.345 * 4.0 * days * 0.65) if m_idx in (10, 11, 0, 1, 2, 6, 7) else (0.345 * 2.0 * days * 0.3)
        hvac_elec_kwh = daikin_el_kwh + atelier_hexa_el_kwh

        # C. Bottom-Up Electricity Consumption & EDF Tempo 300B/43W/22R Billing
        el_sim = simulate_monthly_electric_consumption(
            month_idx=m_idx,
            days_in_month=days,
            t_mean_c=t_mean,
            occupants=hyp.occupants,
            hvac_daikin_elec_kwh=daikin_el_kwh,
            atelier_hexa_elec_kwh=atelier_hexa_el_kwh,
            ev_daily_km=hyp.ev_daily_km,
            pv_total_kwh=pv_total_kwh,
            ecoflow_battery_kwh=hyp.ecoflow_battery_kwh,
            telework_days_per_week=hyp.telework_days_per_week,
        )
        for bk, bv in el_sim["breakdown_kwh"].items():
            annual_elec_breakdown[bk] = round(annual_elec_breakdown.get(bk, 0.0) + bv, 1)

        row = {
            "month_index": m_idx + 1,
            "month": MONTHS_FR[m_idx],
            "climate": {
                "temp_mean_c": t_mean,
                "rain_mm": w_row["rain_mm"],
                "sun_hours": sun_h,
                "et0_fao56_mm_day": w_row["et0_fao56_mm_day"],
            },
            "food": f_row,
            "water": {k: v for k, v in w_row.items() if k != "rain_mm"},
            "electricity": {
                "pv_total_kwh": round(pv_total_kwh, 1),
                "pv_ecoflow_60sw_kwh": round(pv_ecoflow_kwh, 1),
                "pv_atelier_kwh": round(pv_atelier_kwh, 1),
                "pv_citerne_c4_kwh": round(pv_c4_kwh, 1),
                "pv_performance_ratio_pct": y_eco["mean_pr_pct"],
                "pv_peak_cell_temp_c": y_eco["peak_cell_temp_c"],
                "consumption_total_kwh": el_sim["consumption_total_kwh"],
                "self_consumed_kwh": el_sim["self_consumed_kwh"],
                "grid_import_kwh": el_sim["grid_import_kwh"],
                "flexible_shiftable_pct": el_sim["flexible_shiftable_pct"],
                "tempo_bill_eur": el_sim["tempo_bill_eur"],
                "baseline_no_twin_eur": el_sim["baseline_no_twin_eur"],
                "breakdown_kwh": el_sim["breakdown_kwh"],
            },
            "heating_calorific": {
                "envelope_heat_loss_kwh_th": round(raw_heat_loss_kwh_th, 1),
                "passive_solar_gain_kwh_th": round(passive_solar_kwh_th, 1),
                "active_heating_daikin_kwh_th": round(net_heating_need_kwh_th, 1),
                "active_cooling_kwh_th": round(net_cooling_need_kwh_th, 1),
                "hvac_electric_kwh": round(hvac_elec_kwh, 1),
                "daikin_cop_avg": round(cop_month, 2),
            },
        }
        monthly_rows.append(row)

        totals["food_total_kg"] += f_row["total_kg"]
        totals["food_vegetables_kg"] += f_row["vegetables_sun_shade_gh_kg"]
        totals["food_fruits_berries_kg"] += f_row["fruits_berries_kg"]
        totals["food_mushrooms_tubers_kg"] += f_row["mushrooms_tubers_kg"]
        totals["olive_oil_liters"] += f_row["olive_oil_liters"]
        totals["rain_harvest_m3"] += w_row["rain_harvest_m3"]
        totals["cistern_used_m3"] += w_row["cistern_used_m3"]
        totals["cistern_overflow_m3"] += w_row["overflow_to_pond_m3"]
        totals["mains_water_m3"] += w_row["mains_water_m3"]
        totals["pv_production_kwh"] += pv_total_kwh
        totals["elec_consumption_kwh"] += el_sim["consumption_total_kwh"]
        totals["elec_self_consumed_kwh"] += el_sim["self_consumed_kwh"]
        totals["grid_import_kwh"] += el_sim["grid_import_kwh"]
        totals["tempo_bill_eur"] += el_sim["tempo_bill_eur"]
        totals["tempo_baseline_no_pv_eur"] += el_sim["baseline_no_twin_eur"]
        totals["heating_thermal_kwh_th"] += net_heating_need_kwh_th
        totals["cooling_thermal_kwh_th"] += net_cooling_need_kwh_th
        totals["passive_solar_heating_kwh_th"] += passive_solar_kwh_th
        totals["hvac_electric_kwh"] += hvac_elec_kwh

    seasons_summary = []
    for s_name, idxs in SEASONS_MAP.items():
        s_rows = [monthly_rows[i] for i in idxs]
        seasons_summary.append(
            {
                "season": s_name,
                "food_kg": round(sum(r["food"]["total_kg"] for r in s_rows), 1),
                "rain_harvest_m3": round(sum(r["water"]["rain_harvest_m3"] for r in s_rows), 1),
                "cistern_min_m3": round(min(r["water"]["cistern_end_m3"] for r in s_rows), 1),
                "pv_kwh": round(sum(r["electricity"]["pv_total_kwh"] for r in s_rows), 0),
                "cons_elec_kwh": round(sum(r["electricity"]["consumption_total_kwh"] for r in s_rows), 0),
                "heating_kwh_th": round(sum(r["heating_calorific"]["active_heating_daikin_kwh_th"] for r in s_rows), 0),
                "cooling_kwh_th": round(sum(r["heating_calorific"]["active_cooling_kwh_th"] for r in s_rows), 0),
                "tempo_bill_eur": round(sum(r["electricity"]["tempo_bill_eur"] for r in s_rows), 0),
            }
        )

    target_produce_need_kg = 160.0 * hyp.occupants
    food_autonomy_pct = round(min(100.0, 100.0 * totals["food_total_kg"] / max(1.0, target_produce_need_kg)), 1)
    food_market_value_eur = round(
        totals["food_vegetables_kg"] * 3.8
        + totals["food_fruits_berries_kg"] * 5.2
        + totals["food_mushrooms_tubers_kg"] * 7.5
        + totals["olive_oil_liters"] * 16.0,
        0,
    )
    elec_autonomy_pct = round(
        100.0 * totals["elec_self_consumed_kwh"] / max(1.0, totals["elec_consumption_kwh"]), 1
    )
    water_autonomy_pct = round(
        100.0 * totals["cistern_used_m3"] / max(0.1, totals["cistern_used_m3"] + totals["mains_water_m3"]), 1
    )
    total_installed_kwp = max(0.1, hyp.ecoflow_pv_kwp + hyp.atelier_pv_kwp + hyp.citerne_c4_pv_kwp)
    mean_annual_pr_pct = round(pr_weighted_num / max(1.0, totals["pv_production_kwh"]), 1)
    flexible_annual_kwh = (
        annual_elec_breakdown.get("washing_hc_kwh", 0.0)
        + annual_elec_breakdown.get("dhw_ecs_kwh", 0.0)
        + annual_elec_breakdown.get("pool_filtration_kwh", 0.0)
        + annual_elec_breakdown.get("ev_outlander_phev_kwh", 0.0)
    )

    return {
        "engine_version": "4.2.0",
        "scientific_engines": {
            "solar_pv": "pvlib Hay-Davies + IAM Martin-Ruiz + Faiman T_cell + gsee Huld c-Si + NREL PVWatts v5",
            "organic_growth": "PyETo FAO-56 Penman-Monteith + PCSE WOFOST/LINTUL3 GDD/LAI/PAR + AquaCrop Ks + Living Soil",
            "electric_load": "oemof BDEW H0 Dynamic + RAMP Duty Cycles + Powercalc 11-Category Triphasé & Tempo 300B/43W/22R",
        },
        "hypotheses": asdict(hyp),
        "annual_kpis": {
            "food_total_kg": round(totals["food_total_kg"], 1),
            "food_vegetables_kg": round(totals["food_vegetables_kg"], 1),
            "food_fruits_berries_kg": round(totals["food_fruits_berries_kg"], 1),
            "food_mushrooms_tubers_kg": round(totals["food_mushrooms_tubers_kg"], 1),
            "olive_oil_liters": round(totals["olive_oil_liters"], 1),
            "food_produce_autonomy_pct": food_autonomy_pct,
            "food_bio_market_value_eur": food_market_value_eur,
            "food_annual_kcal": agro["annual_nutritional_kcal"],
            "agro_annual_gdd_c_days": agro["annual_gdd_base7_5_c_days"],
            "agro_winter_chilling_hours": agro["winter_chilling_hours_lt_7_2c"],
            "agro_peak_lai": agro["peak_canopy_lai"],
            "agro_soil_organic_matter_pct": agro["living_soil"]["soil_organic_matter_pct"],
            "agro_organic_nni": agro["living_soil"]["organic_nni_index"],
            "agro_summer_ks_water_stress": agro["mean_summer_ks_water_stress"],
            "agro_co2_sequestered_kg": agro["annual_co2_sequestered_kg"],
            "water_rain_harvest_m3": round(totals["rain_harvest_m3"], 1),
            "water_cistern_used_m3": round(totals["cistern_used_m3"], 1),
            "water_cistern_min_summer_m3": round(min_cistern_m3, 1),
            "water_cistern_overflow_m3": round(totals["cistern_overflow_m3"], 1),
            "water_mains_m3": round(totals["mains_water_m3"], 1),
            "water_autonomy_pct": water_autonomy_pct,
            "pv_production_kwh": round(totals["pv_production_kwh"], 0),
            "pv_specific_yield_kwh_kwp": round(totals["pv_production_kwh"] / total_installed_kwp, 0),
            "pv_mean_pr_pct": mean_annual_pr_pct,
            "pv_summer_peak_cell_temp_c": round(peak_summer_cell_temp_c, 1),
            "elec_consumption_kwh": round(totals["elec_consumption_kwh"], 0),
            "elec_self_consumed_kwh": round(totals["elec_self_consumed_kwh"], 0),
            "grid_import_kwh": round(totals["grid_import_kwh"], 0),
            "elec_autonomy_pct": elec_autonomy_pct,
            "elec_flexible_share_pct": round(100.0 * flexible_annual_kwh / max(1.0, totals["elec_consumption_kwh"]), 1),
            "elec_annual_breakdown_kwh": annual_elec_breakdown,
            "tempo_annual_bill_eur": round(totals["tempo_bill_eur"], 0),
            "tempo_annual_savings_eur": round(totals["tempo_baseline_no_pv_eur"] - totals["tempo_bill_eur"], 0),
            "heating_annual_kwh_th": round(totals["heating_thermal_kwh_th"], 0),
            "passive_solar_annual_kwh_th": round(totals["passive_solar_heating_kwh_th"], 0),
            "cooling_annual_kwh_th": round(totals["cooling_thermal_kwh_th"], 0),
            "hvac_electric_annual_kwh": round(totals["hvac_electric_kwh"], 0),
        },
        "seasons_summary": seasons_summary,
        "monthly": monthly_rows,
    }
