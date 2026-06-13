#!/bin/bash
# ══════════════════════════════════════════════════════════════════════
# PROCÉDURE COMPLÈTE — à exécuter dans l'ordre
# ══════════════════════════════════════════════════════════════════════

echo "=== ÉTAPE 1 : Nettoyer les migrations cassées ==="

# Supprimer les entrées cassées du registre Django
docker-compose -f local.yml run --rm api python3 manage.py shell -c "
from django.db import connection
cursor = connection.cursor()
cursor.execute(\"DELETE FROM django_migrations WHERE app='chat' AND name IN ('0003_auto_20260607_2009', '0004_auto_20260607_2011')\")
print('✅ Entrées de migration supprimées')
"

# Supprimer la table avec le mauvais schéma
docker-compose -f local.yml run --rm api python3 manage.py shell -c "
from django.db import connection
cursor = connection.cursor()
cursor.execute('DROP TABLE IF EXISTS chat_driverprofile CASCADE')
print('✅ Table chat_driverprofile supprimée')
"

echo ""
echo "=== ÉTAPE 2 : Supprimer les fichiers de migration cassés ==="
echo "Supprimer MANUELLEMENT ces fichiers :"
echo "  core_apps/chat/migrations/0003_auto_20260607_2009.py"
echo "  core_apps/chat/migrations/0004_auto_20260607_2011.py"
echo ""
read -p "Appuyez sur Entrée une fois les fichiers supprimés..."

echo ""
echo "=== ÉTAPE 3 : Créer la nouvelle migration propre ==="
docker-compose -f local.yml run --rm api python3 manage.py makemigrations chat --name "add_driver_profile_clean"

echo ""
echo "=== ÉTAPE 4 : Appliquer ==="
docker-compose -f local.yml run --rm api python3 manage.py migrate

echo ""
echo "=== ÉTAPE 5 : Vérifier ==="
docker-compose -f local.yml run --rm api python3 manage.py shell -c "
from core_apps.chat.models import DriverProfile
print('✅ DriverProfile OK')
print('   Colonnes:', [f.name for f in DriverProfile._meta.get_fields()])
print('   Profils en base:', DriverProfile.objects.count())
"

echo ""
echo "=== ÉTAPE 6 : Vider le cache Redis ==="
docker-compose -f local.yml run --rm api python3 manage.py shell -c "
from django.core.cache import cache
cache.clear()
print('✅ Cache Redis vidé')
"

echo ""
echo "✅ Terminé ! Redémarrer le serveur."