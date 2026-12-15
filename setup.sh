#!/bin/bash
# Script de mise en place de l'environnement WaterScope.
# A lancer depuis le dossier du projet :  bash setup.sh
# (sous Windows : dans Git Bash, pas dans PowerShell)

set -e   # le script s'arrête dès qu'une commande échoue

# 1. Docker est-il installé ?
if ! command -v docker > /dev/null; then
    if [ "$(uname)" = "Linux" ]; then
        echo "Installation de Docker..."
        curl -fsSL https://get.docker.com | sh
    else
        echo "Docker n'est pas installé : installe Docker Desktop puis relance ce script."
        exit 1
    fi
fi

# 2. Télécharger et lancer Elasticsearch + Kibana (voir compose.yaml)
docker compose pull elasticsearch kibana
docker compose up -d elasticsearch kibana

# 3. Attendre qu'Elasticsearch réponde
echo "Attente d'Elasticsearch..."
until curl -s http://localhost:9200 > /dev/null; do
    sleep 5
done
echo "Elasticsearch est prêt."

# 4. Environnement virtuel Python + bibliothèques
python -m venv .venv
source .venv/Scripts/activate 2> /dev/null || source .venv/bin/activate
pip install -r requirements.txt

# 5. Fichier .env (identifiants Copernicus)
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Fichier .env créé : mets-y tes identifiants Copernicus."
fi

echo "Environnement prêt : Elasticsearch sur le port 9200, Kibana sur le port 5601."
