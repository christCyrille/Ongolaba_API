"""
Configuration globale de l'interface Django Admin.
Importé depuis apps.py ou soluce_project/__init__.py
"""
from django.contrib import admin


def configure_admin():
    admin.site.site_header  = '🚀 Soluce — Administration'
    admin.site.site_title   = 'Soluce Admin'
    admin.site.index_title  = 'Tableau de bord administrateur'