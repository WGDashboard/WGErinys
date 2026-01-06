#!/usr/bin/env python3
"""
Script para agregar claves de traducción faltantes a los archivos JSON
"""

import json
import os

# Nuevas claves para agregar a la sección peer_creation
new_peer_creation_keys_es = {
    "current_config": "*Configuración actual:*",
    "network": "• Red: `{address}`",
    "port_label": "• Puerto: `{port}`",
    "requirements": "*Requisitos:*",
    "req_chars": "• Solo letras, números, guiones y guiones bajos",
    "req_length": "• Máximo 32 caracteres",
    "req_example": "• Ejemplo: `mi-celular`, `laptop-juan`, `servidor-01`",
    "send_now_or_cancel": "Envía el nombre ahora o escribe */cancel* para cancelar.",
    "invalid_name_length": "❌ Nombre inválido. Debe tener máximo 32 caracteres.\\nPor favor, envía un nombre válido o escribe /cancel para cancelar.",
    "invalid_name_chars": "❌ Nombre inválido. Solo se permiten letras, números, guiones y guiones bajos.\\nPor favor, envía un nombre válido o escribe /cancel para cancelar.",
    "invalid_endpoint_format": "❌ Formato de endpoint inválido. Debe ser `dominio:puerto` o `IP:puerto`.\\nPor favor, envía un endpoint válido o escribe /cancel para cancelar.",
    "invalid_port": "❌ Puerto inválido. Debe ser un número entre 1 y 65535.\\nPor favor, envía un endpoint válido o escribe /cancel para cancelar."
}

new_peer_creation_keys_en = {
    "current_config": "*Current configuration:*",
    "network": "• Network: `{address}`",
    "port_label": "• Port: `{port}`",
    "requirements": "*Requirements:*",
    "req_chars": "• Only letters, numbers, hyphens and underscores",
    "req_length": "• Maximum 32 characters",
    "req_example": "• Example: `my-phone`, `laptop-john`, `server-01`",
    "send_now_or_cancel": "Send the name now or type */cancel* to cancel.",
    "invalid_name_length": "❌ Invalid name. Must be maximum 32 characters.\\nPlease send a valid name or type /cancel to cancel.",
    "invalid_name_chars": "❌ Invalid name. Only letters, numbers, hyphens and underscores are allowed.\\nPlease send a valid name or type /cancel to cancel.",
    "invalid_endpoint_format": "❌ Invalid endpoint format. Must be `domain:port` or `IP:port`.\\nPlease send a valid endpoint or type /cancel to cancel.",
    "invalid_port": "❌ Invalid port. Must be a number between 1 and 65535.\\nPlease send a valid endpoint or type /cancel to cancel."
}

# Nuevas claves para validación de schedule jobs
new_schedule_validation_es = {
    "invalid_number": "❌ Valor inválido. Debe ser un número entero (ej: 50).\\nPor favor, envía un número válido o escribe /cancel para cancelar.",
    "invalid_date_format": "❌ Formato de fecha inválido. Debe ser dd/mm/aaaa (ej: 25/12/2025).\\nPor favor, envía una fecha válida o escribe /cancel para cancelar.",
    "invalid_date_value": "❌ Fecha inválida. Asegúrate de que el día, mes y año sean correctos.\\nPor favor, envía una fecha válida o escribe /cancel para cancelar."
}

new_schedule_validation_en = {
    "invalid_number": "❌ Invalid value. Must be an integer (e.g.: 50).\\nPlease send a valid number or type /cancel to cancel.",
    "invalid_date_format": "❌ Invalid date format. Must be dd/mm/yyyy (e.g.: 25/12/2025).\\nPlease send a valid date or type /cancel to cancel.",
    "invalid_date_value": "❌ Invalid date. Make sure the day, month and year are correct.\\nPlease send a valid date or type /cancel to cancel."
}

def update_json_file(filepath, new_keys_peer, new_keys_schedule):
    """Actualiza un archivo JSON con las nuevas claves"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Agregar claves a peer_creation
        if 'peer_creation' in data:
            data['peer_creation'].update(new_keys_peer)
            print(f"  Added {len(new_keys_peer)} keys to peer_creation")
        
        # Agregar claves a schedule
        if 'schedule' in data:
            data['schedule'].update(new_keys_schedule)
            print(f"  Added {len(new_keys_schedule)} keys to schedule")
        
        # Guardar archivo
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        return True
    except Exception as e:
        print(f"  Error: {e}")
        return False

def main():
    print("Actualizando archivos de traduccion...")
    print()
    
    # Actualizar español
    print("Actualizando locales/es.json...")
    if update_json_file('locales/es.json', new_peer_creation_keys_es, new_schedule_validation_es):
        print("  OK Archivo espanol actualizado")
    print()
    
    # Actualizar inglés
    print("Actualizando locales/en.json...")
    if update_json_file('locales/en.json', new_peer_creation_keys_en, new_schedule_validation_en):
        print("  OK Archivo ingles actualizado")
    print()
    
    print("Proceso completado")
    print("Proximo paso: Actualizar handlers.py para usar estas claves")

if __name__ == "__main__":
    main()
