#!/usr/bin/env python3
"""
Script para regenerar los archivos de traducción JSON
Ejecutar este script cuando se agreguen nuevas claves de traducción
"""

import sys
import os

# Agregar el directorio actual al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from i18n import i18n

def regenerate_translations():
    """Regenera los archivos de traducción JSON"""
    print("🔄 Regenerando archivos de traducción...")
    
    # Forzar la recarga de traducciones desde el código
    i18n.translations['es'] = i18n._get_spanish_translations()
    i18n.translations['en'] = i18n._get_english_translations()
    
    # Guardar en archivos JSON
    i18n._save_translation_file('es')
    i18n._save_translation_file('en')
    
    print("✅ Archivos de traducción regenerados correctamente")
    print(f"   - locales/es.json")
    print(f"   - locales/en.json")
    
    # Verificar que las nuevas claves existen
    print("\n🔍 Verificando nuevas claves...")
    test_keys = [
        "schedule.data_limit_button",
        "schedule.expiry_date_button",
        "menu.details_peers",
        "menu.view_restricted",
        "menu.restrict_peer"
    ]
    
    for key in test_keys:
        keys = key.split('.')
        value_es = i18n.translations['es']
        value_en = i18n.translations['en']
        
        try:
            for k in keys:
                value_es = value_es[k]
                value_en = value_en[k]
            print(f"   ✓ {key}: '{value_es}' / '{value_en}'")
        except (KeyError, TypeError):
            print(f"   ✗ {key}: NO ENCONTRADA")
    
    print("\n✅ Proceso completado. Reinicia el bot para aplicar los cambios.")

if __name__ == "__main__":
    regenerate_translations()
