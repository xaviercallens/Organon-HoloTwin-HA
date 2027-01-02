"""Georeferenced Multi-Physics & Energy/Water Cistern Engine v3.0 — Berre-les-Alpes (06390).

Coupled real-time & 24-hour simulation across 5 core pillars:
1. Production d'Électricité & Réseau Triphasé Linky (EcoFlow 2->5 kWc 60° SO, Atelier 1.6 kWc sol,
   Citerne C4 3 kWc triphasé, Potentiel Toiture Villa + Compensation algébrique L1/L2/L3 + EDF Tempo).
2. Chauffage & Climatisation CVC (Daikin ARXF71 7.1 kW + Daikin 2AMXF40 4.0 kW + HEXA Pro R290 bimodal + Ballon ECS 200 L).
3. Modèle Calorifique Multi-Nœuds RC (flux conductifs parois/vitrages/terre, renouvellement d'air,
   puits canadien cave 90 m², chaleur latente condensation R290, inertie thermique bâti > 48 h).
4. Consommation d'Eau & Citerne Pluviale 40 m³ (foyer ECS/Doulton/WC/électroménager + goutte-à-goutte
   Chantiers C2-C6 + évaporation piscine 12×6 m vs collecte pluviale toiture 200 m² & condensats).
5. Citerne d'Électricité Unifiée (163.94 kWh électriques stratifiés en 4 étages : EcoFlow LFP 4.5 kWh +
   Eco-Worthy 24V Plomb 1.26 kWh + Outlander PHEV 14.0 kWh + 60 L SP98 Atkinson Batch 144.18 kWh,
   + Étage 5 thermique Ballon ECS 9.65 kWh_th).
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

try:
    from .electric_load_engine import evaluate_instant_appliance_loads
    from .organic_growth_engine import evaluate_instant_organic_growth
    from .solar_pv_engine import PVArraySpec, evaluate_pv_array
except ImportError:
    from simulator.electric_load_engine import evaluate_instant_appliance_loads
    from simulator.organic_growth_engine import evaluate_instant_organic_growth
    from simulator.solar_pv_engine import PVArraySpec, evaluate_pv_array


_LOCAL_MODEL_PATH = Path(__file__).resolve().parent / "property_twin.json"
DEFAULT_MODEL_PATH = (
    _LOCAL_MODEL_PATH
    if _LOCAL_MODEL_PATH.exists()
    else Path(__file__).resolve().parent.parent / "model" / "property_twin.json"
)


def load_property_model(path: Path | str = DEFAULT_MODEL_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def psychrometrics_magnus_tetens(temp_c: float, rh_pct: float) -> dict[str, float]:
    """Compute saturation vapor pressure (hPa), absolute humidity (g/m3), and dew point (C)."""
    rh_clamped = max(1.0, min(100.0, float(rh_pct)))
    p_sat = 6.112 * math.exp((17.62 * temp_c) / (243.12 + temp_c))
    ha_gm3 = (216.7 * (rh_clamped / 100.0) * p_sat) / (temp_c + 273.15)
    gamma = math.log(rh_clamped / 100.0) + (17.62 * temp_c) / (243.12 + temp_c)
    td_c = (243.12 * gamma) / (17.62 - gamma)
    return {
        "p_sat_hpa": round(p_sat, 2),
        "abs_humidity_gm3": round(ha_gm3, 2),
        "dew_point_c": round(td_c, 2),
    }


def solar_position_and_irradiance(
    timestamp: dt.datetime,
    lat_deg: float = 43.818572,
    lon_deg: float = 7.323806,
    elevation_m: float = 414.59,
    cloud_cover_pct: float = 15.0,
) -> dict[str, float]:
    """Return solar elevation, azimuth (deg clockwise from North), GHI, DNI, DHI (W/m2)."""
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=dt.timezone(dt.timedelta(hours=1)))
    utc_dt = timestamp.astimezone(dt.timezone.utc)
    doy = utc_dt.timetuple().tm_yday
    hour_utc = utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0

    gamma = 2.0 * math.pi / 365.0 * (doy - 1 + (hour_utc - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2.0 * gamma)
        - 0.040849 * math.sin(2.0 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2.0 * gamma)
        + 0.000907 * math.sin(2.0 * gamma)
        - 0.002697 * math.cos(3.0 * gamma)
        + 0.00148 * math.sin(3.0 * gamma)
    )

    tst = (hour_utc * 60.0 + eqtime + 4.0 * lon_deg) % 1440.0
    ha_deg = tst / 4.0 - 180.0
    ha = math.radians(ha_deg)
    lat = math.radians(lat_deg)

    sin_el = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    sin_el = max(-1.0, min(1.0, sin_el))
    el_rad = math.asin(sin_el)
    el_deg = math.degrees(el_rad)

    cos_az = (math.sin(decl) - math.sin(lat) * sin_el) / max(1e-6, math.cos(lat) * math.cos(el_rad))
    cos_az = max(-1.0, min(1.0, cos_az))
    az_deg = math.degrees(math.acos(cos_az))
    if ha_deg > 0:
        az_deg = 360.0 - az_deg

    if el_deg <= 0.5:
        return {
            "elevation_deg": round(el_deg, 2),
            "azimuth_deg": round(az_deg, 2),
            "ghi_wm2": 0.0,
            "dni_wm2": 0.0,
            "dhi_wm2": 0.0,
        }

    air_mass = 1.0 / (sin_el + 0.50572 * ((el_deg + 6.07995) ** -1.6364))
    alt_factor = math.exp(-elevation_m / 8434.5)
    dni_clear = 1361.0 * (0.76 ** ((air_mass * alt_factor) ** 0.678))
    dhi_clear = 115.0 * (sin_el ** 0.5)
    ghi_clear = dni_clear * sin_el + dhi_clear

    cloud_frac = max(0.0, min(1.0, cloud_cover_pct / 100.0))
    cloud_trans = 1.0 - 0.75 * (cloud_frac ** 2.2)
    ghi = ghi_clear * cloud_trans
    dhi = dhi_clear * (1.0 - 0.35 * cloud_frac) + ghi * 0.25 * cloud_frac
    dni = max(0.0, (ghi - dhi) / max(0.05, sin_el))

    return {
        "elevation_deg": round(el_deg, 2),
        "azimuth_deg": round(az_deg, 2),
        "ghi_wm2": round(ghi, 1),
        "dni_wm2": round(dni, 1),
        "dhi_wm2": round(dhi, 1),
    }


def plane_of_array_irradiance(
    solar: dict[str, float],
    tilt_deg: float,
    plane_azimuth_deg: float,
    albedo: float = 0.22,
) -> float:
    """Compute POA irradiance (W/m2) on a tilted solar array or vertical facade."""
    if solar["elevation_deg"] <= 0.0:
        return 0.0
    el = math.radians(solar["elevation_deg"])
    zen = math.pi / 2.0 - el
    tilt = math.radians(tilt_deg)
    d_az = math.radians(solar["azimuth_deg"] - plane_azimuth_deg)

    cos_aoi = math.cos(zen) * math.cos(tilt) + math.sin(zen) * math.sin(tilt) * math.cos(d_az)
    beam = solar["dni_wm2"] * max(0.0, cos_aoi)
    diffuse = solar["dhi_wm2"] * (1.0 + math.cos(tilt)) / 2.0
    ground = solar["ghi_wm2"] * albedo * (1.0 - math.cos(tilt)) / 2.0
    return round(beam + diffuse + ground, 1)


def heat_pump_cop(outdoor_temp_c: float, mode: str = "heat") -> float:
    """Realistic Daikin R32 inverter heat-pump COP at 415-650 m elevation."""
    if mode == "cool":
        return round(max(2.2, min(4.8, 4.4 - 0.075 * max(0.0, outdoor_temp_c - 25.0))), 2)
    return round(max(1.8, min(4.9, 2.55 + 0.115 * outdoor_temp_c)), 2)


class BerreDigitalTwinEngine:
    """Stateful & counterfactual v3.0 multi-physics twin for Berre-les-Alpes."""

    def __init__(self, model: dict[str, Any] | None = None) -> None:
        self.model = model or load_property_model()
        self.loc = self.model["location"]

    def evaluate_snapshot(
        self,
        timestamp: dt.datetime | None = None,
        outdoor_temp_c: float = 11.5,
        outdoor_humidity_pct: float = 68.0,
        wind_speed_kmh: float = 9.0,
        cloud_cover_pct: float = 15.0,
        rain_24h_mm: float = 0.0,
        west_shutters_closed_pct: float = 0.0,
        pool_cover_closed: bool = True,
        pool_water_temp_c: float = 14.5,
        zone_temps_c: dict[str, float] | None = None,
        hvac_enabled: bool = True,
        # Cave/Atelier & EcoFlow/Tempo/Outlander parameters
        atelier_temp_c: float = 15.3,
        atelier_rh_pct: float = 55.0,
        cave_temp_c: float = 14.5,
        cave_rh_pct: float = 66.0,
        ecoworthy_24v_voltage: float = 25.6,
        ecoflow_soc_pct: float = 78.0,
        ecoflow_ac_out_w: float = 420.0,
        tempo_color: str = "BLUE",
        cistern_level_m3: float = 32.0,
        outlander_soc_pct: float = 85.0,
        fuel_reserve_liters: float = 60.0,
        # v3.0 parameters: PV array sizing, C4 extension, occupants, ECS tank & rain Cistern WC mode
        ecoflow_pv_kwp: float = 2.0,
        citerne_pv_enabled: bool = False,
        occupants: int = 3,
        ecs_tank_temp_c: float = 53.0,
        wc_on_rainwater_cistern: bool = True,
        heating_setpoint_sejour_c: float | None = None,
        # v4.2 parameters: pvlib soiling, living-soil organic growth & bottom-up load engine
        panel_soiling_pct: float | None = None,
        telework_days_per_week: float = 3.0,
        agro_maturity_year: int = 3,
        mulching_drip_efficiency: float = 0.78,
        smart_tempo_sobriety: bool = True,
    ) -> dict[str, Any]:
        """Evaluate complete instantaneous twin state across all coupled v4.2 systems."""
        now = timestamp or dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
        doy = now.timetuple().tm_yday
        solar = solar_position_and_irradiance(
            now,
            lat_deg=self.loc["latitude"],
            lon_deg=self.loc["longitude"],
            elevation_m=self.loc["elevation_m"],
            cloud_cover_pct=cloud_cover_pct,
        )

        # ======================================================================
        # 1. PRODUCTION D'ÉLECTRICITÉ (Moteur pvlib Hay-Davies + IAM Martin-Ruiz
        #    + Température Cellule Faiman + Huld c-Si + Onduleur PVWatts v5)
        # ======================================================================
        roof_results = []
        total_roof_pv_potential_kw = 0.0
        for plane in self.model["roof_planes"]:
            rp_spec = PVArraySpec(
                array_id=plane["id"],
                name=plane["name"],
                peak_kwp=float(plane["pv_peak_kwp_potential"]),
                tilt_deg=float(plane["tilt_deg"]),
                azimuth_deg=float(plane["azimuth_deg"]),
                mounting="close_roof",
                inverter_pdc0_kw=float(plane["pv_peak_kwp_potential"]) * 1.05,
                inverter_eta_nom=0.965,
            )
            rp_eval = evaluate_pv_array(
                spec=rp_spec,
                solar=solar,
                outdoor_temp_c=outdoor_temp_c,
                wind_speed_kmh=wind_speed_kmh,
                doy=doy,
                month=now.month,
                soiling_override_pct=panel_soiling_pct,
            )
            pv_kw = rp_eval["ac_power_w"] / 1000.0
            total_roof_pv_potential_kw += pv_kw
            roof_results.append(
                {
                    "id": plane["id"],
                    "name": plane["name"],
                    "poa_wm2": rp_eval["poa_global_wm2"],
                    "poa_effective_wm2": rp_eval["poa_effective_wm2"],
                    "cell_temp_c": rp_eval["cell_temp_c"],
                    "performance_ratio_pct": rp_eval["performance_ratio_pct"],
                    "pv_potential_kw": round(pv_kw, 2),
                    "pv_peak_kwp": plane["pv_peak_kwp_potential"],
                }
            )

        # A) Champ Principal EcoFlow STREAM 5000 (60° Sud-Ouest, 2.0 -> 5.0 kWc)
        ecoflow_spec = PVArraySpec(
            array_id="ecoflow_60sw",
            name="Champ Principal EcoFlow STREAM 5000 (60° SO)",
            peak_kwp=float(ecoflow_pv_kwp),
            tilt_deg=60.0,
            azimuth_deg=225.0,
            mounting="open_rack",
            inverter_pdc0_kw=max(2.6, float(ecoflow_pv_kwp) * 1.05),
            inverter_eta_nom=0.968,
            horizon_shade_profile="clear",
        )
        pv_ecoflow_detail = evaluate_pv_array(
            ecoflow_spec, solar, outdoor_temp_c, wind_speed_kmh, doy, now.month, panel_soiling_pct
        )
        ecoflow_pv_w = pv_ecoflow_detail["ac_power_w"]

        # B) Champ Autonome Atelier Eco-Worthy 24V (4 panneaux au sol 35° SSO, ombrage partiel olivier)
        atelier_spec = PVArraySpec(
            array_id="atelier_24v_ground",
            name="Champ Sol Atelier Eco-Worthy 24V (35° SSO)",
            peak_kwp=1.6,
            tilt_deg=35.0,
            azimuth_deg=205.0,
            mounting="open_rack",
            inverter_pdc0_kw=1.8,
            inverter_eta_nom=0.945,
            dc_wiring_mismatch_loss=0.035,
            horizon_shade_profile="olive_canopy_ssw",
        )
        pv_atelier_detail = evaluate_pv_array(
            atelier_spec, solar, outdoor_temp_c, wind_speed_kmh, doy, now.month, panel_soiling_pct
        )
        atelier_pv_w = pv_atelier_detail["ac_power_w"]

        # C) Champ Chantier C4 Toit/Talus Citerne 40 m3 (3.0 kWc sur 3 micro-onduleurs triphasés)
        c4_spec = PVArraySpec(
            array_id="citerne_c4_3phase",
            name="Champ Chantier C4 Citerne 40 m³ (30° SSO Triphasé)",
            peak_kwp=3.0,
            tilt_deg=30.0,
            azimuth_deg=200.0,
            mounting="open_rack",
            inverter_pdc0_kw=3.15,
            inverter_eta_nom=0.965,
            horizon_shade_profile="clear",
        )
        pv_c4_detail = evaluate_pv_array(
            c4_spec, solar, outdoor_temp_c, wind_speed_kmh, doy, now.month, panel_soiling_pct
        )
        citerne_c4_potential_w = pv_c4_detail["ac_power_w"]
        citerne_c4_active_w = citerne_c4_potential_w if citerne_pv_enabled else 0.0

        total_installed_pv_w = round(ecoflow_pv_w + atelier_pv_w + citerne_c4_active_w, 0)
        active_specs_stc_w = (
            ecoflow_pv_kwp * pv_ecoflow_detail["poa_global_wm2"]
            + 1.6 * pv_atelier_detail["poa_global_wm2"]
            + (3.0 * pv_c4_detail["poa_global_wm2"] if citerne_pv_enabled else 0.0)
        )
        mean_pv_pr_pct = round(100.0 * total_installed_pv_w / active_specs_stc_w, 1) if active_specs_stc_w > 25.0 else 0.0

        # ======================================================================
        # 2. CAVE & ATELIER PSYCHROMÉTRIE + HEXA PRO R290 BIMODAL
        # ======================================================================
        psy_ext = psychrometrics_magnus_tetens(outdoor_temp_c, outdoor_humidity_pct)
        psy_atelier = psychrometrics_magnus_tetens(atelier_temp_c, atelier_rh_pct)
        psy_cave = psychrometrics_magnus_tetens(cave_temp_c, cave_rh_pct)

        diff_vent_atelier_allowed = (
            psy_ext["abs_humidity_gm3"] <= psy_atelier["abs_humidity_gm3"] - 1.0
            and atelier_rh_pct > 55.0
            and atelier_temp_c >= 10.0
        )
        diff_vent_cave_allowed = (
            psy_ext["abs_humidity_gm3"] <= psy_cave["abs_humidity_gm3"] - 1.0
            and cave_rh_pct > 58.0
            and cave_temp_c >= 10.0
        )

        is_winter_season = now.month in (10, 11, 12, 1, 2, 3)
        in_atelier_solar_slot = (11 <= now.hour < 15) if is_winter_season else (10 <= now.hour < 17)
        ecoworthy_soc_pct = round(max(0.0, min(100.0, 50.0 + 50.0 * (ecoworthy_24v_voltage - 24.0) / 3.4)), 1)
        ecoworthy_bypass_grid = ecoworthy_24v_voltage <= 24.1

        hexa_sensible_w = 0.0
        hexa_latent_w = 0.0
        canadian_well_w = 0.0
        hexa_condensate_lph = 0.0
        if outdoor_temp_c >= 27.0 and in_atelier_solar_slot and not ecoworthy_bypass_grid:
            hexa_mode = "COLD_CANADIAN_WELL"
            hexa_sensible_w = -750.0
            # Air compensation 80 m3/h drawn from 90 m2 cave at cave_temp_c instead of outdoor_temp_c
            canadian_well_w = round(0.34 * 80.0 * (cave_temp_c - atelier_temp_c), 1)
            hexa_thermal_w = round(hexa_sensible_w + canadian_well_w, 1)
            hexa_dc_draw_w = 446.0
        elif atelier_rh_pct > 53.0 and in_atelier_solar_slot and not ecoworthy_bypass_grid:
            hexa_mode = "DRY_CLOSED_LOOP"
            hexa_sensible_w = 310.0
            hexa_latent_w = 103.0  # 0.15 kg/h * 2465 kJ/kg
            hexa_thermal_w = 413.0
            hexa_condensate_lph = 0.15
            hexa_dc_draw_w = 446.0
        else:
            hexa_mode = "STANDBY_SOLAR_WAIT"
            hexa_thermal_w = 0.0
            hexa_dc_draw_w = 42.0

        # ======================================================================
        # 3. CHAUFFAGE (DAIKIN ARXF71 + 2AMXF40 + ECS) & MODÈLE CALORIFIQUE RC
        # ======================================================================
        zone_temps_c = dict(zone_temps_c or {})
        zone_temps_c.setdefault("rez_de_jardin_tech", cave_temp_c)
        zone_temps_c.setdefault("atelier_30m2", atelier_temp_c)
        ground_temp_c = 13.8 if is_winter_season else 19.5
        shutter_factor = 1.0 - 0.82 * max(0.0, min(1.0, west_shutters_closed_pct / 100.0))

        zones_out = []
        total_hvac_thermal_kw = 0.0
        total_hvac_elec_kw = 0.0

        # Calorific global accumulators (Watts)
        cal_solar_passive_w = 0.0
        cal_internal_gains_w = 0.0
        cal_daikin_arxf71_th_w = 0.0
        cal_daikin_2amxf40_th_w = 0.0
        cal_loss_walls_roof_w = 0.0
        cal_loss_windows_w = 0.0
        cal_loss_ventilation_w = 0.0
        cal_loss_ground_w = 0.0
        cal_total_capacitance_kwh_k = 0.0

        cop_heat = heat_pump_cop(outdoor_temp_c, "heat")
        cop_cool = heat_pump_cop(outdoor_temp_c, "cool")

        for z in self.model["thermal_zones"]:
            zid = z["id"]
            t_target = (
                float(heating_setpoint_sejour_c)
                if (zid == "sejour_cuisine" and heating_setpoint_sejour_c is not None)
                else float(z["target_temp_c"])
            )
            t_cur = float(zone_temps_c.get(zid, t_target - 0.4))
            rc = z.get("calorific_rc", {})

            # Passive solar gain through windows (effective SHGC = 0.27 including joinery frame 0.74 & roof overhang 0.70)
            q_solar_w = 0.0
            for az_str, area_m2 in z["solar_aperture_m2"].items():
                az = float(az_str)
                v_poa = plane_of_array_irradiance(solar, 90.0, az)
                occ = shutter_factor if abs(az - 252.7) < 35.0 else 1.0
                q_solar_w += area_m2 * v_poa * 0.27 * occ

            # Explicit Calorific RC Conductive & Convective Terms:
            # C_th * dT/dt = Q_solar + Q_int + Q_HVAC - UA_walls*(T - T_ext) - UA_ground*(T - T_sol) - UA_win*(T - T_ext) - 0.34*Q_v*(T - T_ext)
            ua_walls = float(rc.get("u_walls_area_wk", z["ua_w_per_k"] * 0.65))
            ua_win = float(rc.get("u_windows_area_wk", z["ua_w_per_k"] * 0.25))
            # Night shutter insulation reduces window U-loss by 22%
            if west_shutters_closed_pct >= 80.0:
                ua_win *= 0.78
            ach = float(rc.get("ach_h", 0.30))
            qv_m3h = ach * z["volume_m3"]

            ground_share = 0.72 if z["level"] < 0 else 0.14
            loss_walls_ext_w = ua_walls * (1.0 - ground_share) * (t_cur - outdoor_temp_c)
            loss_ground_w = ua_walls * ground_share * (t_cur - ground_temp_c)
            loss_win_w = ua_win * (t_cur - outdoor_temp_c)
            loss_vent_w = (
                0.0
                if (zid == "atelier_30m2" and hexa_mode in ("DRY_CLOSED_LOOP", "COLD_CANADIAN_WELL"))
                else 0.34 * qv_m3h * (t_cur - outdoor_temp_c)
            )

            q_loss_w = loss_walls_ext_w + loss_ground_w + loss_win_w + loss_vent_w
            q_internal_w = 3.2 * z["floor_area_m2"] + (35.0 * occupants if zid == "sejour_cuisine" else 0.0)

            c_total_kwh_k = float(rc.get("c_air_kwh_k", 0.05)) + float(
                rc.get("c_structure_kwh_k", z["thermal_mass_kwh_per_k"])
            )
            cal_total_capacitance_kwh_k += c_total_kwh_k

            mode = "idle"
            q_hvac_w = 0.0
            elec_kw = 0.0
            if zid == "atelier_30m2":
                # Driven by dedicated 24V HEXA Pro R290 bimodal unit
                q_hvac_w = hexa_thermal_w
                mode = "heat" if hexa_thermal_w > 0 else ("cool" if hexa_thermal_w < 0 else "idle")
            elif hvac_enabled and z["hvac_max_kw"] > 0 and zid != "rez_de_jardin_tech":
                err_k = t_target - t_cur
                if err_k > 0.15:
                    mode = "heat"
                    needed_w = max(0.0, q_loss_w - q_solar_w - q_internal_w + err_k * c_total_kwh_k * 420.0)
                    q_hvac_w = min(z["hvac_max_kw"] * 1000.0, needed_w)
                    elec_kw = (q_hvac_w / 1000.0) / cop_heat
                elif err_k < -1.2 and outdoor_temp_c > 23.0:
                    mode = "cool"
                    needed_w = max(0.0, q_solar_w + q_internal_w - q_loss_w + abs(err_k) * c_total_kwh_k * 420.0)
                    q_hvac_w = -min(z["hvac_max_kw"] * 1000.0, needed_w)
                    elec_kw = (abs(q_hvac_w) / 1000.0) / cop_cool

            if zid == "sejour_cuisine":
                cal_daikin_arxf71_th_w += q_hvac_w
            elif zid in ("suite_parentale", "chambres_etage"):
                cal_daikin_2amxf40_th_w += q_hvac_w

            net_w = q_solar_w + q_internal_w + q_hvac_w - q_loss_w
            dt_1h = (net_w / 1000.0) / c_total_kwh_k
            t_next_1h = round(t_cur + dt_1h, 2)

            total_hvac_thermal_kw += abs(q_hvac_w) / 1000.0
            total_hvac_elec_kw += elec_kw

            cal_solar_passive_w += q_solar_w
            cal_internal_gains_w += q_internal_w
            cal_loss_walls_roof_w += loss_walls_ext_w
            cal_loss_windows_w += loss_win_w
            cal_loss_ventilation_w += loss_vent_w
            cal_loss_ground_w += loss_ground_w

            zones_out.append(
                {
                    "id": zid,
                    "name": z["name"],
                    "level": z["level"],
                    "floor_area_m2": z["floor_area_m2"],
                    "emitter": rc.get("emitter", "Daikin PAC R32"),
                    "temp_c": round(t_cur, 2),
                    "target_temp_c": t_target,
                    "predicted_temp_1h_c": t_next_1h,
                    "solar_gain_w": round(q_solar_w, 0),
                    "internal_gain_w": round(q_internal_w, 0),
                    "loss_walls_w": round(loss_walls_ext_w, 0),
                    "loss_windows_w": round(loss_win_w, 0),
                    "loss_ventilation_w": round(loss_vent_w, 0),
                    "loss_ground_w": round(loss_ground_w, 0),
                    "heat_loss_w": round(q_loss_w, 0),
                    "net_calorific_flux_w": round(net_w, 0),
                    "thermal_capacitance_kwh_k": round(c_total_kwh_k, 2),
                    "hvac_mode": mode,
                    "hvac_thermal_kw": round(q_hvac_w / 1000.0, 2),
                    "hvac_elec_kw": round(elec_kw, 2),
                }
            )

        # Ballon ECS 200 L (Domestic Hot Water calorific node)
        ecs_cfg = self.model.get("dhw_ecs", {"volume_liters": 200.0, "target_temp_c": 55.0, "cold_inlet_temp_c": 13.5})
        ecs_stored_kwh_th = round(
            max(0.0, (ecs_tank_temp_c - ecs_cfg["cold_inlet_temp_c"]) * ecs_cfg["volume_liters"] * 0.001162), 2
        )
        ecs_standing_loss_w = round(1.45 * max(0.0, ecs_tank_temp_c - cave_temp_c), 0)
        is_hc = now.hour >= 22 or now.hour < 6
        # Heat ECS during Tempo HC or high solar surplus if tank < 54 C
        ecs_heating_elec_w = (
            2200.0 if (ecs_tank_temp_c < 54.0 and (is_hc or ecoflow_pv_w >= 1400.0)) else 0.0
        )

        # Daikin defrost condensate estimate in cold damp weather (L/day)
        daikin_condensate_l_day = (
            round(min(10.0, 1.8 * total_hvac_thermal_kw * (outdoor_humidity_pct / 80.0)), 1)
            if (outdoor_temp_c <= 7.5 and total_hvac_thermal_kw > 0.5)
            else 0.0
        )

        total_gains_cal_w = round(
            cal_solar_passive_w
            + cal_internal_gains_w
            + max(0.0, cal_daikin_arxf71_th_w)
            + max(0.0, cal_daikin_2amxf40_th_w)
            + max(0.0, hexa_sensible_w)
            + hexa_latent_w,
            0,
        )
        total_losses_cal_w = round(
            cal_loss_walls_roof_w + cal_loss_windows_w + cal_loss_ventilation_w + cal_loss_ground_w, 0
        )

        calorific_model = {
            "equation_rc": "C_th * dT/dt = Q_solaire + Q_interne + Q_PAC_Daikin + Q_HEXA(sens+lat) - UA_parois*dT - UA_vitrages*dT - 0.34*Qv*dT - UA_sol*dT",
            "total_building_capacitance_kwh_per_k": round(cal_total_capacitance_kwh_k, 2),
            "estimated_time_constant_hours": 54.0,
            "ground_reference_temp_c": ground_temp_c,
            "heating_systems": {
                "daikin_arxf71_monosplit_7_1kw": {
                    "thermal_output_w": round(cal_daikin_arxf71_th_w, 0),
                    "electric_input_w": round(
                        abs(cal_daikin_arxf71_th_w) / (cop_heat if cal_daikin_arxf71_th_w >= 0 else cop_cool), 0
                    ),
                    "cop_active": cop_heat if cal_daikin_arxf71_th_w >= 0 else cop_cool,
                },
                "daikin_2amxf40_bisplit_4_0kw": {
                    "thermal_output_w": round(cal_daikin_2amxf40_th_w, 0),
                    "electric_input_w": round(
                        abs(cal_daikin_2amxf40_th_w) / (cop_heat if cal_daikin_2amxf40_th_w >= 0 else cop_cool), 0
                    ),
                    "cop_active": cop_heat if cal_daikin_2amxf40_th_w >= 0 else cop_cool,
                },
                "atelier_hexapro_r290": {
                    "mode": hexa_mode,
                    "sensible_w": hexa_sensible_w,
                    "latent_condensation_w": hexa_latent_w,
                    "canadian_well_cave_assist_w": canadian_well_w,
                    "net_thermal_w": hexa_thermal_w,
                },
                "dhw_ecs_200l": {
                    "tank_temp_c": ecs_tank_temp_c,
                    "stored_calorific_kwh_th": ecs_stored_kwh_th,
                    "electric_heating_w": ecs_heating_elec_w,
                    "standing_loss_w": ecs_standing_loss_w,
                },
                "daikin_winter_defrost_condensates_l_day": daikin_condensate_l_day,
            },
            "instant_balance_w": {
                "passive_solar_glazing_w": round(cal_solar_passive_w, 0),
                "internal_occupants_appliances_w": round(cal_internal_gains_w, 0),
                "active_heating_total_w": round(
                    max(0.0, cal_daikin_arxf71_th_w)
                    + max(0.0, cal_daikin_2amxf40_th_w)
                    + max(0.0, hexa_thermal_w),
                    0,
                ),
                "active_cooling_total_w": round(
                    min(0.0, cal_daikin_arxf71_th_w)
                    + min(0.0, cal_daikin_2amxf40_th_w)
                    + min(0.0, hexa_thermal_w),
                    0,
                ),
                "loss_opaque_walls_roof_w": round(cal_loss_walls_roof_w, 0),
                "loss_windows_glazing_w": round(cal_loss_windows_w, 0),
                "loss_air_renewal_w": round(cal_loss_ventilation_w, 0),
                "loss_ground_semi_buried_w": round(cal_loss_ground_w, 0),
                "total_gains_w": total_gains_cal_w,
                "total_losses_w": total_losses_cal_w,
                "net_structural_storage_flux_w": round(
                    total_gains_cal_w
                    + min(0.0, cal_daikin_arxf71_th_w)
                    + min(0.0, cal_daikin_2amxf40_th_w)
                    + min(0.0, hexa_thermal_w)
                    - total_losses_cal_w,
                    0,
                ),
            },
        }

        # ======================================================================
        # 4. CONSOMMATION D'EAU (Foyer + Jardin C2-C6 + Piscine) & CITERNE 40 m³
        # ======================================================================
        pool_cfg = self.model["pool"]
        pool_area = pool_cfg["area_m2"]
        pool_vol = pool_cfg["volume_m3"]
        cover_mult = 0.25 if pool_cover_closed else 1.0
        q_pool_solar_kw = (pool_area * solar["ghi_wm2"] * (0.35 if pool_cover_closed else 0.78)) / 1000.0
        wind_ms = wind_speed_kmh / 3.6
        evap_loss_kw = (
            pool_area
            * (0.0085 + 0.0045 * wind_ms)
            * max(0.0, pool_water_temp_c - outdoor_temp_c + 3.0 * (1.0 - outdoor_humidity_pct / 100.0))
            * cover_mult
        )
        rad_conv_loss_kw = pool_area * 0.0085 * (pool_water_temp_c - outdoor_temp_c) * (
            0.42 if pool_cover_closed else 1.0
        )
        pool_net_kw = q_pool_solar_kw - evap_loss_kw - rad_conv_loss_kw
        pool_dt_per_h = pool_net_kw / (pool_vol * 1.162)

        frost_risk = outdoor_temp_c <= 1.5
        if frost_risk:
            filtration_hours = 6.0
        elif pool_water_temp_c < 10.0:
            filtration_hours = 2.0
        elif pool_water_temp_c < 14.0:
            filtration_hours = 4.0
        else:
            filtration_hours = min(16.0, round(pool_water_temp_c / 2.0, 1))

        evap_liters_day = round(max(0.0, evap_loss_kw * 24.0 / 0.68), 0)

        # Biophysical FAO-56 Penman-Monteith ET0 + WOFOST/LINTUL3 + AquaCrop instant organic growth telemetry
        organic_growth_state = evaluate_instant_organic_growth(
            doy=doy,
            month=now.month,
            outdoor_temp_c=outdoor_temp_c,
            outdoor_humidity_pct=outdoor_humidity_pct,
            wind_speed_kmh=wind_speed_kmh,
            ghi_wm2=solar["ghi_wm2"],
            rain_24h_mm=rain_24h_mm,
            cistern_fill_pct=100.0 * cistern_level_m3 / 40.0,
            mulching_drip_efficiency=mulching_drip_efficiency,
            agro_maturity_year=agro_maturity_year,
            lat_deg=self.loc["latitude"],
            altitude_m=self.loc["elevation_m"],
        )
        et0_mm_day = organic_growth_state["et0_fao56_mm_day"]
        irrigation_out = []
        total_garden_water_l = 0.0
        for iz in self.model["irrigation_zones"]:
            etc_mm = et0_mm_day * iz["crop_kc"]
            deficit_mm = max(0.0, etc_mm - 0.85 * rain_24h_mm)
            liters_needed = round(deficit_mm * iz["area_m2"] * max(0.12, 0.34 - 0.20 * mulching_drip_efficiency), 0)
            runtime_min = 0 if frost_risk else round((liters_needed / iz["drip_flow_lph"]) * 60.0)
            total_garden_water_l += liters_needed
            irrigation_out.append(
                {
                    "id": iz["id"],
                    "name": iz["name"],
                    "area_m2": iz["area_m2"],
                    "deficit_mm": round(deficit_mm, 2),
                    "liters_recommended": liters_needed,
                    "drip_runtime_min": runtime_min,
                    "ha_valve_entity": iz["ha_valve_entity"],
                }
            )

        # Domestic water breakdown (L/day)
        occ = max(1, int(occupants))
        w_ecs_showers_l = round(45.0 * occ, 1)
        w_potable_doulton_l = round(6.0 * occ, 1)
        w_wc_l = round(28.0 * occ, 1)
        w_appliances_hc_l = round(21.0 * occ, 1)
        domestic_total_l_day = round(w_ecs_showers_l + w_potable_doulton_l + w_wc_l + w_appliances_hc_l, 1)
        dhw_daily_thermal_need_kwh = round(w_ecs_showers_l * (55.0 - 13.5) * 0.001162, 2)

        # Split between Municipal Tap Water vs 40 m3 Rainwater Cistern
        cistern_draw_l_day = round(total_garden_water_l + (w_wc_l if wc_on_rainwater_cistern else 0.0), 1)
        mains_water_draw_l_day = round(
            w_ecs_showers_l
            + w_potable_doulton_l
            + w_appliances_hc_l
            + (0.0 if wc_on_rainwater_cistern else w_wc_l)
            + evap_liters_day,
            1,
        )
        total_property_water_l_day = round(cistern_draw_l_day + mains_water_draw_l_day, 1)

        cistern_rain_gain_l = round(rain_24h_mm * 200.0 * 0.85, 0)
        hexa_condensate_day_l = round(hexa_condensate_lph * 4.0, 2) if is_winter_season else 0.0
        cistern_net_delta_l_day = round(cistern_rain_gain_l - cistern_draw_l_day, 1)
        cistern_autonomy_days = round((cistern_level_m3 * 1000.0) / max(50.0, cistern_draw_l_day), 1)
        water_self_sufficiency_pct = round(
            100.0 * cistern_draw_l_day / max(1.0, total_property_water_l_day), 1
        )

        water_system = {
            "occupants": occ,
            "domestic_l_per_day": {
                "showers_hygiene_ecs_55c": w_ecs_showers_l,
                "drinking_cooking_doulton_nsf": w_potable_doulton_l,
                "wc_flushing": w_wc_l,
                "washing_dishwasher_hc": w_appliances_hc_l,
                "total_domestic_l_day": domestic_total_l_day,
                "ecs_daily_calorific_demand_kwh": dhw_daily_thermal_need_kwh,
            },
            "outdoor_and_pool_l_per_day": {
                "garden_chantiers_c2_c6_drip_l_day": total_garden_water_l,
                "pool_12x6_evaporation_makeup_l_day": evap_liters_day,
            },
            "supply_split_l_per_day": {
                "from_cistern_40m3_l_day": cistern_draw_l_day,
                "from_mains_network_l_day": mains_water_draw_l_day,
                "total_property_consumption_l_day": total_property_water_l_day,
                "rainwater_autonomy_share_pct": water_self_sufficiency_pct,
            },
            "cistern_40m3": {
                "capacity_m3": 40.0,
                "current_volume_m3": cistern_level_m3,
                "current_volume_liters": round(cistern_level_m3 * 1000.0, 0),
                "fill_pct": round(100.0 * cistern_level_m3 / 40.0, 1),
                "rain_harvest_24h_liters": cistern_rain_gain_l,
                "net_daily_balance_liters": cistern_net_delta_l_day,
                "autonomy_days": cistern_autonomy_days,
                "wc_connected_to_cistern": wc_on_rainwater_cistern,
                "recovered_condensates_l_day": round(daikin_condensate_l_day + hexa_condensate_day_l, 2),
            },
        }

        # ======================================================================
        # 5. CITERNE D'ÉLECTRICITÉ (4 Étages Électriques = 163.94 kWh + ECS)
        #    & ÉQUILIBRE TRIPHASÉ LINKY + EDF TEMPO
        # ======================================================================
        tempo_color_u = tempo_color.upper()
        tariffs = {
            "BLUE": {"hp": 0.1654, "hc": 0.1325},
            "WHITE": {"hp": 0.1921, "hc": 0.1536},
            "RED": {"hp": 0.7295, "hc": 0.1615},
        }.get(tempo_color_u, {"hp": 0.1654, "hc": 0.1325})
        active_tariff = tariffs["hc"] if is_hc else tariffs["hp"]

        soc_floor_pct = 65.0 if is_winter_season else 45.0
        overload_shed = ecoflow_ac_out_w >= 2850.0
        ev_router_on = (
            not overload_shed
            and ecoflow_soc_pct >= 80.0
            and ecoflow_pv_w >= 850.0
            and ecoflow_soc_pct > soc_floor_pct
        )
        if not ev_router_on:
            ev_recommended_amps = 0
        elif ecoflow_pv_w >= 2400:
            ev_recommended_amps = 10
        elif ecoflow_pv_w >= 1900:
            ev_recommended_amps = 8
        else:
            ev_recommended_amps = 6

        ev_charge_power_w = ev_recommended_amps * 230.0

        # Bottom-Up Triphasé House Loads (Powercalc + RAMP + BDEW H0 engine across L1/L2/L3)
        appliance_loads = evaluate_instant_appliance_loads(
            timestamp=now,
            occupants=occ,
            outdoor_temp_c=outdoor_temp_c,
            outdoor_humidity_pct=outdoor_humidity_pct,
            cave_temp_c=cave_temp_c,
            solar_elevation_deg=solar["elevation_deg"],
            hvac_daikin_elec_kw=total_hvac_elec_kw,
            ecs_heating_elec_w=ecs_heating_elec_w,
            pool_filtration_hours=filtration_hours,
            ev_router_power_w=ev_charge_power_w,
            atelier_24v_dc_w=hexa_dc_draw_w,
            tempo_color=tempo_color_u,
            smart_tempo_sobriety=smart_tempo_sobriety,
            telework_days_per_week=telework_days_per_week,
        )
        phase_l1_load_w = appliance_loads["phases_gross_w"]["phase_l1_w"]
        phase_l2_load_w = appliance_loads["phases_gross_w"]["phase_l2_w"]
        phase_l3_load_w = appliance_loads["phases_gross_w"]["phase_l3_w"]
        total_house_ac_load_w = appliance_loads["phases_gross_w"]["total_house_ac_w"]

        # EcoFlow STREAM 5000 grid injection (up to 800 W on L1 when above seasonal SoC floor, or HC charging)
        force_hc_charge = is_hc and tempo_color_u in ("RED", "WHITE") and ecoflow_soc_pct < 95.0
        if force_hc_charge:
            ecoflow_grid_exchange_w = 1200.0  # +W = charging from HC grid
        elif ecoflow_soc_pct > soc_floor_pct or ecoflow_pv_w > 200.0:
            target_comp_w = min(800.0, total_house_ac_load_w)
            ecoflow_grid_exchange_w = -target_comp_w  # -W = injecting 800 W max onto L1
        else:
            ecoflow_grid_exchange_w = 0.0

        c4_per_phase_w = citerne_c4_active_w / 3.0
        l1_net_w = round(phase_l1_load_w + ecoflow_grid_exchange_w - c4_per_phase_w, 0)
        l2_net_w = round(phase_l2_load_w - c4_per_phase_w, 0)
        l3_net_w = round(phase_l3_load_w - c4_per_phase_w, 0)
        # Linky 3-phase algebraic vector sum!
        linky_net_algebraic_w = round(l1_net_w + l2_net_w + l3_net_w, 0)
        grid_import_billed_w = max(0.0, linky_net_algebraic_w)
        grid_unbilled_export_w = max(0.0, -linky_net_algebraic_w)
        instant_grid_cost_eur_h = round((grid_import_billed_w / 1000.0) * active_tariff, 4)

        # Stratified "Citerne d'Électricité" capacities & live available kWh
        t1_ecoflow_kwh = round(4.50 * max(0.0, (ecoflow_soc_pct - 10.0) / 90.0), 2)
        t2_ecoworthy_kwh = round(1.26 * (ecoworthy_soc_pct / 100.0), 2)
        t3_outlander_kwh = round(14.00 * max(0.0, (outlander_soc_pct - 20.0) / 80.0), 2)
        t4_sp98_kwh = round(fuel_reserve_liters * 8.9 * 0.27, 2)

        batteries_only_avail_kwh = round(t1_ecoflow_kwh + t2_ecoworthy_kwh + t3_outlander_kwh, 2)
        batteries_only_cap_kwh = 19.76  # 4.50 + 1.26 + 14.00
        total_elec_cistern_avail_kwh = round(batteries_only_avail_kwh + t4_sp98_kwh, 2)
        total_elec_cistern_cap_kwh = 163.94

        # Net power flowing into (+) or out of (-) the Electricity Cistern batteries right now
        ecoflow_batt_net_w = round(
            ecoflow_pv_w
            + (ecoflow_grid_exchange_w if ecoflow_grid_exchange_w > 0 else 0.0)
            - (abs(ecoflow_grid_exchange_w) if ecoflow_grid_exchange_w < 0 else 0.0)
            - ev_charge_power_w,
            0,
        )
        atelier_batt_net_w = round(atelier_pv_w - hexa_dc_draw_w, 0)
        cistern_net_power_flow_w = round(ecoflow_batt_net_w + atelier_batt_net_w + ev_charge_power_w, 0)

        electricity_production = {
            "total_installed_pv_w": total_installed_pv_w,
            "ecoflow_sw60_pv_w": ecoflow_pv_w,
            "ecoflow_pv_installed_kwp": ecoflow_pv_kwp,
            "atelier_ground_pv_w": atelier_pv_w,
            "citerne_c4_3phase_pv_w": citerne_c4_active_w,
            "citerne_c4_potential_w": citerne_c4_potential_w,
            "citerne_c4_enabled": citerne_pv_enabled,
            "villa_roof_max_potential_kw": round(total_roof_pv_potential_kw, 2),
            "mean_performance_ratio_pct": mean_pv_pr_pct,
            "ecoflow_cell_temp_c": pv_ecoflow_detail["cell_temp_c"],
            "pv_arrays_detail": {
                "ecoflow_60sw": pv_ecoflow_detail,
                "atelier_24v": pv_atelier_detail,
                "citerne_c4": pv_c4_detail,
            },
            "consumption_breakdown": appliance_loads,
            "triphase_linky": {
                "phase_l1_vitaux_ecoflow_net_w": l1_net_w,
                "phase_l2_chauffage_daikin_net_w": l2_net_w,
                "phase_l3_piscine_ecs_net_w": l3_net_w,
                "total_house_consumption_w": round(total_house_ac_load_w + hexa_dc_draw_w, 0),
                "incompressible_base_w": appliance_loads["flexibility"]["incompressible_base_w"],
                "flexible_shiftable_w": appliance_loads["flexibility"]["flexible_shiftable_active_w"],
                "max_phase_breaker_pct": appliance_loads["triphase_breaker_diagnostics"]["max_phase_load_pct"],
                "ecoflow_l1_injection_or_charge_w": ecoflow_grid_exchange_w,
                "linky_algebraic_net_w": linky_net_algebraic_w,
                "grid_import_billed_w": grid_import_billed_w,
                "grid_surplus_export_w": grid_unbilled_export_w,
                "self_consumption_instant_pct": round(
                    100.0
                    * min(total_installed_pv_w, max(0.0, total_installed_pv_w - grid_unbilled_export_w))
                    / max(1.0, total_installed_pv_w),
                    1,
                )
                if total_installed_pv_w > 0
                else 100.0,
                "instant_cost_eur_per_h": instant_grid_cost_eur_h,
            },
        }

        electricity_cistern = {
            "total_capacity_kwh": total_elec_cistern_cap_kwh,
            "total_available_kwh": total_elec_cistern_avail_kwh,
            "fill_total_pct": round(100.0 * total_elec_cistern_avail_kwh / total_elec_cistern_cap_kwh, 1),
            "batteries_only_capacity_kwh": batteries_only_cap_kwh,
            "batteries_only_available_kwh": batteries_only_avail_kwh,
            "fill_batteries_only_pct": round(100.0 * batteries_only_avail_kwh / batteries_only_cap_kwh, 1),
            "net_charging_flow_w": cistern_net_power_flow_w,
            "tiers": {
                "tier1_ecoflow_lfp": {
                    "available_kwh": t1_ecoflow_kwh,
                    "capacity_kwh": 4.50,
                    "soc_pct": ecoflow_soc_pct,
                    "tempo_floor_pct": soc_floor_pct,
                    "net_flow_w": ecoflow_batt_net_w,
                },
                "tier2_atelier_24v_pb": {
                    "available_kwh": t2_ecoworthy_kwh,
                    "capacity_kwh": 1.26,
                    "soc_usable_pct": ecoworthy_soc_pct,
                    "voltage_v": ecoworthy_24v_voltage,
                    "net_flow_w": atelier_batt_net_w,
                },
                "tier3_outlander_phev": {
                    "available_kwh": t3_outlander_kwh,
                    "capacity_kwh": 14.00,
                    "soc_pct": outlander_soc_pct,
                    "router_charging_w": ev_charge_power_w,
                    "router_amps": ev_recommended_amps,
                },
                "tier4_sp98_atkinson_batch": {
                    "available_kwh": t4_sp98_kwh,
                    "capacity_kwh": 144.18,
                    "liters_sp98": fuel_reserve_liters,
                },
                "tier5_thermal_ecs_200l": {
                    "stored_kwh_th": ecs_stored_kwh_th,
                    "capacity_kwh_th": 9.65,
                    "temp_c": ecs_tank_temp_c,
                },
            },
            "autonomy_days_zero_sun": {
                "survie_critique_2_5kwh_j": round(total_elec_cistern_avail_kwh / 2.5, 1),
                "confort_resilient_6kwh_j": round(total_elec_cistern_avail_kwh / 6.0, 1),
                "foyer_maitrise_10kwh_j": round(total_elec_cistern_avail_kwh / 10.0, 1),
                "regime_normal_20kwh_j": round(total_elec_cistern_avail_kwh / 20.0, 1),
                "batteries_seules_sans_essence_vitale_j": round(batteries_only_avail_kwh / 2.5, 1),
            },
        }

        filament_safe = 40.0 <= atelier_rh_pct <= 56.0
        resin_ready = filament_safe and atelier_temp_c >= 20.0
        corrosion_risk = atelier_rh_pct >= 65.0

        cave_atelier_state = {
            "outdoor_psychro": psy_ext,
            "atelier_psychro": {**psy_atelier, "temp_c": atelier_temp_c, "rh_pct": atelier_rh_pct},
            "cave_90m2_psychro": {**psy_cave, "temp_c": cave_temp_c, "rh_pct": cave_rh_pct},
            "differential_vent_atelier_on": diff_vent_atelier_allowed,
            "differential_vent_cave_on": diff_vent_cave_allowed,
            "delta_abs_humidity_atelier_gm3": round(
                psy_atelier["abs_humidity_gm3"] - psy_ext["abs_humidity_gm3"], 2
            ),
            "hexa_pro_mode": hexa_mode,
            "hexa_pro_net_thermal_w": hexa_thermal_w,
            "ecoworthy_24v": {
                "bus_voltage_v": ecoworthy_24v_voltage,
                "estimated_soc_pct": ecoworthy_soc_pct,
                "grid_bypass_active": ecoworthy_bypass_grid,
                "dc_draw_w": hexa_dc_draw_w,
                "pv_input_w": atelier_pv_w,
                "in_solar_slot": in_atelier_solar_slot,
            },
            "assets_3d_labs": {
                "filament_fdm_safe": filament_safe,
                "elegoo_resin_print_ready_20c": resin_ready,
                "tooling_corrosion_risk": corrosion_risk,
            },
        }

        ecoflow_microgrid_state = {
            "pv_60deg_sw_2kwp_w": ecoflow_pv_w,
            "citerne_c4_3kwp_potential_w": citerne_c4_potential_w,
            "ecoflow_soc_pct": ecoflow_soc_pct,
            "seasonal_soc_floor_pct": soc_floor_pct,
            "ac_out_power_w": ecoflow_ac_out_w,
            "overload_shedding_active": overload_shed,
            "shelly_ev_router_contactor_on": ev_router_on,
            "recommended_ev_charge_amps": ev_recommended_amps,
            "tempo_color": tempo_color_u,
            "tempo_period": "HC" if is_hc else "HP",
            "active_tariff_eur_kwh": active_tariff,
            "force_night_hc_charge": force_hc_charge,
            "blackout_resilience": {
                "ecoflow_usable_kwh": t1_ecoflow_kwh,
                "outlander_usable_kwh": t3_outlander_kwh,
                "sp98_fuel_liters": fuel_reserve_liters,
                "sp98_convertible_kwh": t4_sp98_kwh,
                "total_mobilizable_kwh": round(t1_ecoflow_kwh + t3_outlander_kwh + t4_sp98_kwh, 2),
                "autonomy_critical_batch_48v_days": round(
                    (t1_ecoflow_kwh + t3_outlander_kwh + t4_sp98_kwh) / 2.5, 1
                ),
                "autonomy_resilient_comfort_days": round(
                    (t1_ecoflow_kwh + t3_outlander_kwh + t4_sp98_kwh) / 6.0, 1
                ),
                "autonomy_v2l_24_7_trap_days": round(
                    (t1_ecoflow_kwh + t3_outlander_kwh + t4_sp98_kwh) / 6.4, 1
                ),
            },
        }

        recommendations = []
        if frost_risk:
            recommendations.append(
                "Alerte gel colline : activer le brassage hors-gel piscine et couper l'arrosage des restanques."
            )
        if not diff_vent_atelier_allowed and psy_ext["abs_humidity_gm3"] > psy_atelier["abs_humidity_gm3"]:
            recommendations.append(
                f"Anti-condensation Atelier : air extérieur ({psy_ext['abs_humidity_gm3']} g/m³) > atelier ({psy_atelier['abs_humidity_gm3']} g/m³) — bloquer la ventilation extérieure."
            )
        if daikin_condensate_l_day >= 2.0:
            recommendations.append(
                f"Dégivrage chauffage Daikin (~{daikin_condensate_l_day} L/j de condensats) : vérifier l'évacuation PVC Ø32 hors saut-de-loup atelier."
            )
        if tempo_color_u == "RED" and not is_hc:
            recommendations.append(
                "Jour ROUGE EDF Tempo (0,7295 €/kWh) : effacement 800 W sur Linky triphasé via Citerne Électrique Étage 1 (EcoFlow) et délestage VE/ECS."
            )
        if cistern_net_power_flow_w > 600:
            recommendations.append(
                f"Excédent solaire (+{cistern_net_power_flow_w:.0f} W nets) en cours de stockage dans la Citerne d'Électricité."
            )

        return {
            "timestamp": now.isoformat(),
            "location": self.loc,
            "weather": {
                "outdoor_temp_c": outdoor_temp_c,
                "outdoor_humidity_pct": outdoor_humidity_pct,
                "wind_speed_kmh": wind_speed_kmh,
                "cloud_cover_pct": cloud_cover_pct,
                "rain_24h_mm": rain_24h_mm,
                "frost_risk_415m": frost_risk,
            },
            "solar": {
                **solar,
                "total_pv_potential_kw": round(total_roof_pv_potential_kw, 2),
                "ecoflow_60deg_sw_2kwp_w": ecoflow_pv_w,
                "atelier_ground_pv_w": atelier_pv_w,
                "citerne_c4_3kwp_w": citerne_c4_potential_w,
                "roof_planes": roof_results,
            },
            "electricity_production": electricity_production,
            "electricity_cistern": electricity_cistern,
            "calorific_model": calorific_model,
            "water_system": water_system,
            "organic_growth": organic_growth_state,
            "thermal": {
                "total_hvac_thermal_kw": round(total_hvac_thermal_kw, 2),
                "total_hvac_elec_kw": round(total_hvac_elec_kw, 2),
                "heat_pump_cop_heat": cop_heat,
                "west_shutters_closed_pct": west_shutters_closed_pct,
                "zones": zones_out,
            },
            "cave_atelier": cave_atelier_state,
            "ecoflow_tempo_ve": ecoflow_microgrid_state,
            "pool": {
                "dimensions_m": f"{pool_cfg['length_m']} × {pool_cfg['width_m']}",
                "volume_m3": pool_vol,
                "water_temp_c": round(pool_water_temp_c, 2),
                "cover_closed": pool_cover_closed,
                "solar_gain_kw": round(q_pool_solar_kw, 2),
                "thermal_loss_kw": round(evap_loss_kw + rad_conv_loss_kw, 2),
                "net_balance_kw": round(pool_net_kw, 2),
                "predicted_water_temp_1h_c": round(pool_water_temp_c + pool_dt_per_h, 3),
                "recommended_filtration_h_per_day": filtration_hours,
                "estimated_evaporation_l_per_day": evap_liters_day,
            },
            "irrigation": {
                "et0_mm_day": et0_mm_day,
                "total_recommended_liters": total_garden_water_l,
                "cistern_40m3": {
                    "current_volume_m3": cistern_level_m3,
                    "fill_pct": round(100.0 * cistern_level_m3 / 40.0, 1),
                    "rain_harvest_24h_liters": cistern_rain_gain_l,
                    "gravity_irrigation_autonomy_days": cistern_autonomy_days,
                },
                "zones": irrigation_out,
            },
            "recommendations": recommendations,
        }

    def simulate_24h_counterfactual(
        self,
        start_time: dt.datetime | None = None,
        mean_outdoor_temp_c: float = 11.0,
        diurnal_swing_c: float = 8.5,
        cloud_cover_pct: float = 15.0,
        pool_water_temp_c: float = 14.5,
        tempo_color: str = "RED",
        ecoflow_pv_kwp: float = 2.0,
        citerne_pv_enabled: bool = False,
        occupants: int = 3,
    ) -> dict[str, Any]:
        """Simulate full 24h coupled trajectories (PV, Heating/Calorific, Water, Electricity Cistern)."""
        t0 = (start_time or dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))).replace(
            minute=0, second=0, microsecond=0
        )

        def run_policy(smart: bool) -> dict[str, Any]:
            z_temps = {z["id"]: float(z["target_temp_c"]) - 0.5 for z in self.model["thermal_zones"]}
            w_temp = pool_water_temp_c
            soc_eco = 75.0
            hvac_kwh = 0.0
            calorific_heating_kwh_th = 0.0
            calorific_solar_passive_kwh_th = 0.0
            calorific_losses_kwh_th = 0.0
            pv_total_kwh = 0.0
            ecoflow_pv_kwh = 0.0
            grid_import_kwh = 0.0
            grid_cost_eur = 0.0
            pool_evap_l = 0.0
            series = []

            for h in range(24):
                ts = t0 + dt.timedelta(hours=h)
                phase = 2.0 * math.pi * ((ts.hour - 15.0) / 24.0)
                t_out = round(mean_outdoor_temp_c + 0.5 * diurnal_swing_c * math.cos(phase), 2)
                sol = solar_position_and_irradiance(
                    ts, self.loc["latitude"], self.loc["longitude"], self.loc["elevation_m"], cloud_cover_pct
                )

                if smart:
                    if t_out >= 23.0 and sol["azimuth_deg"] > 190.0 and sol["ghi_wm2"] > 420.0:
                        shutters = 75.0
                    elif t_out < 14.0 and sol["elevation_deg"] <= 0.0:
                        shutters = 95.0
                    else:
                        shutters = 0.0
                    cover_closed = sol["elevation_deg"] < 8.0
                else:
                    shutters = 0.0
                    cover_closed = False

                snap = self.evaluate_snapshot(
                    timestamp=ts,
                    outdoor_temp_c=t_out,
                    cloud_cover_pct=cloud_cover_pct,
                    west_shutters_closed_pct=shutters,
                    pool_cover_closed=cover_closed,
                    pool_water_temp_c=w_temp,
                    zone_temps_c=z_temps,
                    hvac_enabled=True,
                    ecoflow_soc_pct=soc_eco,
                    tempo_color=tempo_color,
                    ecoflow_pv_kwp=ecoflow_pv_kwp if smart else 0.0,
                    citerne_pv_enabled=citerne_pv_enabled if smart else False,
                    occupants=occupants,
                    wc_on_rainwater_cistern=smart,
                    smart_tempo_sobriety=smart,
                )

                # Dynamic EcoFlow STREAM 5000 battery SoC integration over 1h
                net_eco_w = snap["electricity_cistern"]["tiers"]["tier1_ecoflow_lfp"]["net_flow_w"]
                soc_eco = max(12.0, min(100.0, soc_eco + (net_eco_w / 1000.0) / 5.024 * 100.0))

                hvac_kwh += snap["thermal"]["total_hvac_elec_kw"]
                ib = snap["calorific_model"]["instant_balance_w"]
                calorific_heating_kwh_th += ib["active_heating_total_w"] / 1000.0
                calorific_solar_passive_kwh_th += ib["passive_solar_glazing_w"] / 1000.0
                calorific_losses_kwh_th += ib["total_losses_w"] / 1000.0

                pv_total_kwh += snap["electricity_production"]["total_installed_pv_w"] / 1000.0
                ecoflow_pv_kwh += snap["electricity_production"]["ecoflow_sw60_pv_w"] / 1000.0
                grid_import_kwh += snap["electricity_production"]["triphase_linky"]["grid_import_billed_w"] / 1000.0
                grid_cost_eur += snap["electricity_production"]["triphase_linky"]["instant_cost_eur_per_h"]

                pool_evap_l += snap["pool"]["estimated_evaporation_l_per_day"] / 24.0
                w_temp = snap["pool"]["predicted_water_temp_1h_c"]
                for z in snap["thermal"]["zones"]:
                    z_temps[z["id"]] = z["predicted_temp_1h_c"]

                series.append(
                    {
                        "hour": ts.strftime("%H:%M"),
                        "outdoor_temp_c": t_out,
                        "sejour_temp_c": z_temps["sejour_cuisine"],
                        "atelier_temp_c": z_temps["atelier_30m2"],
                        "hvac_elec_kw": snap["thermal"]["total_hvac_elec_kw"],
                        "pv_installed_kw": round(
                            snap["electricity_production"]["total_installed_pv_w"] / 1000.0, 2
                        ),
                        "grid_import_kw": round(
                            snap["electricity_production"]["triphase_linky"]["grid_import_billed_w"] / 1000.0, 2
                        ),
                        "ecoflow_soc_pct": round(soc_eco, 1),
                        "pool_water_temp_c": round(w_temp, 2),
                    }
                )

            last_ws = snap["water_system"]
            mains_no_pool_l = (
                last_ws["supply_split_l_per_day"]["from_mains_network_l_day"]
                - last_ws["outdoor_and_pool_l_per_day"]["pool_12x6_evaporation_makeup_l_day"]
            )
            return {
                "hvac_elec_kwh": round(hvac_kwh, 2),
                "calorific_heating_kwh_th": round(calorific_heating_kwh_th, 2),
                "calorific_passive_solar_kwh_th": round(calorific_solar_passive_kwh_th, 2),
                "calorific_envelope_losses_kwh_th": round(calorific_losses_kwh_th, 2),
                "pv_installed_kwh": round(pv_total_kwh, 2),
                "ecoflow_2kwp_60sw_kwh": round(ecoflow_pv_kwh, 2),
                "grid_import_kwh": round(grid_import_kwh, 2),
                "grid_cost_24h_eur": round(grid_cost_eur, 2),
                "pool_end_temp_c": round(w_temp, 2),
                "pool_evap_liters": round(pool_evap_l, 1),
                "mains_water_liters_24h": round(mains_no_pool_l + pool_evap_l, 1),
                "cistern_water_liters_24h": last_ws["supply_split_l_per_day"]["from_cistern_40m3_l_day"],
                "hourly": series,
            }

        baseline = run_policy(smart=False)
        smart = run_policy(smart=True)
        saved_kwh = round(baseline["hvac_elec_kwh"] - smart["hvac_elec_kwh"], 2)
        saved_pct = round(100.0 * saved_kwh / max(0.1, baseline["hvac_elec_kwh"]), 1)

        return {
            "start_time": t0.isoformat(),
            "tempo_color": tempo_color.upper(),
            "baseline": baseline,
            "smart_ha_policy": smart,
            "savings": {
                "hvac_kwh_saved_24h": saved_kwh,
                "hvac_pct_saved": saved_pct,
                "grid_kwh_saved_24h": round(baseline["grid_import_kwh"] - smart["grid_import_kwh"], 2),
                "bill_eur_saved_24h": round(baseline["grid_cost_24h_eur"] - smart["grid_cost_24h_eur"], 2),
                "pool_water_saved_liters_24h": round(baseline["pool_evap_liters"] - smart["pool_evap_liters"], 1),
                "mains_water_saved_liters_24h": round(
                    baseline["mains_water_liters_24h"] - smart["mains_water_liters_24h"], 1
                ),
                "pool_temp_gain_c": round(smart["pool_end_temp_c"] - baseline["pool_end_temp_c"], 2),
                "ecoflow_60sw_2kwp_yield_kwh": smart["ecoflow_2kwp_60sw_kwh"],
            },
        }
