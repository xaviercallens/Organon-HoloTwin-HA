"""Bottom-Up Residential Electricity Consumption, Triphasé & EDF Tempo Load Engine v4.2.

Reuses and couples load-estimation methodologies from our forked open-source
repositories in `external_repos/`:
  1. `oemof/oemof-demand` (MIT, fork `xaviercallens/oemof-demand`):
     - Exact BDEW Dynamic `H0` 4th-order seasonal polynomial `dynamisation_function`
       (`elec_slp.py`: `Ft = -3.916649e-10*t^4 + 3.2e-7*t^3 - 7.02e-5*t^2 + 0.0021*t + 1.24`).
  2. `RAMP-project/RAMP` (EUPL-1.2, fork `xaviercallens/RAMP`):
     - Time-window appliance duty-cycle synthesis (ambient-sensitive refrigerator/freezer
       compressor duty cycles, meal-window cooking peaks, crepuscular lighting, telework).
  3. `bramstroker/homeassistant-powercalc` (MIT, fork `xaviercallens/homeassistant-powercalc`)
     & `davidusb-geek/emhass` / `jmcollin78/solar_optimizer`:
     - Virtual per-appliance standby + active power breakdown across the 3 Enedis Linky
       phases (L1, L2, L3), breaker current margin (12 kVA = 20 A/phase), and smart load-shifting
       away from EDF Tempo RED Peak Hours (0,7295 €/kWh) into Off-Peak HC or solar surplus.

Zero external runtime dependencies (pure Python `math`).
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any


# Official EDF Tempo tariff structure (EUR/kWh TTC reference) & annual day distribution (365 days)
TEMPO_TARIFFS_EUR_KWH: dict[str, dict[str, float]] = {
    "BLUE": {"hp": 0.1654, "hc": 0.1325},
    "WHITE": {"hp": 0.1921, "hc": 0.1536},
    "RED": {"hp": 0.7295, "hc": 0.1615},
}

# Monthly distribution of EDF Tempo Blue (300), White (43), and Red (22) days across Jan..Dec
TEMPO_MONTHLY_DAYS: tuple[tuple[int, int, int], ...] = (
    (15, 9, 7),   # Jan (31): 7 Red, 9 White, 15 Blue
    (15, 8, 5),   # Feb (28): 5 Red, 8 White, 15 Blue
    (22, 7, 2),   # Mar (31): 2 Red, 7 White, 22 Blue
    (27, 3, 0),   # Apr (30): 0 Red, 3 White, 27 Blue
    (29, 2, 0),   # May (31): 0 Red, 2 White, 29 Blue
    (30, 0, 0),   # Jun (30): 0 Red, 0 White, 30 Blue
    (31, 0, 0),   # Jul (31): 0 Red, 0 White, 31 Blue
    (31, 0, 0),   # Aug (31): 0 Red, 0 White, 31 Blue
    (30, 0, 0),   # Sep (30): 0 Red, 0 White, 30 Blue
    (29, 2, 0),   # Oct (31): 0 Red, 2 White, 29 Blue
    (21, 6, 3),   # Nov (30): 3 Red, 6 White, 21 Blue
    (20, 6, 5),   # Dec (31): 5 Red, 6 White, 20 Blue
)


def bdew_h0_dynamisation_factor(doy: int | float) -> float:
    """Exact BDEW dynamic H0 seasonal polynomial from `oemof.demand.bdew.elec_slp.dynamisation_function`."""
    t = max(1.0, min(366.0, float(doy)))
    ft = (
        -3.916649251e-10 * (t ** 4)
        + 3.2e-7 * (t ** 3)
        - 7.02e-5 * (t ** 2)
        + 0.0021 * t
        + 1.24
    )
    return round(max(0.70, min(1.35, ft)), 4)


def evaluate_instant_appliance_loads(
    timestamp: dt.datetime,
    occupants: int,
    outdoor_temp_c: float,
    outdoor_humidity_pct: float,
    cave_temp_c: float,
    solar_elevation_deg: float,
    hvac_daikin_elec_kw: float,
    ecs_heating_elec_w: float,
    pool_filtration_hours: float,
    ev_router_power_w: float,
    atelier_24v_dc_w: float,
    tempo_color: str = "BLUE",
    smart_tempo_sobriety: bool = True,
    telework_days_per_week: float = 3.0,
    subscribed_kva: int = 12,
) -> dict[str, Any]:
    """Compute bottom-up appliance electrical load breakdown (W) & 3-phase Linky currents.

    Combines Powercalc virtual standby/active profiles, RAMP time-window duty cycles,
    and BDEW H0 seasonal dynamisation.
    """
    occ = max(1, int(occupants))
    doy = timestamp.timetuple().tm_yday
    hour_f = timestamp.hour + timestamp.minute / 60.0
    is_weekend = timestamp.weekday() >= 5
    is_hc = timestamp.hour >= 22 or timestamp.hour < 6
    tempo_u = tempo_color.upper()
    is_red_hp = (tempo_u == "RED") and (not is_hc)
    bdew_ft = bdew_h0_dynamisation_factor(doy)

    # ------------------------------------------------------------------
    # PHASE L1: Vital Base, Cold Chain, Network/HA, LED Lighting & Telework
    # ------------------------------------------------------------------
    # 1. Cold appliances (Kitchen A++ Fridge-Freezer + R-1 Cave Chest Freezer) — RAMP compressor duty cycle
    kitchen_amb_est = 20.5 if outdoor_temp_c < 20.0 else min(26.5, 20.5 + 0.35 * (outdoor_temp_c - 20.0))
    cold_appliances_w = round(
        48.0 * (1.0 + 0.025 * max(0.0, kitchen_amb_est - 19.0))
        + 38.0 * (1.0 + 0.022 * max(0.0, cave_temp_c - 13.0)),
        1,
    )

    # 2. Always-on IT, Fiber ONT/Router, Home Assistant NUC, ESPHome nodes, VMC Hygro B (Powercalc standby map)
    it_network_vmc_w = round(68.0 + 34.0 + 4.5 * occ, 1)

    # 3. Rainwater 40m3 booster pump + UV sterilizer (active during morning & evening water draws)
    in_water_peak = (6.5 <= hour_f <= 9.0) or (18.5 <= hour_f <= 22.0)
    rainwater_booster_w = round((42.0 + 10.0 * occ) if in_water_peak else 6.0, 1)

    # 4. Crepuscular LED lighting (physically gated by solar elevation < 6° & waking hours, scaled by BDEW Ft)
    is_dark = solar_elevation_deg < 6.0
    if is_dark and (6.25 <= hour_f <= 8.75):
        raw_light_w = (45.0 + 22.0 * occ) * bdew_ft
    elif is_dark and (17.0 <= hour_f <= 23.25):
        raw_light_w = (65.0 + 28.0 * occ) * bdew_ft
    elif is_dark:
        raw_light_w = 14.0  # Exterior balisage / veilleuses nocturnes
    else:
        raw_light_w = 8.0
    led_lighting_w = round(raw_light_w * (0.78 if (is_red_hp and smart_tempo_sobriety) else 1.0), 1)

    # 5. Telework workstations & evening living-room multimedia
    tw_prob = 0.25 if is_weekend else min(1.0, max(0.0, telework_days_per_week / 5.0))
    if 8.75 <= hour_f < 18.25:
        telework_multimedia_w = round(145.0 * tw_prob + 18.0, 1)
    elif 19.25 <= hour_f < 23.0:
        telework_multimedia_w = round(95.0 + 16.0 * occ, 1)
    else:
        telework_multimedia_w = 16.0

    # ------------------------------------------------------------------
    # PHASE L2: Daikin R32 Heat Pumps (with cold/humid defrost penalty) + Kitchen Cooking
    # ------------------------------------------------------------------
    defrost_mult = 1.08 if (outdoor_temp_c <= 4.5 and outdoor_humidity_pct >= 75.0 and hvac_daikin_elec_kw > 0.2) else 1.0
    hvac_daikin_w = round(hvac_daikin_elec_kw * 1000.0 * defrost_mult, 1)

    # RAMP meal-window cooking profile (breakfast, lunch, dinner)
    occ_scale = 0.65 + 0.18 * occ
    if 7.0 <= hour_f < 8.25:
        raw_cook_w = 260.0 * occ_scale
    elif 12.0 <= hour_f < 13.5:
        raw_cook_w = 540.0 * occ_scale * (1.15 if is_weekend else 0.85)
    elif 19.0 <= hour_f < 20.75:
        raw_cook_w = 720.0 * occ_scale
    else:
        raw_cook_w = 12.0
    # On Tempo RED HP days, household shifts oven/simmering to gas/microwave or HC batch cooking
    cooking_kitchen_w = round(raw_cook_w * (0.52 if (is_red_hp and smart_tempo_sobriety) else 1.0), 1)

    # ------------------------------------------------------------------
    # PHASE L3: Shiftable Flexible Loads (Washing, ECS 200 L, Pool 12x6 m)
    # ------------------------------------------------------------------
    # Washing machine & dishwasher shifted to Tempo HC (22:00-02:00) or solar noon on Blue days
    if smart_tempo_sobriety:
        in_wash_slot = (22.0 <= hour_f < 24.0) or (0.0 <= hour_f < 1.5) or (
            tempo_u == "BLUE" and 12.5 <= hour_f < 14.5 and solar_elevation_deg > 25.0
        )
    else:
        in_wash_slot = (18.0 <= hour_f < 20.5) or (13.0 <= hour_f < 14.5)
    washing_appliances_w = round((210.0 + 48.0 * occ) * bdew_ft if in_wash_slot else 6.0, 1)

    # Pool filtration (1100 W): runs starting 10:00, shed during Red HP unless frost protection (<1.5°C)
    frost_risk = outdoor_temp_c <= 1.5
    pool_window_open = 10 <= timestamp.hour < (10 + int(math.ceil(pool_filtration_hours)))
    if pool_window_open and (frost_risk or not (is_red_hp and smart_tempo_sobriety)):
        pool_filtration_w = 1100.0
    else:
        pool_filtration_w = 0.0

    # ECS 200 L blocked during Red HP if smart sobriety active
    ecs_active_w = 0.0 if (is_red_hp and smart_tempo_sobriety) else float(ecs_heating_elec_w)

    # Aggregate 3-phase AC loads (prior to PV/EcoFlow injection)
    phase_l1_gross_w = round(
        cold_appliances_w + it_network_vmc_w + rainwater_booster_w + led_lighting_w + telework_multimedia_w, 1
    )
    phase_l2_gross_w = round(hvac_daikin_w + cooking_kitchen_w, 1)
    phase_l3_gross_w = round(washing_appliances_w + ecs_active_w + pool_filtration_w, 1)
    total_house_ac_gross_w = round(phase_l1_gross_w + phase_l2_gross_w + phase_l3_gross_w, 1)

    # Flexible / shiftable load currently active (ECS + Pool + Washing + EV Router)
    flexible_shiftable_w = round(washing_appliances_w + ecs_active_w + pool_filtration_w + ev_router_power_w, 1)
    incompressible_base_w = round(cold_appliances_w + it_network_vmc_w + rainwater_booster_w, 1)

    # Triphasé breaker margin (12 kVA = 4 kVA / ~17.4-20 A per phase at 230 V, cos_phi ~ 0.95)
    max_amps_per_phase = (subscribed_kva * 1000.0 / 3.0) / 230.0
    i_l1_a = round(phase_l1_gross_w / (230.0 * 0.96), 2)
    i_l2_a = round(phase_l2_gross_w / (230.0 * 0.94), 2)
    i_l3_a = round(phase_l3_gross_w / (230.0 * 0.95), 2)
    peak_phase_a = max(i_l1_a, i_l2_a, i_l3_a)
    mean_phase_a = (i_l1_a + i_l2_a + i_l3_a) / 3.0
    imbalance_pct = round(100.0 * (peak_phase_a - mean_phase_a) / max(0.5, peak_phase_a), 1)

    return {
        "bdew_h0_seasonal_factor": bdew_ft,
        "categories_w": {
            "cold_chain_fridge_freezer_w": cold_appliances_w,
            "it_network_ha_vmc_standby_w": it_network_vmc_w,
            "rainwater_booster_uv_w": rainwater_booster_w,
            "led_lighting_crepuscular_w": led_lighting_w,
            "telework_multimedia_w": telework_multimedia_w,
            "hvac_daikin_pac_w": hvac_daikin_w,
            "kitchen_cooking_w": cooking_kitchen_w,
            "washing_hc_shifted_w": washing_appliances_w,
            "dhw_ecs_200l_w": round(ecs_active_w, 1),
            "pool_filtration_12x6_w": pool_filtration_w,
            "ev_outlander_phev_router_w": round(ev_router_power_w, 1),
            "atelier_24v_dc_island_w": round(atelier_24v_dc_w, 1),
        },
        "phases_gross_w": {
            "phase_l1_w": phase_l1_gross_w,
            "phase_l2_w": phase_l2_gross_w,
            "phase_l3_w": phase_l3_gross_w,
            "total_house_ac_w": total_house_ac_gross_w,
            "total_property_with_24v_and_ev_w": round(
                total_house_ac_gross_w + atelier_24v_dc_w + ev_router_power_w, 1
            ),
        },
        "flexibility": {
            "incompressible_base_w": incompressible_base_w,
            "flexible_shiftable_active_w": flexible_shiftable_w,
            "flexibility_share_pct": round(
                100.0 * flexible_shiftable_w / max(1.0, total_house_ac_gross_w + ev_router_power_w), 1
            ),
        },
        "triphase_breaker_diagnostics": {
            "subscribed_kva": subscribed_kva,
            "limit_amps_per_phase": round(max_amps_per_phase, 1),
            "phase_l1_amps": i_l1_a,
            "phase_l2_amps": i_l2_a,
            "phase_l3_amps": i_l3_a,
            "max_phase_load_pct": round(100.0 * peak_phase_a / max(1.0, max_amps_per_phase), 1),
            "phase_imbalance_pct": imbalance_pct,
        },
    }


def simulate_monthly_electric_consumption(
    month_idx: int,
    days_in_month: int,
    t_mean_c: float,
    occupants: int,
    hvac_daikin_elec_kwh: float,
    atelier_hexa_elec_kwh: float,
    ev_daily_km: float,
    pv_total_kwh: float,
    ecoflow_battery_kwh: float,
    telework_days_per_week: float = 3.0,
) -> dict[str, Any]:
    """Compute bottom-up monthly electrical consumption across 9 usages + exact 300B/43W/22R Tempo billing."""
    occ = max(1, int(occupants))
    mid_doy = (15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349)[month_idx]
    bdew_ft = bdew_h0_dynamisation_factor(mid_doy)

    # 1. Cold chain (fridge + cave freezer): slightly higher compressor duty in warm summer months
    temp_duty_cold = 1.0 + 0.018 * max(0.0, t_mean_c - 13.0)
    cold_chain_kwh = 1.95 * temp_duty_cold * days_in_month

    # 2. Always-on IT, Fiber, Home Assistant, VMC Hygro B & rainwater UV/booster
    it_vmc_water_kwh = (2.45 + 0.14 * occ) * days_in_month

    # 3. Crepuscular LED lighting & multimedia (strongly modulated by BDEW Ft winter/summer daylight curve)
    lighting_multimedia_kwh = (1.15 + 0.36 * occ) * bdew_ft * days_in_month

    # 4. Telework home-office workstations
    telework_kwh = (0.85 * (max(0.0, min(7.0, telework_days_per_week)) / 5.0)) * days_in_month

    # 5. Kitchen cooking & small appliances (induction, oven, espresso)
    cooking_kwh = (1.05 + 0.38 * occ) * (0.92 + 0.10 * bdew_ft) * days_in_month

    # 6. Washing machine, dishwasher & winter drying (HC/solar shifted)
    washing_kwh = (0.72 + 0.28 * occ) * (0.90 + 0.12 * bdew_ft) * days_in_month

    # 7. Domestic Hot Water ECS 200 L (thermodynamic/hybrid COP_ecs ~ 1.85 + cave standing loss)
    t_cold_inlet = 10.5 + 0.36 * t_mean_c
    ecs_thermal_kwh = (45.0 * occ * max(25.0, 55.0 - t_cold_inlet) * 0.001162 + 0.68) * days_in_month
    ecs_elec_kwh = ecs_thermal_kwh / 1.85

    # 8. Pool 12x6m filtration pump (1.1 kW * seasonal temperature curve T_water/2)
    pool_water_est = max(9.5, t_mean_c + 1.5)
    pool_filt_h = 2.2 if pool_water_est < 11.5 else min(13.0, pool_water_est / 2.0)
    pool_elec_kwh = 1.10 * pool_filt_h * days_in_month

    # 9. Mitsubishi Outlander PHEV MY19 daily commute (19.5 kWh/100km AC wall/CRO incl. 89% charger eff)
    ev_elec_kwh = (max(0.0, ev_daily_km) * 0.198) * days_in_month

    base_non_hvac_kwh = (
        cold_chain_kwh
        + it_vmc_water_kwh
        + lighting_multimedia_kwh
        + telework_kwh
        + cooking_kwh
        + washing_kwh
    )
    total_cons_kwh = (
        base_non_hvac_kwh
        + ecs_elec_kwh
        + pool_elec_kwh
        + ev_elec_kwh
        + hvac_daikin_elec_kwh
        + atelier_hexa_elec_kwh
    )

    # Shiftable flexible share (ECS + Pool + Washing + EV)
    flexible_kwh = ecs_elec_kwh + pool_elec_kwh + washing_kwh + ev_elec_kwh
    flexibility_pct = 100.0 * flexible_kwh / max(1.0, total_cons_kwh)

    # Solar self-consumption with EcoFlow LFP storage + smart flexible daytime dispatch (Pool/ECS/EV)
    daytime_sync_ratio = min(0.95, 0.56 + 0.052 * ecoflow_battery_kwh + 0.14 * (flexible_kwh / max(1.0, total_cons_kwh)))
    self_consumed_kwh = min(total_cons_kwh * 0.93, pv_total_kwh * daytime_sync_ratio)
    grid_import_kwh = max(0.0, total_cons_kwh - self_consumed_kwh)
    grid_surplus_export_kwh = max(0.0, pv_total_kwh - self_consumed_kwh)

    # Exact EDF Tempo monthly billing across Blue / White / Red day counts
    b_days, w_days, r_days = TEMPO_MONTHLY_DAYS[month_idx]
    tot_t_days = max(1, b_days + w_days + r_days)

    # Baseline without Twin/PV/Battery: 65% HP / 35% HC split across all Tempo colors
    hp_base_share = 0.65
    avg_tariff_baseline = (
        b_days * (hp_base_share * TEMPO_TARIFFS_EUR_KWH["BLUE"]["hp"] + (1 - hp_base_share) * TEMPO_TARIFFS_EUR_KWH["BLUE"]["hc"])
        + w_days * (hp_base_share * TEMPO_TARIFFS_EUR_KWH["WHITE"]["hp"] + (1 - hp_base_share) * TEMPO_TARIFFS_EUR_KWH["WHITE"]["hc"])
        + r_days * (hp_base_share * TEMPO_TARIFFS_EUR_KWH["RED"]["hp"] + (1 - hp_base_share) * TEMPO_TARIFFS_EUR_KWH["RED"]["hc"])
    ) / tot_t_days

    # Smart Twin + EcoFlow HC->HP arbitrage + EV/ECS/Washing night HC shifting:
    # - Blue days: solar covers midday HP -> remaining grid import is ~62% HC
    # - White days: night HC battery pre-charge -> remaining import is ~74% HC
    # - Red days (0.7295 €/kWh HP!): EcoFlow 800W L1 discharge + EV/ECS/Washing 100% HC shift -> 86% HC / only 14% residual HP!
    eff_blue = 0.38 * TEMPO_TARIFFS_EUR_KWH["BLUE"]["hp"] + 0.62 * TEMPO_TARIFFS_EUR_KWH["BLUE"]["hc"]
    eff_white = 0.26 * TEMPO_TARIFFS_EUR_KWH["WHITE"]["hp"] + 0.74 * TEMPO_TARIFFS_EUR_KWH["WHITE"]["hc"]
    eff_red = 0.14 * TEMPO_TARIFFS_EUR_KWH["RED"]["hp"] + 0.86 * TEMPO_TARIFFS_EUR_KWH["RED"]["hc"]
    avg_tariff_smart = (b_days * eff_blue + w_days * eff_white + r_days * eff_red) / tot_t_days

    bill_with_twin_eur = grid_import_kwh * avg_tariff_smart
    bill_baseline_eur = total_cons_kwh * avg_tariff_baseline

    return {
        "bdew_h0_factor": bdew_ft,
        "consumption_total_kwh": round(total_cons_kwh, 1),
        "self_consumed_kwh": round(self_consumed_kwh, 1),
        "grid_import_kwh": round(grid_import_kwh, 1),
        "grid_surplus_export_kwh": round(grid_surplus_export_kwh, 1),
        "flexible_shiftable_pct": round(flexibility_pct, 1),
        "tempo_bill_eur": round(bill_with_twin_eur, 1),
        "baseline_no_twin_eur": round(bill_baseline_eur, 1),
        "effective_import_tariff_eur_kwh": round(avg_tariff_smart, 4),
        "breakdown_kwh": {
            "cold_chain_kwh": round(cold_chain_kwh, 1),
            "it_vmc_booster_kwh": round(it_vmc_water_kwh, 1),
            "lighting_multimedia_kwh": round(lighting_multimedia_kwh, 1),
            "telework_kwh": round(telework_kwh, 1),
            "cooking_kwh": round(cooking_kwh, 1),
            "washing_hc_kwh": round(washing_kwh, 1),
            "dhw_ecs_kwh": round(ecs_elec_kwh, 1),
            "pool_filtration_kwh": round(pool_elec_kwh, 1),
            "ev_outlander_phev_kwh": round(ev_elec_kwh, 1),
            "hvac_daikin_kwh": round(hvac_daikin_elec_kwh, 1),
            "atelier_24v_hexa_kwh": round(atelier_hexa_elec_kwh, 1),
        },
    }
