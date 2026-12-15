# Mesure de la surface d'eau avec Sentinel Hub (calqué sur le TP Statistical API).
import math
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()   # lit le fichier .env (SH_CLIENT_ID et SH_CLIENT_SECRET)

AUTH_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"

SEUIL_NDWI = 0.0       # pixel = eau si NDWI > 0 (0,2 ratait une partie de l'eau)
VISIBILITE_MIN = 0.6   # on ignore une période si moins de 60 % de la zone est visible

# Evalscript du TP (partie 4) : exécuté sur le serveur, pour chaque pixel
EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B03", "B08", "SCL", "dataMask"] }],
    output: [
      { id: "water",    bands: 1, sampleType: "UINT8" },
      { id: "dataMask", bands: 1 }
    ]
  };
}

function evaluatePixel(s) {
  let ndwi = (s.B03 - s.B08) / (s.B03 + s.B08 + 1e-6);
  let clear = [4, 5, 6, 7].includes(s.SCL);   // végétation, sol nu, eau, non classé
  return {
    water:    [ndwi > SEUIL ? 1 : 0],
    dataMask: [s.dataMask === 1 && clear ? 1 : 0]
  };
}
""".replace("SEUIL", str(SEUIL_NDWI))


# --- 1. Le token (TP partie 2), gardé en mémoire tant qu'il est valable ---
_token = None
_token_fin = 0


def obtenir_token():
    global _token, _token_fin
    if _token is None or time.time() > _token_fin:
        auth_data = {
            "client_id": os.getenv("SH_CLIENT_ID"),
            "client_secret": os.getenv("SH_CLIENT_SECRET"),
            "grant_type": "client_credentials",
        }
        r = requests.post(AUTH_URL, data=auth_data)   # data= : formulaire
        r.raise_for_status()
        reponse = r.json()
        _token = reponse["access_token"]
        _token_fin = time.time() + reponse["expires_in"] - 60   # marge d'1 minute
    return _token


# --- 2. La surface du polygone (TP exercice 3.2) ---
def surface_polygone_hectares(geometry):
    points = geometry["coordinates"][0]      # liste de [longitude, latitude]
    lat_moyenne = sum(p[1] for p in points) / len(points)
    km_par_deg_lat = 111.32
    km_par_deg_lon = 111.32 * math.cos(math.radians(lat_moyenne))

    # Formule du lacet sur les points convertis en km
    somme = 0
    for i in range(len(points) - 1):
        x1, y1 = points[i][0] * km_par_deg_lon, points[i][1] * km_par_deg_lat
        x2, y2 = points[i + 1][0] * km_par_deg_lon, points[i + 1][1] * km_par_deg_lat
        somme += x1 * y2 - x2 * y1
    surface_km2 = abs(somme) / 2
    return surface_km2 * 100                 # 1 km² = 100 hectares


# --- 3. La requête (TP parties 5 et 6) ---
def demander_stats(geometry, date_debut, date_fin):
    payload = {
        "input": {
            "bounds": {"geometry": geometry},
            "data": [{"type": "sentinel-2-l2a", "dataFilter": {"maxCloudCoverage": 30}}],
        },
        "aggregation": {
            "timeRange": {"from": date_debut + "T00:00:00Z", "to": date_fin + "T00:00:00Z"},
            "aggregationInterval": {"of": "P10D"},   # un résultat tous les 10 jours
            "evalscript": EVALSCRIPT,
            "resx": 0.001,   # pixels d'environ 100 m
            "resy": 0.001,
        },
    }
    headers = {"Authorization": f"Bearer {obtenir_token()}", "Content-Type": "application/json"}
    r = requests.post(STATS_URL, headers=headers, json=payload)   # json= : en JSON
    if r.status_code != 200:
        raise Exception(f"Erreur {r.status_code} : {r.text[:300]}")
    return r.json()


# --- 4. Lire la réponse (TP exercice 6.2) ---
def extraire_mesures(reponse, surface_zone_ha):
    mesures = []
    for tranche in reponse["data"]:
        if "error" in tranche:
            continue
        stats = tranche["outputs"]["water"]["bands"]["B0"]["stats"]
        if stats["noDataCount"] == stats["sampleCount"]:     # tout nuageux
            continue
        part_visible = 1 - stats["noDataCount"] / stats["sampleCount"]
        if part_visible < VISIBILITE_MIN:                    # pas assez fiable
            continue
        fraction_eau = stats["mean"]                         # pixels 0 ou 1 -> moyenne = part d'eau
        mesures.append({
            "date": tranche["interval"]["from"][:10],
            "surface_ha": round(fraction_eau * surface_zone_ha, 1),
        })
    return mesures


# --- Tout en une fonction : la surface d'eau d'un lac sur une période ---
def mesurer_surface(geometry, date_debut, date_fin):
    reponse = demander_stats(geometry, date_debut, date_fin)
    return extraire_mesures(reponse, surface_polygone_hectares(geometry))
