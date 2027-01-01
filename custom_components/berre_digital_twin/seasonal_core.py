"""4-Season / 12-Month Coupled Simulation Engine for Berre-les-Alpes (06390).

Simulates across all 12 months (January..December) & 4 seasons with user-tunable hypotheses:
1. Production de nourriture (Potagers C2/C4, Restanque fruitière C3, Forêt comestible & Champignons C5,
   Verger, Serre & Oliviers C6 — in kg/month, kcal, EUR value, and % household food autonomy).
2. Réserve d'eau de pluie (Citerne 40 m³ = 40 000 L) : roof rainwater harvest vs drip irrigation (mulched),
   domestic WC rainwater use, pool evaporation makeup, summer drought stress & overflow to EPDM pond.
3. Production & Consommation d'électricité : EcoFlow 60° SW PV + Atelier 24V PV + optional C4 3 kWc 3-phase PV
   vs Heating PAC, Cooling, ECS, Vital loads, Pool filtration & Outlander PHEV routing + EDF Tempo bill.
4. Chauffage & Bilan Calorifique Saisonnier : Envelope losses, passive solar gains, Daikin COP & kWh_th/kWh_el,
   Cave/Atelier Canadian-well & HEXA Pro bimodal thermal contribution.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


MONTHS_FR = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
SEASONS_MAP = {
    "Hiver (Déc–Fév)": [11, 0, 1],
    "Printemps (Mar–Mai)": [2, 3, 4],
    "Été (Juin–Août)": [5, 6, 7],
    "Automne (Sep–Nov)": [8, 9, 10],
}

# Realistic 06390 Berre-les-Alpes / Nice Hinterland monthly climate baseline
CLIMATE_06390 = [
    # month_idx, T_mean_C, T_min_C, T_max_C, Rain_mm, Sun_hours, Irrad_60SW_kWh_kWp, Irrad_30S_kWh_kWp, ET0_mm_day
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
    """All editable user hypotheses ('on affinera avec les vraies hypothèses après')."""

    # Bâti & Chauffage
    heated_area_m2: float = 178.0
    ubat_w_m2_k: float = 0.72          # Isolation globale enveloppe (0.45 très isolé .. 1.30 ancien)
    heating_setpoint_c: float = 20.5   # Consigne hiver
    cooling_setpoint_c: float = 25.0   # Consigne été
    occupants: int = 3
    west_shutters_auto: bool = True

    # Électricité & Citernes Électriques
    ecoflow_pv_kwp: float = 2.0        # 2.0 à 5.0 kWc (60° Sud-Ouest)
    atelier_pv_kwp: float = 1.6        # 4 panneaux sol atelier 24V
    citerne_c4_pv_kwp: float = 0.0     # 0.0 ou 3.0 kWc (Chantier C4 triphasé)
    ecoflow_battery_kwh: float = 5.024 # Extensible en grappe
    ev_daily_km: float = 28.0          # Trajets quotidiens Outlander PHEV (~20 kWh/100km)

    # Eau & Citerne Pluviale 40 m3
    cistern_capacity_m3: float = 40.0
    cistern_initial_m3: float = 34.0   # Stock début janvier
    roof_catchment_m2: float = 200.0   # Surface collecte pluviale
    annual_rain_factor: float = 1.0    # 0.65 année sèche, 1.0 normale (880 mm), 1.30 humide
    mulching_drip_efficiency: float = 0.78  # Paillage 15 cm + goutte-à-goutte (réduit évapo sol)
    wc_on_rainwater: bool = True
    pool_cover_auto: bool = True

    # Potager, Verger & Agro-écologie (Chantiers C2 à C6)
    potager_m2: float = 85.0           # C2 mi-ombre (35m²) + C4 plein soleil (50m²)
    greenhouse_m2: float = 12.0        # Serre maraîchère C6 (0 à 24 m²)
    orchard_trees_count: int = 12      # Verger existant + rustiques C6
    olive_trees_count: int = 18        # Oliviers en restanques
    agro_maturity_year: int = 3        # Année 1 (démarrage), Année 2, Année 3+ (croisière)


def run_annual_4seasons_simulation(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run coupled 12-month simulation across Food, Rainwater 40m3, Electricity, and Heating."""
    hyp = TwinHypotheses()
    if overrides:
        for k, v in overrides.items():
            if hasattr(hyp, k) and v is not None:
                field_type = type(getattr(hyp, k))
                if field_type is bool:
                    setattr(hyp, k, str(v).lower() in ("1", "true", "yes", "on") if isinstance(v, str) else bool(v))
                else:
                    setattr(hyp, k, field_type(v))

    # Maturity multiplier for perennial crops (berries, orchard, mushrooms)
    mat_veg = {1: 0.75, 2: 0.92, 3: 1.0, 4: 1.05, 5: 1.10}.get(hyp.agro_maturity_year, 1.0)
    mat_perennial = {1: 0.42, 2: 0.72, 3: 1.0, 4: 1.22, 5: 1.35}.get(hyp.agro_maturity_year, 1.0)

    # Monthly harvest distribution profiles (kg per unit at maturity year 3)
    # 1. Légumes soleil C4 (per m2 of sun garden, ~3.4 kg/m2/yr: tomates, courgettes, aubergines, poivrons)
    prof_sun_veg = [0.0, 0.0, 0.0, 0.05, 0.18, 0.58, 1.05, 0.98, 0.46, 0.14, 0.0, 0.0]
    # 2. Légumes mi-ombre C2 & feuilles/hiver (per m2, ~2.6 kg/m2/yr: pois, fèves, blettes, trombetta, épinards)
    prof_shade_veg = [0.08, 0.10, 0.24, 0.38, 0.42, 0.30, 0.24, 0.24, 0.26, 0.18, 0.10, 0.08]
    # 3. Serre C6 (per m2 of greenhouse, ~4.2 kg/m2/yr: mâche/radis hiver + semis précoces printemps/automne)
    prof_greenhouse = [0.25, 0.30, 0.48, 0.55, 0.45, 0.32, 0.25, 0.25, 0.42, 0.40, 0.30, 0.23]
    # 4. Verger & Petits Fruits C3/C6 (kg per tree equivalent across seasons: cerises/abricots -> figues -> pommes/kakis)
    prof_fruits_per_tree = [0.0, 0.0, 0.0, 0.0, 0.9, 2.4, 2.8, 3.2, 3.6, 2.5, 1.6, 0.4]
    # 5. Champignons (Shiitake, Pleurote Jaune, Strophaire) & Tubercules C5 (Topinambours/Héliantis) total kg/month
    prof_mushrooms_tubers = [8.5, 7.5, 4.5, 5.0, 3.5, 1.5, 1.0, 1.5, 5.5, 9.5, 12.0, 10.5]
    # 6. Oliviers des restanques (kg olives harvested Oct-Nov -> ~16% huile d'olive)
    prof_olives_per_tree = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.8, 4.2, 0.5]

    cistern_m3 = min(hyp.cistern_capacity_m3, max(0.0, hyp.cistern_initial_m3))
    sun_garden_m2 = hyp.potager_m2 * 0.58
    shade_garden_m2 = hyp.potager_m2 * 0.42

    # Envelope overall heat loss coefficient UA (W/K) scaled by heated_area & ubat
    # Envelope surface ~ 2.35 * floor_area (walls + roof + floor + windows) + air renewal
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

    min_cistern_m3 = cistern_m3

    for m_idx, t_mean, t_min, t_max, rain_base_mm, sun_h, irr_60sw, irr_30s, et0_day in CLIMATE_06390:
        days = DAYS_IN_MONTH[m_idx]
        rain_mm = round(rain_base_mm * hyp.annual_rain_factor, 1)

        # ----------------------------------------------------------------------
        # A. EAU DE PLUIE (CITERNE 40 m3) & CONSOMMATION D'EAU MENSUELLE
        # ----------------------------------------------------------------------
        rain_harvest_m3 = (rain_mm * hyp.roof_catchment_m2 * 0.85) / 1000.0

        # Cultivated + orchard irrigation demand (modulated by mulching_drip_efficiency)
        irrigated_equiv_m2 = hyp.potager_m2 * 1.0 + hyp.greenhouse_m2 * 1.15 + hyp.orchard_trees_count * 4.5 + 120.0
        net_et_mm = max(0.0, et0_day * days * 0.72 - 0.80 * rain_mm)
        drip_factor = max(0.35, 1.25 - hyp.mulching_drip_efficiency)  # mulching 0.78 -> 0.47x raw open-soil loss
        garden_demand_m3 = (net_et_mm * irrigated_equiv_m2 * drip_factor) / 1000.0

        # Domestic water (L/day -> m3/month)
        wc_m3 = (28.0 * hyp.occupants * days) / 1000.0
        domestic_other_m3 = ((45.0 + 6.0 + 21.0) * hyp.occupants * days) / 1000.0
        # Pool evaporation (12x6m = 71.8 m2)
        pool_open_evap_mm = max(12.0, et0_day * days * 0.85)
        pool_evap_m3 = (pool_open_evap_mm * 71.8 * (0.28 if hyp.pool_cover_auto else 1.0)) / 1000.0

        desired_cistern_draw_m3 = garden_demand_m3 + (wc_m3 if hyp.wc_on_rainwater else 0.0)
        available_for_draw = cistern_m3 + rain_harvest_m3
        actual_cistern_draw_m3 = min(available_for_draw, desired_cistern_draw_m3)
        unmet_cistern_m3 = max(0.0, desired_cistern_draw_m3 - actual_cistern_draw_m3)

        raw_end_cistern = cistern_m3 + rain_harvest_m3 - actual_cistern_draw_m3
        overflow_m3 = max(0.0, raw_end_cistern - hyp.cistern_capacity_m3)
        cistern_m3 = min(hyp.cistern_capacity_m3, max(0.0, raw_end_cistern))
        min_cistern_m3 = min(min_cistern_m3, cistern_m3)

        # Mains water covers domestic_other + pool makeup + any WC/garden fallback if cistern hits 0
        mains_m3 = domestic_other_m3 + pool_evap_m3 + (0.0 if hyp.wc_on_rainwater else wc_m3) + unmet_cistern_m3
        # Water stress factor on summer crops if cistern runs empty and drought hits
        water_stress_factor = 1.0 if unmet_cistern_m3 < 0.5 else 0.72

        # ----------------------------------------------------------------------
        # B. PRODUCTION DE NOURRITURE (POTAGERS C2/C4, FRUITS C3/C6, CHAMPIGNONS C5)
        # ----------------------------------------------------------------------
        veg_sun_kg = sun_garden_m2 * prof_sun_veg[m_idx] * mat_veg * water_stress_factor
        veg_shade_kg = shade_garden_m2 * prof_shade_veg[m_idx] * mat_veg * water_stress_factor
        veg_gh_kg = hyp.greenhouse_m2 * prof_greenhouse[m_idx] * mat_veg
        fruits_kg = (hyp.orchard_trees_count * prof_fruits_per_tree[m_idx] + 5.5 * prof_sun_veg[m_idx]) * mat_perennial * water_stress_factor
        mush_tubers_kg = prof_mushrooms_tubers[m_idx] * mat_perennial
        olives_kg = hyp.olive_trees_count * prof_olives_per_tree[m_idx] * mat_perennial
        olive_oil_l = olives_kg * 0.16

        food_month_kg = veg_sun_kg + veg_shade_kg + veg_gh_kg + fruits_kg + mush_tubers_kg + olive_oil_l

        # ----------------------------------------------------------------------
        # C. CHAUFFAGE & BILAN CALORIFIQUE SAISONNIER
        # ----------------------------------------------------------------------
        # Heating degree-hours when T_mean < setpoint
        hdd_delta_k = max(0.0, hyp.heating_setpoint_c - t_mean)
        raw_heat_loss_kwh_th = (ua_total_wk * hdd_delta_k * 24.0 * days) / 1000.0 if hdd_delta_k > 0.8 else 0.0
        # Passive solar glazing gain (28 m2 net effective south/west glass * solar irradiance)
        passive_solar_kwh_th = min(
            raw_heat_loss_kwh_th * 0.52,
            26.0 * (irr_60sw * 0.42) * (0.85 if hdd_delta_k > 1.5 else 0.25),
        )
        internal_gains_kwh_th = min(raw_heat_loss_kwh_th * 0.22, (0.35 * hyp.occupants * 24.0 * days) * 0.4)
        net_heating_need_kwh_th = max(0.0, raw_heat_loss_kwh_th - passive_solar_kwh_th - internal_gains_kwh_th)

        # Cooling need in summer (modulated by automatic West shutters + Cave Canadian well)
        cdd_delta_k = max(0.0, t_max - hyp.cooling_setpoint_c)
        shutter_cool_factor = 0.42 if hyp.west_shutters_auto else 1.0
        net_cooling_need_kwh_th = (
            (ua_total_wk * 0.55 * cdd_delta_k * 9.0 * days * shutter_cool_factor) / 1000.0
            if t_mean > 20.5
            else 0.0
        )

        cop_month = max(2.2, min(4.7, 2.55 + 0.115 * t_mean))
        eer_month = 3.8
        # Include Atelier HEXA Pro seasonal thermal conditioning
        atelier_hexa_el_kwh = (0.345 * 4.0 * days * 0.65) if m_idx in (10, 11, 0, 1, 2, 6, 7) else (0.345 * 2.0 * days * 0.3)
        hvac_elec_kwh = (net_heating_need_kwh_th / cop_month) + (net_cooling_need_kwh_th / eer_month) + atelier_hexa_el_kwh

        # ----------------------------------------------------------------------
        # D. PRODUCTION & CONSOMMATION D'ÉLECTRICITÉ + FACTURE EDF TEMPO
        # ----------------------------------------------------------------------
        pv_ecoflow_kwh = hyp.ecoflow_pv_kwp * irr_60sw
        pv_atelier_kwh = hyp.atelier_pv_kwp * irr_30s * 0.82
        pv_c4_kwh = hyp.citerne_c4_pv_kwp * irr_30s
        pv_total_kwh = pv_ecoflow_kwh + pv_atelier_kwh + pv_c4_kwh

        # Non-HVAC electric loads: base household + ECS 55C + Pool filtration + Outlander PHEV daily km
        base_house_kwh = (5.8 + 0.6 * hyp.occupants) * days
        ecs_elec_kwh = ((45.0 * hyp.occupants * (55.0 - (11.0 + 0.35 * t_mean)) * 0.001162) / 1.8) * days
        pool_water_est = max(10.0, t_mean + 1.5)
        pool_filt_h = 2.5 if pool_water_est < 12 else min(13.0, pool_water_est / 2.0)
        pool_elec_kwh = 1.1 * pool_filt_h * days
        ev_elec_kwh = (hyp.ev_daily_km * 0.20) * days

        total_elec_cons_kwh = base_house_kwh + ecs_elec_kwh + pool_elec_kwh + ev_elec_kwh + hvac_elec_kwh

        # Self-consumption boosted by EcoFlow LFP battery + Outlander PHEV solar router
        storage_boost = min(0.94, 0.58 + 0.055 * hyp.ecoflow_battery_kwh + (0.08 if hyp.ev_daily_km > 10 else 0.0))
        self_consumed_kwh = min(total_elec_cons_kwh * 0.92, pv_total_kwh * storage_boost)
        grid_import_kwh = max(0.0, total_elec_cons_kwh - self_consumed_kwh)

        # Tempo seasonal tariff weighting (Red/White days concentrated Nov..Mar)
        is_tempo_winter = m_idx in (10, 11, 0, 1, 2)
        avg_tariff_no_opt = 0.268 if is_tempo_winter else 0.155
        # With EcoFlow HC->HP arbitrage on Red/White days, effective import tariff drops sharply toward HC (~0.155)
        avg_tariff_with_twin = 0.172 if is_tempo_winter else 0.146
        bill_with_twin_eur = grid_import_kwh * avg_tariff_with_twin
        bill_baseline_eur = total_elec_cons_kwh * avg_tariff_no_opt

        row = {
            "month_index": m_idx + 1,
            "month": MONTHS_FR[m_idx],
            "climate": {"temp_mean_c": t_mean, "rain_mm": rain_mm, "sun_hours": sun_h},
            "food": {
                "total_kg": round(food_month_kg, 1),
                "vegetables_sun_shade_gh_kg": round(veg_sun_kg + veg_shade_kg + veg_gh_kg, 1),
                "fruits_berries_kg": round(fruits_kg, 1),
                "mushrooms_tubers_kg": round(mush_tubers_kg, 1),
                "olive_oil_liters": round(olive_oil_l, 1),
            },
            "water": {
                "cistern_end_m3": round(cistern_m3, 2),
                "cistern_fill_pct": round(100.0 * cistern_m3 / max(1.0, hyp.cistern_capacity_m3), 1),
                "rain_harvest_m3": round(rain_harvest_m3, 2),
                "garden_irrigation_m3": round(garden_demand_m3, 2),
                "cistern_used_m3": round(actual_cistern_draw_m3, 2),
                "overflow_to_pond_m3": round(overflow_m3, 2),
                "mains_water_m3": round(mains_m3, 2),
            },
            "electricity": {
                "pv_total_kwh": round(pv_total_kwh, 1),
                "pv_ecoflow_60sw_kwh": round(pv_ecoflow_kwh, 1),
                "pv_atelier_kwh": round(pv_atelier_kwh, 1),
                "pv_citerne_c4_kwh": round(pv_c4_kwh, 1),
                "consumption_total_kwh": round(total_elec_cons_kwh, 1),
                "self_consumed_kwh": round(self_consumed_kwh, 1),
                "grid_import_kwh": round(grid_import_kwh, 1),
                "tempo_bill_eur": round(bill_with_twin_eur, 1),
                "baseline_no_twin_eur": round(bill_baseline_eur, 1),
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

        totals["food_total_kg"] += food_month_kg
        totals["food_vegetables_kg"] += veg_sun_kg + veg_shade_kg + veg_gh_kg
        totals["food_fruits_berries_kg"] += fruits_kg
        totals["food_mushrooms_tubers_kg"] += mush_tubers_kg
        totals["olive_oil_liters"] += olive_oil_l
        totals["rain_harvest_m3"] += rain_harvest_m3
        totals["cistern_used_m3"] += actual_cistern_draw_m3
        totals["cistern_overflow_m3"] += overflow_m3
        totals["mains_water_m3"] += mains_m3
        totals["pv_production_kwh"] += pv_total_kwh
        totals["elec_consumption_kwh"] += total_elec_cons_kwh
        totals["elec_self_consumed_kwh"] += self_consumed_kwh
        totals["grid_import_kwh"] += grid_import_kwh
        totals["tempo_bill_eur"] += bill_with_twin_eur
        totals["tempo_baseline_no_pv_eur"] += bill_baseline_eur
        totals["heating_thermal_kwh_th"] += net_heating_need_kwh_th
        totals["cooling_thermal_kwh_th"] += net_cooling_need_kwh_th
        totals["passive_solar_heating_kwh_th"] += passive_solar_kwh_th
        totals["hvac_electric_kwh"] += hvac_elec_kwh

    # Aggregate 4-season summary table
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

    # Recommended WHO fruit & veg intake ~ 160 kg/person/year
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

    return {
        "hypotheses": asdict(hyp),
        "annual_kpis": {
            "food_total_kg": round(totals["food_total_kg"], 1),
            "food_vegetables_kg": round(totals["food_vegetables_kg"], 1),
            "food_fruits_berries_kg": round(totals["food_fruits_berries_kg"], 1),
            "food_mushrooms_tubers_kg": round(totals["food_mushrooms_tubers_kg"], 1),
            "olive_oil_liters": round(totals["olive_oil_liters"], 1),
            "food_produce_autonomy_pct": food_autonomy_pct,
            "food_bio_market_value_eur": food_market_value_eur,
            "water_rain_harvest_m3": round(totals["rain_harvest_m3"], 1),
            "water_cistern_used_m3": round(totals["cistern_used_m3"], 1),
            "water_cistern_min_summer_m3": round(min_cistern_m3, 1),
            "water_cistern_overflow_m3": round(totals["cistern_overflow_m3"], 1),
            "water_mains_m3": round(totals["mains_water_m3"], 1),
            "water_autonomy_pct": water_autonomy_pct,
            "pv_production_kwh": round(totals["pv_production_kwh"], 0),
            "elec_consumption_kwh": round(totals["elec_consumption_kwh"], 0),
            "elec_self_consumed_kwh": round(totals["elec_self_consumed_kwh"], 0),
            "grid_import_kwh": round(totals["grid_import_kwh"], 0),
            "elec_autonomy_pct": elec_autonomy_pct,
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
