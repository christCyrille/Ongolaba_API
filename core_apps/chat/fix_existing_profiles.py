# Script à exécuter UNE FOIS sur le serveur pour corriger les profils existants
# qui ont été créés avec le cookie Django au lieu de identity.session_id
#
# python manage.py shell < fix_existing_profiles.py

from core_apps.chat.models import DriverProfile

print("=== DriverProfile existants (créés avec mauvais session_id) ===")
for p in DriverProfile.objects.all():
    print(f"  session_id: {p.session_id}")
    print(f"  verified  : {p.is_verified}")
    print(f"  photo     : {p.profile_photo.name if p.profile_photo else 'aucune'}")
    print()

print("Ces profils doivent être supprimés si le session_id ne correspond")
print("pas à identity.session_id du mobile.")
print()
print("Vérifiez dans les logs WebSocket quel session_id le chauffeur envoie")
print("(les 8 premiers chars sont loggés, ex: 'd0b82399').")
print()
print("Pour supprimer un profil erroné et laisser le chauffeur recréer le sien :")
print("  DriverProfile.objects.filter(session_id='<mauvais_id>').delete()")