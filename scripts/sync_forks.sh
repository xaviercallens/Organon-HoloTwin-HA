#!/usr/bin/env bash
# ==============================================================================
# Clone ou met à jour localement dans external_repos/ les 19 forks GitHub
# sélectionnés pour l'écosystème Jumeau Numérique v4.2 :
#   - Micro-réseau EcoFlow, EDF Tempo, Outlander PHEV, Eco-Worthy 24V & HA 3D
#   - Rendement Solaire PV : pvlib-python, gsee (Renewables.ninja)
#   - Pousse Organique & FAO-56 : pcse (WOFOST/LINTUL3), aquacrop, PyETo, HAsmartirrigation
#   - Consommation Électrique : homeassistant-powercalc, RAMP, oemof-demand (BDEW)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT_DIR="${ROOT_DIR}/external_repos"
mkdir -p "${EXT_DIR}"

declare -a REPOS=(
  # --- Intégrations Matérielles, Domotique HA & Pilotage Énergétique ---
  "tolwi/hassio-ecoflow-cloud"
  "rabits/ha-ef-ble"
  "hekmon/rtetempo"
  "davidusb-geek/emhass"
  "jmcollin78/solar_optimizer"
  "buxtronix/phev2mqtt"
  "dolezsa/thermal_comfort"
  "syssi/esphome-smg-ii"
  "adizanni/floor3d-card"
  "OpenPIV/openpiv-python"
  # --- Rendement Solaire Photovoltaïque & Irradiance ---
  "pvlib/pvlib-python"
  "renewables-ninja/gsee"
  # --- Pousse Organique, Phénologie GDD/LAI & Évapotranspiration FAO-56 ---
  "ajwdewit/pcse"
  "aquacropos/aquacrop"
  "woodcrafty/PyETo"
  "altmenorg/HAsmartirrigation"
  # --- Estimations de Consommation Électrique Bottom-Up & Profils BDEW ---
  "bramstroker/homeassistant-powercalc"
  "RAMP-project/RAMP"
  "oemof/oemof-demand"
)

GH_USER="${GH_USER:-xaviercallens}"

for UPSTREAM in "${REPOS[@]}"; do
  NAME="${UPSTREAM#*/}"
  DEST="${EXT_DIR}/${NAME}"
  FORK_URL="https://github.com/${GH_USER}/${NAME}.git"
  UPSTREAM_URL="https://github.com/${UPSTREAM}.git"

  if [[ -d "${DEST}/.git" ]]; then
    echo "[SYNC] ${NAME} déjà présent -> git pull --ff-only"
    git -C "${DEST}" pull --ff-only || true
  else
    echo "[CLONE] ${FORK_URL} -> ${DEST}"
    if ! git clone --depth 1 "${FORK_URL}" "${DEST}"; then
      git clone --depth 1 "${UPSTREAM_URL}" "${DEST}"
      git -C "${DEST}" remote set-url origin "${FORK_URL}"
    fi
    git -C "${DEST}" remote add upstream "${UPSTREAM_URL}" 2>/dev/null || true
  fi
done

echo "[OK] Les ${#REPOS[@]} dépôts sont synchronisés dans ${EXT_DIR}"
