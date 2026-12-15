# WaterScope

Suivi de la surface d'eau des lacs à partir des images satellite Sentinel-2.

Projet IA – IPSA Bachelor 3 – semestre 3.

## Idée

On n'enregistre aucune image. Sentinel Hub (Statistical API, Copernicus Data Space)
calcule le NDWI à notre place et nous renvoie seulement des statistiques.
On garde ces statistiques dans Elasticsearch et on les affiche dans Kibana.

- NDWI = (B03 - B08) / (B03 + B08)
- un pixel est de l'eau si NDWI > 0
- on ignore les nuages grâce à la couche SCL (on garde les classes 4, 5, 6, 7)
- surface d'eau = fraction d'eau x surface de la zone

## Installation

1. Copier `.env.example` en `.env` et y mettre ses identifiants Copernicus.
2. (la suite arrive aux étapes suivantes)
