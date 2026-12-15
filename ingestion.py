# Ingestion d'un lac codé en dur sur une plage de dates :
# pour chaque mois, on demande la surface à Sentinel Hub et on la range dans Elasticsearch.
# Lancer avec :  python ingestion.py
import logging

from es_client import connexion, creer_index, ajouter_mesure, INDEX
from sentinel import mesurer_surface

# Les logs s'affichent à l'écran ET sont gardés dans le fichier ingestion.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler("ingestion.log", encoding="utf-8"), logging.StreamHandler()],
)

# Le lac (GeoJSON : [longitude, latitude])
LAC_ID = "lake_mead"
LAC_NOM = "Lake Mead"
LAC_POLYGONE = {
    "type": "Polygon",
    "coordinates": [[[-114.8, 35.95], [-114.0, 35.95], [-114.0, 36.55],
                     [-114.8, 36.55], [-114.8, 35.95]]],
}

# La plage de dates : de janvier 2022 à décembre 2024
ANNEE_DEBUT = 2022
ANNEE_FIN = 2024


def ingerer_lac(es, lac_id, nom, polygone, annee_debut, annee_fin):
    total = 0
    for annee in range(annee_debut, annee_fin + 1):          # la boucle (le "scheduler")
        for mois in range(1, 13):
            debut = f"{annee}-{mois:02d}-01"
            fin = f"{annee + 1}-01-01" if mois == 12 else f"{annee}-{mois + 1:02d}-01"
            try:
                mesures = mesurer_surface(polygone, debut, fin)
            except Exception as erreur:
                logging.error(f"{lac_id} {debut} : {erreur}")
                continue
            for m in mesures:
                ajouter_mesure(es, {
                    "waterbody_id": lac_id,
                    "name": nom,
                    "timestamp": m["date"],
                    "surface_area_hectares": m["surface_ha"],
                    "geometry": polygone,
                })
                logging.info(f"{lac_id} {m['date']} : {m['surface_ha']} ha")
            total += len(mesures)
    es.indices.refresh(index=INDEX)
    logging.info(f"Terminé : {total} mesures enregistrées pour {nom}")


if __name__ == "__main__":
    es = connexion()
    creer_index(es)
    ingerer_lac(es, LAC_ID, LAC_NOM, LAC_POLYGONE, ANNEE_DEBUT, ANNEE_FIN)
