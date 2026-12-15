# WaterScope

Suivi de la surface d'eau des lacs à partir des images satellite Sentinel-2.

Projet IA – IPSA Bachelor 3 – semestre 3 – encadrant : Othmane Ansari.

## L'idée

On n'enregistre aucune image. Sentinel Hub (Statistical API, Copernicus Data Space)
calcule le NDWI à notre place et nous renvoie seulement des statistiques.
On garde ces statistiques dans Elasticsearch, puis on les affiche avec Kibana,
une API Flask et un dashboard Streamlit.

```
Sentinel Hub  --->  ingestion.py  --->  Elasticsearch  --->  api.py (Flask)  --->  dashboard.py (Streamlit)
 (satellite)        (sentinel.py)       (waterbody_stats)          |
                                              |                    +--> tests Pytest (faux Elasticsearch)
                                              +--> Kibana (courbe)
```

## La mesure

- NDWI = (B03 - B08) / (B03 + B08). Un pixel est de l'eau si NDWI > 0.
  Le seuil 0,2 du cours ratait une partie de l'eau de Lake Mead, donc on a gardé 0.
- On ignore les nuages avec la couche SCL : on garde les classes 4, 5, 6 et 7.
  Le guide écrit [4, 5, 7], mais la classe 6 est justement l'eau : sans elle, on ignorerait le lac.
- La Statistical API ne donne pas de somme : elle donne la moyenne (`mean`) des pixels,
  qui valent 0 ou 1. Donc **surface d'eau = mean x surface de la zone**.
- On ignore une période si moins de 60 % de la zone est visible (trop de nuages).
- Les surfaces sont en hectares. Le GeoJSON s'écrit en [longitude, latitude].

## Les fichiers

| Fichier | Rôle |
|---|---|
| `setup.sh` | Met en place l'environnement : Docker, Elasticsearch, Kibana, venv Python |
| `compose.yaml` | Les 3 conteneurs : Elasticsearch, Kibana, l'API |
| `Dockerfile` | Construit le conteneur de l'API |
| `es_client.py` | Santé du cluster, création de l'index `waterbody_stats`, CRUD |
| `sentinel.py` | Token Copernicus, evalscript NDWI, appel à la Statistical API |
| `ingestion.py` | Boucle sur les mois de 2022 à 2024 pour Lake Mead, avec logs |
| `api.py` | API Flask : questions 1 à 5 et 8 (lit seulement Elasticsearch) |
| `dashboard.py` | Dashboard Streamlit : carte, chiffres clés, courbe, onglets d'analyse |
| `kibana_setup.py` | Crée la data view `waterbody_stats` dans Kibana |
| `tests/test_api.py` | Tests Pytest de l'API avec des données mock |

## Installation

Il faut Docker Desktop (ouvert) et Git Bash.

```
bash setup.sh                          # dans Git Bash
```

Puis mettre ses identifiants Copernicus dans `.env` (modèle : `.env.example`).
Le fichier `.env` n'est jamais envoyé sur GitHub.

## Utilisation (PowerShell)

```
.venv\Scripts\python es_client.py      # vérifie Elasticsearch (santé + CRUD)
.venv\Scripts\python ingestion.py      # remplit Elasticsearch avec Lake Mead
docker compose up -d --build           # lance l'API sur le port 5000
.venv\Scripts\python -m pytest         # lance les tests
.venv\Scripts\streamlit run dashboard.py
```

## Kibana

```
.venv\Scripts\python kibana_setup.py   # crée la data view waterbody_stats
```

Courbe : http://localhost:5601 > Visualize Library > Create visualization > Lens.
Période « Last 5 years », `timestamp` en abscisse, médiane de `surface_area_hectares`
en ordonnée, type « Line ». La carte du polygone se fait dans Maps (champ `geometry`).

## L'API

| Question | Route |
|---|---|
| Liste des lacs | `GET /api/waterbodies` |
| Fiche d'un lac (nom, polygone) | `GET /api/waterbodies/<id>` |
| Ajouter un lac (lance l'ingestion) | `POST /api/waterbodies` avec `id`, `name`, `geometry`, `annee_debut`, `annee_fin` |
| Q1 Série temporelle | `GET /api/waterbodies/<id>/surface-area?start=2023-01-01&end=2024-12-31` |
| Q2 Actuel vs moyenne du même mois | `GET /api/waterbodies/<id>/vs-historical` |
| Q3 Risque de sécheresse | `GET /api/analytics/drought-risk?threshold=40&months=12` |
| Q4 Changement rapide | `GET /api/analytics/rapid-change?threshold=25&days=30` |
| Q5 Cycle saisonnier | `GET /api/waterbodies/<id>/seasonal-cycle` |
| Q8 Anomalies (avancée) | `GET /api/analytics/anomalies?z=2` |

**Q8** : une mesure est anormale si elle s'éloigne trop de la moyenne du même mois
pour ce lac. L'écart se mesure en z-score = (valeur - moyenne) / écart-type.
C'est une méthode statistique simple, pas un vrai modèle d'apprentissage automatique.
Elle repère surtout des mesures faussées par des nuages ou de l'ombre.

## Sécurité

La sécurité d'Elasticsearch est désactivée : c'est acceptable seulement en local, pour le développement.
