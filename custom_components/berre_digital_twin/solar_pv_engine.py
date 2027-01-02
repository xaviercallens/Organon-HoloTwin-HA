"""Advanced Photovoltaic Yield & Irradiance Engine v4.2.

Reuses and adapts peer-reviewed analytical models from our forked open-source
repositories in `external_repos/`:
  1. `pvlib/pvlib-python` (BSD-3-Clause, fork `xaviercallens/pvlib-python`):
     - Extraterrestrial normal radiation `dni_extra` (Spencer 1971) & Kasten-Young (1989) air mass
     - Anisotropic sky diffuse transposition `haydavies` (Hay & Davies, 1980)
     - Angular reflection losses `martin_ruiz` & `martin_ruiz_diffuse` (Martin & Ruiz 2001/2013, IEC 61853-3)
     - Wind-cooled cell temperature `faiman` (Faiman 2008, IEC 61853-2) & `sapm_cell` (King/Sandia 2004)
     - Part-load DC/AC inverter efficiency curve `pvwatts` (Dobos, NREL PVWatts v5, 2014)
  2. `renewables-ninja/gsee` (BSD-3-Clause, fork `xaviercallens/gsee`):
     - Low-irradiance & thermal c-Si relative efficiency `huld_relative_efficiency` (Huld et al., 2010)

Zero external runtime dependencies (pure Python `math`), ensuring 100% compatibility
with standalone Home Assistant (HACS) and Docker deployments.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import Any


# Huld et al. (2010) coefficients for modern monocrystalline silicon ('csi-new' from gsee/core/panel.py)
HULD_CSI_NEW = (-0.006756, -0.016444, -0.003015, -0.000045, -0.000043, 0.000005)

# Seasonal Saharan dust / pollen / dry-summer soiling profile for 06390 hills (fraction lost if unwashed)
MONTHLY_BASE_SOILING_PCT = (1.2, 1.5, 2.4, 2.8, 2.2, 2.6, 3.4, 3.6, 2.0, 1.2, 1.0, 1.0)


@dataclass(frozen=True)
class PVArraySpec:
    """Physical specification of a photovoltaic sub-array."""

    array_id: str
    name: str
    peak_kwp: float
    tilt_deg: float
    azimuth_deg: float
    mounting: str = "open_rack"       # 'open_rack' | 'close_roof'
    iam_a_r: float = 0.16             # Martin-Ruiz AR-coated glass angular loss factor
    gamma_pdc_per_c: float = -0.0035  # Modern N-type TOPCon / Mono-PERC temp coeff (-0.35 %/°C)
    inverter_pdc0_kw: float = 2.5     # Nominal MPPT/Inverter DC capacity (kW)
    inverter_eta_nom: float = 0.965   # Nominal inverter/MPPT conversion efficiency
    dc_wiring_mismatch_loss: float = 0.025  # 2.5% DC cabling + module mismatch
    albedo: float = 0.24              # Limestone restanque / Mediterranean ground albedo
    horizon_shade_profile: str = "clear"  # 'clear' | 'olive_canopy_ssw'
    system_age_years: float = 1.0
    annual_degradation_rate: float = 0.0045


def extraterrestrial_dni_spencer(doy: int) -> float:
    """Compute extraterrestrial normal irradiance DNI_extra (W/m2) via Spencer (1971) / pvlib."""
    b = 2.0 * math.pi * (doy - 1) / 365.0
    rover = (
        1.00011
        + 0.034221 * math.cos(b)
        + 0.00128 * math.sin(b)
        + 0.000719 * math.cos(2.0 * b)
        + 0.000077 * math.sin(2.0 * b)
    )
    return 1361.1 * rover


def martin_ruiz_iam_beam(aoi_deg: float, a_r: float = 0.16) -> float:
    """Direct beam Incidence Angle Modifier per `pvlib.iam.martin_ruiz` (Martin & Ruiz 2001/2013)."""
    if abs(aoi_deg) >= 90.0:
        return 0.0
    if a_r <= 0.0:
        raise ValueError("a_r must be positive")
    cos_aoi = max(0.0, math.cos(math.radians(aoi_deg)))
    denom = 1.0 - math.exp(-1.0 / a_r)
    return max(0.0, min(1.0, (1.0 - math.exp(-cos_aoi / a_r)) / denom))


def martin_ruiz_iam_diffuse(tilt_deg: float, a_r: float = 0.16) -> tuple[float, float]:
    """Sky and ground diffuse IAM per `pvlib.iam.martin_ruiz_diffuse` & IEC 61853-3 Sect. 7.2."""
    t_clamped = max(1e-6, min(180.0 - 1e-6, float(tilt_deg)))
    beta = math.radians(t_clamped)
    c1 = 0.4244  # 4 / (3 * pi)
    c2 = 0.5 * a_r - 0.154
    sin_b = math.sin(beta) if t_clamped < 90.0 else math.sin(math.pi - beta)
    trig_sky = sin_b + (math.pi - beta - sin_b) / max(1e-9, 1.0 + math.cos(beta))
    trig_gnd = sin_b + (beta - sin_b) / max(1e-9, 1.0 - math.cos(beta))
    iam_sky = 1.0 - math.exp(-(c1 + c2 * trig_sky) * trig_sky / a_r)
    iam_gnd = 1.0 - math.exp(-(c1 + c2 * trig_gnd) * trig_gnd / a_r)
    return (max(0.0, min(1.0, iam_sky)), max(0.0, min(1.0, iam_gnd)))


def hay_davies_poa_transposition(
    solar: dict[str, float],
    tilt_deg: float,
    azimuth_deg: float,
    doy: int = 172,
    albedo: float = 0.24,
    a_r: float = 0.16,
) -> dict[str, float]:
    """Compute anisotropic POA irradiance components & effective IAM-corrected POA (W/m2).

    Implements `pvlib.irradiance.haydavies` + `pvlib.iam.martin_ruiz`.
    """
    el_deg = float(solar["elevation_deg"])
    if el_deg <= 0.0:
        return {
            "aoi_deg": 90.0,
            "poa_beam_wm2": 0.0,
            "poa_sky_isotropic_wm2": 0.0,
            "poa_sky_circumsolar_wm2": 0.0,
            "poa_ground_wm2": 0.0,
            "poa_global_wm2": 0.0,
            "poa_effective_wm2": 0.0,
            "iam_beam": 0.0,
            "iam_loss_pct": 0.0,
        }

    zen_deg = 90.0 - el_deg
    zen = math.radians(zen_deg)
    tilt = math.radians(tilt_deg)
    d_az = math.radians(float(solar["azimuth_deg"]) - azimuth_deg)

    cos_aoi = math.cos(zen) * math.cos(tilt) + math.sin(zen) * math.sin(tilt) * math.cos(d_az)
    cos_aoi_pos = max(0.0, min(1.0, cos_aoi))
    aoi_deg = math.degrees(math.acos(max(-1.0, min(1.0, cos_aoi))))

    dni = float(solar["dni_wm2"])
    dhi = float(solar["dhi_wm2"])
    ghi = float(solar["ghi_wm2"])
    dni_extra = extraterrestrial_dni_spencer(doy)

    # Direct beam on tilted plane
    poa_beam = dni * cos_aoi_pos

    # Hay & Davies (1980) Anisotropy Index AI and projection ratio Rb
    ai = min(1.0, max(0.0, dni / max(100.0, dni_extra)))
    cos_zen = max(0.01745, math.cos(zen))  # pvlib GH-432 floor at 89 deg
    rb = cos_aoi_pos / cos_zen
    poa_iso = max(0.0, dhi * (1.0 - ai) * 0.5 * (1.0 + math.cos(tilt)))
    poa_circ = max(0.0, dhi * ai * rb)
    poa_sky = poa_iso + poa_circ

    # Ground-reflected irradiance
    poa_ground = max(0.0, ghi * albedo * 0.5 * (1.0 - math.cos(tilt)))
    poa_global = poa_beam + poa_sky + poa_ground

    # Martin-Ruiz IAM on beam (plus circumsolar) and diffuse domes
    iam_b = martin_ruiz_iam_beam(aoi_deg, a_r=a_r)
    iam_sky, iam_gnd = martin_ruiz_iam_diffuse(tilt_deg, a_r=a_r)
    poa_eff = (poa_beam + poa_circ) * iam_b + poa_iso * iam_sky + poa_ground * iam_gnd
    iam_loss_pct = 100.0 * max(0.0, poa_global - poa_eff) / poa_global if poa_global > 1.0 else 0.0

    return {
        "aoi_deg": round(aoi_deg, 2),
        "poa_beam_wm2": round(poa_beam, 1),
        "poa_sky_isotropic_wm2": round(poa_iso, 1),
        "poa_sky_circumsolar_wm2": round(poa_circ, 1),
        "poa_ground_wm2": round(poa_ground, 1),
        "poa_global_wm2": round(poa_global, 1),
        "poa_effective_wm2": round(poa_eff, 1),
        "iam_beam": round(iam_b, 4),
        "iam_loss_pct": round(iam_loss_pct, 2),
    }


def faiman_cell_temperature(
    poa_global_wm2: float,
    temp_air_c: float,
    wind_speed_ms: float = 2.0,
    mounting: str = "open_rack",
) -> float:
    """Compute PV cell operating temperature (°C) using `pvlib.temperature.faiman` + SAPM deltaT.

    - `open_rack` (ground rack / 60° tilted frame): Faiman U0=25.0, U1=6.84 W/(m2·K), cell-back deltaT=2.2°C
    - `close_roof` (Mediterranean canal tiles): U0=20.0, U1=4.50 W/(m2·K), cell-back deltaT=1.5°C
    """
    if poa_global_wm2 <= 0.5:
        return round(temp_air_c, 2)
    ws_module = max(0.3, 0.68 * float(wind_speed_ms))  # 10m meteo wind scaled to array height
    if mounting == "close_roof":
        u0, u1, delta_t = 20.0, 4.50, 1.5
    else:
        u0, u1, delta_t = 25.0, 6.84, 2.2
    t_module = temp_air_c + poa_global_wm2 / (u0 + u1 * ws_module)
    t_cell = t_module + (poa_global_wm2 / 1000.0) * delta_t
    return round(t_cell, 2)


def huld_csi_relative_efficiency(
    poa_effective_wm2: float,
    t_cell_c: float,
    gamma_pdc_per_c: float = -0.0035,
) -> float:
    """Compute low-irradiance + thermal relative module efficiency per `gsee.core.panel` (Huld 2010)."""
    if poa_effective_wm2 <= 1.0:
        return 0.0
    g = max(0.005, poa_effective_wm2 / 1000.0)
    log_g = math.log(g)
    dt_c = t_cell_c - 25.0
    k1, k2, _k3, k4, k5, k6 = HULD_CSI_NEW
    # Blend modern module linear gamma_pdc (-0.35%/°C) with Huld logarithmic low-light curvature
    eff = (
        1.0
        + k1 * log_g
        + k2 * (log_g ** 2)
        + dt_c * (gamma_pdc_per_c + k4 * log_g + k5 * (log_g ** 2))
        + k6 * (dt_c ** 2)
    )
    return max(0.0, min(1.12, eff))


def pvwatts_inverter_ac_power(
    p_dc_w: float,
    p_dc0_w: float,
    eta_inv_nom: float = 0.965,
    eta_inv_ref: float = 0.9637,
) -> tuple[float, float]:
    """Convert DC power (W) to AC/bus output power (W) via `pvlib.inverter.pvwatts` (NREL PVWatts v5)."""
    if p_dc_w <= 0.0 or p_dc0_w <= 0.0:
        return (0.0, 0.0)
    p_ac0 = eta_inv_nom * p_dc0_w
    zeta = p_dc_w / p_dc0_w
    if zeta <= 0.006:
        return (0.0, 0.0)
    eta = (eta_inv_nom / eta_inv_ref) * (-0.0162 * zeta - (0.0059 / zeta) + 0.9858)
    eta = max(0.0, min(eta_inv_nom * 1.01, eta))
    p_ac = min(p_ac0, max(0.0, eta * p_dc_w))
    eff_realized = p_ac / p_dc_w if p_dc_w > 0 else 0.0
    return (round(p_ac, 1), round(eff_realized, 4))


def horizon_shading_factor(
    profile: str,
    solar_elevation_deg: float,
    solar_azimuth_deg: float,
) -> float:
    """Azimuth/elevation-dependent near-shading factor (olive trees & hillside topography)."""
    if solar_elevation_deg <= 0.5:
        return 0.0
    if profile == "olive_canopy_ssw":
        # Partial olive-tree canopy shading on ground-level Atelier 24V array in morning & late afternoon
        if solar_elevation_deg < 16.0:
            return 0.64
        if 235.0 <= solar_azimuth_deg <= 295.0 and solar_elevation_deg < 32.0:
            return 0.76
        return 0.86
    # Clear elevated mounting (60° SW annex / C4 cistern terrace / villa roof)
    if solar_elevation_deg < 7.0:
        return 0.82  # Distant Nice hinterland crest horizon (<7 deg)
    return 0.98


def evaluate_pv_array(
    spec: PVArraySpec,
    solar: dict[str, float],
    outdoor_temp_c: float,
    wind_speed_kmh: float = 9.0,
    doy: int = 172,
    month: int = 6,
    soiling_override_pct: float | None = None,
) -> dict[str, Any]:
    """Run full physical PV conversion chain for a single sub-array."""
    if spec.peak_kwp <= 0.0:
        return {
            "id": spec.array_id,
            "name": spec.name,
            "peak_kwp": 0.0,
            "poa_global_wm2": 0.0,
            "poa_effective_wm2": 0.0,
            "aoi_deg": 90.0,
            "cell_temp_c": round(outdoor_temp_c, 1),
            "shading_factor": 1.0,
            "soiling_loss_pct": 0.0,
            "module_rel_efficiency": 0.0,
            "inverter_efficiency": 0.0,
            "dc_power_w": 0.0,
            "ac_power_w": 0.0,
            "performance_ratio_pct": 0.0,
            "specific_power_w_per_kwp": 0.0,
        }

    trans = hay_davies_poa_transposition(
        solar=solar,
        tilt_deg=spec.tilt_deg,
        azimuth_deg=spec.azimuth_deg,
        doy=doy,
        albedo=spec.albedo,
        a_r=spec.iam_a_r,
    )
    wind_ms = max(0.2, float(wind_speed_kmh) / 3.6)
    t_cell = faiman_cell_temperature(
        poa_global_wm2=trans["poa_global_wm2"],
        temp_air_c=outdoor_temp_c,
        wind_speed_ms=wind_ms,
        mounting=spec.mounting,
    )

    shade_f = horizon_shading_factor(
        spec.horizon_shade_profile,
        float(solar["elevation_deg"]),
        float(solar["azimuth_deg"]),
    )
    soiling_pct = (
        float(soiling_override_pct)
        if soiling_override_pct is not None
        else MONTHLY_BASE_SOILING_PCT[(max(1, min(12, month)) - 1)]
    )
    # Steep 60° tilt self-cleans better in rain than 20-30° panels
    tilt_clean_bonus = 0.75 if spec.tilt_deg >= 50.0 else 1.0
    soiling_f = 1.0 - min(0.25, max(0.0, (soiling_pct * tilt_clean_bonus) / 100.0))

    # Apply shading mainly to beam + circumsolar irradiance
    shaded_eff_wm2 = (
        (trans["poa_beam_wm2"] + trans["poa_sky_circumsolar_wm2"]) * trans["iam_beam"] * shade_f
        + trans["poa_sky_isotropic_wm2"] * (0.5 + 0.5 * shade_f) * 0.95
        + trans["poa_ground_wm2"] * 0.94
    ) * soiling_f

    rel_eff = huld_csi_relative_efficiency(
        poa_effective_wm2=shaded_eff_wm2,
        t_cell_c=t_cell,
        gamma_pdc_per_c=spec.gamma_pdc_per_c,
    )
    age_f = max(0.80, 1.0 - spec.annual_degradation_rate * max(0.0, spec.system_age_years - 1.0))
    wiring_f = 1.0 - spec.dc_wiring_mismatch_loss

    p_dc_w = spec.peak_kwp * 1000.0 * (shaded_eff_wm2 / 1000.0) * rel_eff * age_f * wiring_f
    p_ac_w, inv_eff = pvwatts_inverter_ac_power(
        p_dc_w=p_dc_w,
        p_dc0_w=max(spec.peak_kwp * 1050.0, spec.inverter_pdc0_kw * 1000.0),
        eta_inv_nom=spec.inverter_eta_nom,
    )

    theoretical_stc_w = spec.peak_kwp * 1000.0 * (trans["poa_global_wm2"] / 1000.0)
    pr_pct = 100.0 * p_ac_w / theoretical_stc_w if theoretical_stc_w > 15.0 else 0.0

    return {
        "id": spec.array_id,
        "name": spec.name,
        "peak_kwp": round(spec.peak_kwp, 2),
        "tilt_deg": spec.tilt_deg,
        "azimuth_deg": spec.azimuth_deg,
        "poa_global_wm2": trans["poa_global_wm2"],
        "poa_effective_wm2": round(shaded_eff_wm2, 1),
        "poa_beam_wm2": trans["poa_beam_wm2"],
        "poa_sky_diffuse_wm2": round(trans["poa_sky_isotropic_wm2"] + trans["poa_sky_circumsolar_wm2"], 1),
        "poa_ground_wm2": trans["poa_ground_wm2"],
        "aoi_deg": trans["aoi_deg"],
        "iam_loss_pct": trans["iam_loss_pct"],
        "cell_temp_c": t_cell,
        "thermal_derating_pct": round((rel_eff - 1.0) * 100.0, 2) if shaded_eff_wm2 > 10 else 0.0,
        "shading_factor": round(shade_f, 3),
        "soiling_loss_pct": round(soiling_pct * tilt_clean_bonus, 2),
        "module_rel_efficiency": round(rel_eff, 4),
        "inverter_efficiency": inv_eff,
        "dc_power_w": round(p_dc_w, 1),
        "ac_power_w": round(p_ac_w, 0),
        "performance_ratio_pct": round(min(105.0, pr_pct), 1),
        "specific_power_w_per_kwp": round(p_ac_w / spec.peak_kwp, 1),
    }


def simulate_monthly_pv_yield_kwh(
    spec: PVArraySpec,
    month_idx: int,
    days_in_month: int,
    t_min_c: float,
    t_max_c: float,
    sun_hours_month: float,
    lat_deg: float = 43.818572,
    lon_deg: float = 7.323806,
    elevation_m: float = 414.59,
    wind_speed_kmh: float = 9.5,
    soiling_override_pct: float | None = None,
    solar_fn: Any = None,
) -> dict[str, float]:
    """Integrate hourly PV yield over a representative mid-month day scaled by sun-hours/cloudiness.

    Couples diurnal temperature swing (Faiman cell temp peaking in afternoon when 60° SW peaks!),
    Martin-Ruiz angular reflection, and PVWatts part-load MPPT curve.
    """
    if spec.peak_kwp <= 0.0:
        return {"energy_kwh": 0.0, "specific_yield_kwh_kwp": 0.0, "mean_pr_pct": 0.0, "peak_cell_temp_c": t_max_c}

    if solar_fn is None:
        try:
            from .physics import solar_position_and_irradiance as solar_fn
        except ImportError:
            try:
                from .physics_core import solar_position_and_irradiance as solar_fn
            except ImportError:
                from simulator.physics import solar_position_and_irradiance as solar_fn

    mid_date = dt.datetime(2027, month_idx + 1, 15, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))
    doy = mid_date.timetuple().tm_yday

    # Angström-Prescott bimodal sky mixture: `sun_frac` hours of bright sun + `(1 - sun_frac)` overcast hours
    lat_rad = math.radians(lat_deg)
    decl = 0.409 * math.sin((2.0 * math.pi / 365.0) * doy - 1.39)
    sha = math.acos(max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(decl))))
    daylight_h_day = (24.0 / math.pi) * sha
    sun_frac = min(0.92, max(0.12, (sun_hours_month / days_in_month) / max(1.0, daylight_h_day)))

    t_mean = 0.5 * (t_min_c + t_max_c)
    swing = max(2.0, t_max_c - t_min_c)

    daily_wh = 0.0
    daily_stc_wh = 0.0
    peak_t_cell = t_min_c

    for h in range(24):
        ts = mid_date.replace(hour=h, minute=30)
        phase = 2.0 * math.pi * ((h + 0.5 - 14.5) / 24.0)
        t_amb = t_mean + 0.5 * swing * math.cos(phase)

        sol_clear = solar_fn(ts, lat_deg=lat_deg, lon_deg=lon_deg, elevation_m=elevation_m, cloud_cover_pct=10.0)
        if sol_clear["elevation_deg"] <= 0.5:
            continue
        sol_cloud = solar_fn(ts, lat_deg=lat_deg, lon_deg=lon_deg, elevation_m=elevation_m, cloud_cover_pct=88.0)

        ev_clear = evaluate_pv_array(
            spec=spec,
            solar=sol_clear,
            outdoor_temp_c=t_amb + 1.0,
            wind_speed_kmh=wind_speed_kmh,
            doy=doy,
            month=month_idx + 1,
            soiling_override_pct=soiling_override_pct,
        )
        ev_cloud = evaluate_pv_array(
            spec=spec,
            solar=sol_cloud,
            outdoor_temp_c=max(t_min_c, t_amb - 1.5),
            wind_speed_kmh=wind_speed_kmh * 1.15,
            doy=doy,
            month=month_idx + 1,
            soiling_override_pct=soiling_override_pct,
        )
        daily_wh += sun_frac * ev_clear["ac_power_w"] + (1.0 - sun_frac) * ev_cloud["ac_power_w"]
        poa_mix = sun_frac * ev_clear["poa_global_wm2"] + (1.0 - sun_frac) * ev_cloud["poa_global_wm2"]
        daily_stc_wh += spec.peak_kwp * 1000.0 * (poa_mix / 1000.0)
        peak_t_cell = max(peak_t_cell, ev_clear["cell_temp_c"])

    month_kwh = (daily_wh * days_in_month) / 1000.0
    mean_pr = 100.0 * daily_wh / daily_stc_wh if daily_stc_wh > 50.0 else 0.0
    return {
        "energy_kwh": round(month_kwh, 1),
        "specific_yield_kwh_kwp": round(month_kwh / spec.peak_kwp, 1),
        "mean_pr_pct": round(mean_pr, 1),
        "peak_cell_temp_c": round(peak_t_cell, 1),
    }
