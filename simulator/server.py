#!/usr/bin/env python3
"""Standalone Digital Twin v3.0 HTTP API & Operational Cockpit Server.

Endpoints:
  GET  /              -> Interactive 3D & 5-Pillar Operational Cockpit (web/index.html)
  GET  /api/model     -> Full georeferenced property_twin.json v3.0
  GET  /api/state     -> Real-time physics state (PV, Heating, Calorific RC, Water, Electricity Cistern)
  GET  /api/simulate  -> 24-hour coupled trajectory & counterfactual comparison
  POST /api/ha-sync   -> Bidirectional sync with Home Assistant
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from simulator.physics import BerreDigitalTwinEngine, load_property_model
from simulator.seasonal import run_annual_4seasons_simulation


ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
ENGINE = BerreDigitalTwinEngine(load_property_model())
LIVE_HA_STATE: dict[str, Any] = {
    "outdoor_temp_c": 11.5,
    "outdoor_humidity_pct": 68.0,
    "wind_speed_kmh": 9.0,
    "cloud_cover_pct": 15.0,
    "rain_24h_mm": 0.0,
    "west_shutters_closed_pct": 0.0,
    "pool_cover_closed": True,
    "pool_water_temp_c": 14.5,
    "atelier_temp_c": 15.3,
    "atelier_rh_pct": 55.0,
    "cave_temp_c": 14.5,
    "cave_rh_pct": 66.0,
    "ecoworthy_24v_voltage": 25.6,
    "ecoflow_soc_pct": 78.0,
    "outlander_soc_pct": 85.0,
    "fuel_reserve_liters": 60.0,
    "cistern_level_m3": 32.0,
    "tempo_color": "BLUE",
    "ecoflow_pv_kwp": 2.0,
    "citerne_pv_enabled": False,
    "occupants": 3,
    "ecs_tank_temp_c": 53.0,
    "wc_on_rainwater_cistern": True,
    "zone_temps_c": {},
}


def _qfloat(qs: dict[str, list[str]], key: str, default: float) -> float:
    return float(qs[key][0]) if key in qs else float(default)


def _qbool(qs: dict[str, list[str]], key: str, default: bool) -> bool:
    if key not in qs:
        return default
    return qs[key][0].lower() in ("1", "true", "yes", "on", "closed")


class TwinRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/index.html"):
            data = (WEB_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path.startswith("/assets/"):
            asset_name = Path(parsed.path).name
            asset_file = WEB_DIR / "assets" / asset_name
            if asset_file.exists() and asset_file.is_file():
                mime = "image/png" if asset_file.suffix.lower() == ".png" else "image/jpeg"
                data = asset_file.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        if parsed.path == "/api/simulate-year":
            flat_overrides = {k: v[0] for k, v in qs.items()}
            self._send_json(run_annual_4seasons_simulation(flat_overrides))
            return

        if parsed.path == "/api/model":
            self._send_json(ENGINE.model)
            return

        if parsed.path == "/api/state":
            now = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
            if "hour" in qs:
                hr = float(qs["hour"][0])
                now = now.replace(hour=int(hr) % 24, minute=int((hr - int(hr)) * 60) % 60, second=0)
            if "month" in qs:
                now = now.replace(month=max(1, min(12, int(qs["month"][0]))), day=15)

            setpoint_sejour = float(qs["setpoint"][0]) if "setpoint" in qs else None

            snap = ENGINE.evaluate_snapshot(
                timestamp=now,
                outdoor_temp_c=_qfloat(qs, "temp", LIVE_HA_STATE["outdoor_temp_c"]),
                outdoor_humidity_pct=_qfloat(qs, "humidity", LIVE_HA_STATE["outdoor_humidity_pct"]),
                wind_speed_kmh=_qfloat(qs, "wind", LIVE_HA_STATE["wind_speed_kmh"]),
                cloud_cover_pct=_qfloat(qs, "clouds", LIVE_HA_STATE["cloud_cover_pct"]),
                rain_24h_mm=_qfloat(qs, "rain", LIVE_HA_STATE["rain_24h_mm"]),
                west_shutters_closed_pct=_qfloat(qs, "shutters", LIVE_HA_STATE["west_shutters_closed_pct"]),
                pool_cover_closed=_qbool(qs, "cover", LIVE_HA_STATE["pool_cover_closed"]),
                pool_water_temp_c=_qfloat(qs, "pool_temp", LIVE_HA_STATE["pool_water_temp_c"]),
                atelier_temp_c=_qfloat(qs, "atelier_temp", LIVE_HA_STATE["atelier_temp_c"]),
                atelier_rh_pct=_qfloat(qs, "atelier_rh", LIVE_HA_STATE["atelier_rh_pct"]),
                cave_temp_c=_qfloat(qs, "cave_temp", LIVE_HA_STATE["cave_temp_c"]),
                ecoworthy_24v_voltage=_qfloat(qs, "v24", LIVE_HA_STATE["ecoworthy_24v_voltage"]),
                ecoflow_soc_pct=_qfloat(qs, "ecoflow_soc", LIVE_HA_STATE["ecoflow_soc_pct"]),
                outlander_soc_pct=_qfloat(qs, "phev_soc", LIVE_HA_STATE["outlander_soc_pct"]),
                fuel_reserve_liters=_qfloat(qs, "sp98", LIVE_HA_STATE["fuel_reserve_liters"]),
                cistern_level_m3=_qfloat(qs, "cistern_m3", LIVE_HA_STATE["cistern_level_m3"]),
                tempo_color=qs.get("tempo", [LIVE_HA_STATE["tempo_color"]])[0],
                ecoflow_pv_kwp=_qfloat(qs, "pv_kwp", LIVE_HA_STATE["ecoflow_pv_kwp"]),
                citerne_pv_enabled=_qbool(qs, "c4_pv", LIVE_HA_STATE["citerne_pv_enabled"]),
                occupants=int(_qfloat(qs, "occupants", LIVE_HA_STATE["occupants"])),
                ecs_tank_temp_c=_qfloat(qs, "ecs_temp", LIVE_HA_STATE["ecs_tank_temp_c"]),
                wc_on_rainwater_cistern=_qbool(qs, "wc_rain", LIVE_HA_STATE["wc_on_rainwater_cistern"]),
                heating_setpoint_sejour_c=setpoint_sejour,
                panel_soiling_pct=float(qs["soiling"][0]) if "soiling" in qs else None,
                telework_days_per_week=_qfloat(qs, "telework", 3.0),
                agro_maturity_year=int(_qfloat(qs, "maturity", 3)),
                mulching_drip_efficiency=_qfloat(qs, "mulch", 0.78),
                zone_temps_c=LIVE_HA_STATE["zone_temps_c"],
            )
            self._send_json(snap)
            return

        if parsed.path == "/api/simulate":
            sim = ENGINE.simulate_24h_counterfactual(
                mean_outdoor_temp_c=_qfloat(qs, "temp", LIVE_HA_STATE["outdoor_temp_c"]),
                cloud_cover_pct=_qfloat(qs, "clouds", LIVE_HA_STATE["cloud_cover_pct"]),
                pool_water_temp_c=_qfloat(qs, "pool_temp", LIVE_HA_STATE["pool_water_temp_c"]),
                tempo_color=qs.get("tempo", [LIVE_HA_STATE["tempo_color"]])[0],
                ecoflow_pv_kwp=_qfloat(qs, "pv_kwp", LIVE_HA_STATE["ecoflow_pv_kwp"]),
                citerne_pv_enabled=_qbool(qs, "c4_pv", LIVE_HA_STATE["citerne_pv_enabled"]),
                occupants=int(_qfloat(qs, "occupants", LIVE_HA_STATE["occupants"])),
            )
            self._send_json(sim)
            return

        self._send_json({"error": "Not found", "path": parsed.path}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/ha-sync":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            for key in LIVE_HA_STATE:
                if key != "zone_temps_c" and key in payload:
                    LIVE_HA_STATE[key] = payload[key]
            if isinstance(payload.get("zone_temps_c"), dict):
                LIVE_HA_STATE["zone_temps_c"].update(payload["zone_temps_c"])

            snap = ENGINE.evaluate_snapshot(**LIVE_HA_STATE)
            self._send_json({"status": "synced", "snapshot": snap})
            return

        self._send_json({"error": "Unsupported POST endpoint"}, status=404)

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the Berre-les-Alpes v3.0 3D Digital Twin & REST API.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1, use 0.0.0.0 for LAN/HA)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), TwinRequestHandler)
    print(f"Berre-les-Alpes Digital Twin v4.2 running on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
