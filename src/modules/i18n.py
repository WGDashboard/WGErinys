"""
Sistema de internacionalización completo para WGDashboard Bot
"""

import json
import os
from typing import Dict, Any, Optional
from .config import DATA_DIR

class I18n:
    """Gestor de traducciones multiidioma completo"""
    
    def __init__(self):
        self.translations = {}
        self.user_languages = {}
        self.language_file = os.path.join(DATA_DIR, "user_languages.json")
        self._load_user_languages()
        self._load_translations()
    
    def _load_user_languages(self):
        """Carga los idiomas guardados por usuario"""
        try:
            if os.path.exists(self.language_file):
                with open(self.language_file, 'r', encoding='utf-8') as f:
                    self.user_languages = json.load(f)
        except Exception as e:
            print(f"Error cargando idiomas de usuario: {e}")
            self.user_languages = {}
    
    def _save_user_languages(self):
        """Guarda los idiomas de usuario en archivo"""
        try:
            with open(self.language_file, 'w', encoding='utf-8') as f:
                json.dump(self.user_languages, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error guardando idiomas de usuario: {e}")
    
    def _load_translations(self):
        """Carga todas las traducciones desde los archivos JSON"""
        translations_dir = os.path.join(os.path.dirname(__file__), "locales")
        
        # Crear directorio si no existe
        os.makedirs(translations_dir, exist_ok=True)
        
        # Idiomas disponibles
        languages = ['es', 'en']
        
        for lang in languages:
            file_path = os.path.join(translations_dir, f"{lang}.json")
            if os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        self.translations[lang] = json.load(f)
                except Exception as e:
                    print(f"Error cargando traducciones {lang}: {e}")
                    # Si hay error, cargar traducciones por defecto
                    if lang == 'es':
                        self.translations[lang] = self._get_spanish_translations()
                    else:
                        self.translations[lang] = self._get_english_translations()
            else:
                # Crear archivo de idioma por defecto
                if lang == 'es':
                    self.translations[lang] = self._get_spanish_translations()
                else:
                    self.translations[lang] = self._get_english_translations()
                
                # Guardar archivo
                self._save_translation_file(lang)
    
    def _save_translation_file(self, lang: str):
        """Guarda las traducciones en archivo JSON"""
        translations_dir = os.path.join(os.path.dirname(__file__), "locales")
        file_path = os.path.join(translations_dir, f"{lang}.json")
        
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(self.translations[lang], f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error guardando traducciones {lang}: {e}")
    
    def _get_spanish_translations(self) -> Dict[str, Any]:
        """Traducciones completas en español"""
        return {
            "commands": {
                "start": "Iniciar",
                "help": "Ayuda",
                "stats": "Estadísticas",
                "configs": "Configuraciones",
                "language": "Idioma"
            },
            
            "welcome": {
                "admin_title": "🤖 *Bienvenido Admin {name}!*",
                "admin_message": "Con este bot puedes gestionar tus configuraciones WireGuard de manera remota.\n\n*Funciones disponibles:*\n• 📡 Ver y gestionar configuraciones\n• 👤 Administrar peers (conectados/desconectados)\n• 🖥 Monitorear estado del sistema\n• ⚡ Ver protocolos habilitados\n• 📊 Estadísticas detalladas\n• ⏰ Schedule Jobs (trabajos programados)\n• 🚫 Gestionar restricciones de peers\n• 👷 Supervisar operadores\n\nSelecciona una opción del menú o usa /help para ver todos los comandos.",
                "operator_title": "👷 *Bienvenido Operador {name}!*",
                "operator_message": "Puedes crear peers temporales para pruebas o acceso limitado.\n\n*Instrucciones:*\n1. Toca el botón '➕ Crear Peer' \n2. Envía un nombre para el peer\n3. El bot creará automáticamente:\n   • Claves WireGuard\n   • IP única\n   • Límite de 1 GB de datos\n   • Expiración en 24 horas\n4. Descarga la configuración\n\n*Límites de operador:*\n• ⏰ 1 peer cada 24 horas\n• 📊 1 GB de datos por peer\n• ⏳ 24 horas de duración"
            },
            
            "menu": {
                "main": "🤖 *Menú Principal*",
                "select_option": "Selecciona una opción:",
                "configurations": "📡 Configuraciones",
                "system_status": "🖥 Estado del Sistema",
                "protocols": "⚡ Protocolos",
                "statistics": "📊 Estadísticas",
                "help": "❓ Ayuda",
                "operators": "👷 Ver Operadores",
                "create_peer": "➕ Crear Peer",
                "back": "⬅️ Volver",
                "refresh": "🔄 Actualizar",
                "details": "📋 Detalles",
                "delete": "🗑 Eliminar",
                "add": "➕ Agregar",
                "restrictions": "🚫 Restricciones",
                "schedule_jobs": "⏰ Schedule Jobs",
                "clean_traffic": "🧹 Limpiar Tráfico",
                "previous": "Anterior",
                "next": "Siguiente"
            },
            
            "system": {
                "status": "🖥 **Estado del Sistema**",
                "connecting": "🔌 Probando conexión con la API...",
                "getting_stats": "📊 Obteniendo estadísticas del sistema...",
                "total_configs": "📡 **Configuraciones totales:** {count}",
                "total_peers": "👥 **Total de peers:** {count}",
                "connected_peers": "✅ **Peers conectados:** {count}",
                "connection_rate": "📶 **Tasa de conexión:** {percent:.1f}%",
                "active_configs": "🔧 **Configuraciones activas:**",
                "port": "puerto {port}",
                "connected": "{connected}/{peers} peers conectados",
                "and_more": "... y {count} configuraciones más",
                "last_update": "🕐 Última actualización: {date}",
                "cpu": "💻 **CPU**: {percent}%",
                "memory": "🧠 **Memoria**: {percent:.1f}% usado",
                "total": "Total: {total} | Disponible: {available}",
                "disks": "💾 **Discos principales:**",
                "network": "📡 **Interfaces de Red:**",
                "wireguard": "🔗 **Interfaces WireGuard:**"
            },
            
            "configurations": {
                "title": "📡 *Configuraciones*",
                "getting": "📡 Obteniendo configuraciones...",
                "page": "Página {current} de {total}",
                "total": "Total: {count} configuraciones",
                "select_config": "Selecciona una configuración para ver más opciones:",
                "detail": "⚙️ *Configuración: {name}*",
                "getting_info": "⚙️ Obteniendo información de {name}...",
                "port": "📡 Puerto: `{port}`",
                "peers": "👥 Peers: *{connected}/{total}* conectados",
                "restricted": "🚫 Restringidos: *{count}* peers",
                "options": "*Opciones disponibles:*",
                "full_details": "📋 Detalles completos: Información detallada de todos los peers",
                "delete_peer": "🗑 Eliminar Peer: Eliminar un peer existente",
                "add_peer": "➕ Agregar Peer: Crear un nuevo peer automáticamente",
                "schedule_jobs": "⏰ Schedule Jobs: Gestionar trabajos programados",
                "restrictions": "🚫 Restricciones: Gestionar peers restringidos",
                "refresh": "🔄 Actualizar: Refrescar información",
                "summary": "📋 Resumen",
                "public_key_label": "Clave Pública"
            },
            
            "menu": {
                "configurations": "📡 Configuraciones",
                "system_status": "🖥 Estado del Sistema",
                "protocols": "⚡ Protocolos",
                "statistics": "📊 Estadísticas",
                "help": "❓ Ayuda",
                "operators": "👷 Ver Operadores",
                "create_peer": "➕ Crear Peer",
                "back": "⬅️ Volver",
                "main": "🏠 Menú Principal",
                "refresh": "🔄 Actualizar",
                "next": "Siguiente",
                "previous": "Anterior",
                "schedule_jobs": "⏰ Schedule Jobs",
                "restrictions": "🚫 Restricciones",
                "clean_traffic": "🧹 Limpiar Tráfico",
                "details_peers": "📋 Detalles Peers",
                "view_restricted": "👥 Ver Restringidos",
                "restrict_peer": "🔒 Restringir Peer"
            },
            
            "peers": {
                "title": "👥 *Peers*",
                "getting": "Obteniendo peers...",
                "no_peers": "⚠️ No hay peers para eliminar en {config}",
                "delete_title": "🗑 *Eliminar Peer - {config}*",
                "delete_select": "Selecciona el peer que deseas eliminar:",
                "confirm_delete": "⚠️ *Confirmar eliminación*",
                "confirm_delete_message": "¿Estás seguro de que deseas eliminar este peer?",
                "config": "Configuración: {config}",
                "public_key": "Clave pública: `{key}...`",
                "irreversible": "⚠️ *Esta acción no se puede deshacer.*",
                "list": "👥 *Peers de {config}*",
                "connected": "Conectados: {connected}/{total}",
                "select": "Selecciona un peer para ver detalles:",
                "details": "📋 Detalles de Peers - {config}",
                "page": "Página {current} de {total}",
                "showing": "Mostrando peers {start}-{end} de {total}",
                "add": "➕ Agregar Peer",
                "delete": "🗑 Eliminar Peer"
            },
            
            "schedule": {
                "title": "⏰ *Schedule Jobs - {config}*",
                "getting_peers": "⏰ Obteniendo peers de {config}...",
                "total_peers": "Total peers: {count}",
                "select_peer": "Selecciona un peer para gestionar sus Schedule Jobs:",
                "for_peer": "⏰ Schedule Jobs para {peer}",
                "getting_peer_info": "⏰ Obteniendo información del peer...",
                "active_jobs": "Jobs activos: {count}",
                "no_jobs": "ℹ️ *No hay jobs programados activos.*",
                "add_new": "Agregar nuevo Job:",
                "data_limit": "📊 Límite de datos (GB)",
                "data_limit_button": "📊 Límite de datos",
                "expiry_date": "📅 Fecha de expiración",
                "expiry_date_button": "📅 Fecha de expiración",
                "delete_job": "🗑 Eliminar Job",
                "delete_this": "🗑 Eliminar este Job",
                "add_new_button": "➕ Agregar Nuevo Job",
                "delete_one_button": "🗑 Eliminar un Job",
                "invalid_number": "❌ Valor inválido. Debe ser un número entero (ej: 50).\\nPor favor, envía un número válido o escribe /cancel para cancelar.",
                "invalid_date_format": "❌ Formato de fecha inválido. Debe ser dd/mm/aaaa (ej: 25/12/2025).\\nPor favor, envía una fecha válida o escribe /cancel para cancelar.",
                "invalid_date_value": "❌ Fecha inválida. Asegúrate de que el día, mes y año sean correctos.\\nPor favor, envía una fecha válida o escribe /cancel para cancelar.",
                "config_label": "Configuración:",
                "peer_label": "Peer:",
                "back_list": "⬅️ Volver a Lista",
                "update": "🔄 Actualizar",
                "add_data_title": "⏰ <b>Agregar límite de datos para {peer}</b>",
                "add_data_msg": "Ingresa la cantidad de <b>GB</b> para el límite de datos:",
                "add_data_example": "<b>Ejemplo:</b> <code>50</code> para 50 GB de límite",
                "add_data_auto": "El bot creará automáticamente un Schedule Job RESTRICT con total_data.",
                "send_cancel": "Envía el valor ahora o escribe /cancel para cancelar.",
                "cancel_button": "⬅️ Cancelar",
                "add_date_title": "⏰ <b>Agregar fecha de expiración para {peer}</b>",
                "add_date_msg": "Ingresa la <b>fecha</b> para la expiración:",
                "add_date_format": "<b>Formato:</b> dd/mm/aaaa (ej: <code>25/12/2025</code>)",
                "add_date_auto": "El bot creará automáticamente un Schedule Job RESTRICT con date."
            },

            "input": {
                "invalid_name_length": "❌ Nombre inválido. Debe tener máximo 32 caracteres.\\nPor favor, envía un nombre válido o escribe /cancel para cancelar.",
                "invalid_name_chars": "❌ Nombre inválido. Solo se permiten letras, números, guiones y guiones bajos.\\nPor favor, envía un nombre válido o escribe /cancel para cancelar.",
                "name_accepted": "✅ Nombre aceptado: *{name}*",
                "send_endpoint": "🌐 Ahora envía el *endpoint* para este peer:",
                "endpoint_format": "*Formato:* `dominio.com:51820` o `IP:PUERTO`",
                "endpoint_examples": "*Ejemplos:*\n• `vpn.midominio.com:51820`\n• `192.168.1.100:51820`\n• `servidor-vpn.com:443`",
                "send_cancel": "Envía el endpoint ahora o escribe */cancel* para cancelar.",
                "invalid_endpoint": "❌ Formato de endpoint inválido. Debe ser `dominio:puerto` o `IP:puerto`.\\nPor favor, envía un endpoint válido o escribe /cancel para cancelar.",
                "invalid_port": "❌ Puerto inválido. Debe ser un número entre 1 y 65535.\\nPor favor, envía un endpoint válido o escribe /cancel para cancelar.",
                "creation_cancel": "✅ Creación de peer cancelada.",
                "schedule_cancel": "✅ Configuración de Schedule Job cancelada.",
                "operation_cancel_user": "✅ Operación cancelada.",
                "operation_cancel_admin": "✅ Operación cancelada. Usa /start para volver al menú principal.",
                "operators_buttons_only": "❌ Los operadores solo pueden usar los botones del menú.\n\nPor favor, usa /start para ver el menú de opciones.",
                "unknown_command": "No entiendo ese comando. Usa /help para ver los comandos disponibles o selecciona una opción del menú.\n\nTambién puedes usar /cancel si tienes una operación en curso.",
                "schedule_error": "❌ Error en la configuración del Schedule Job. Por favor, cancela e intenta nuevamente.",
                "peer_not_found": "❌ No se pudo encontrar la información del peer",
                "creating_job": "⏰ Creando Schedule Job...",
                "job_created_title": "✅ <b>Schedule Job creado correctamente</b>",
                "job_created_msg": "El peer será restringido cuando se alcance el límite o la fecha.",
                "back_schedule": "⬅️ Volver a Schedule Jobs",
                "add_another": "➕ Agregar otro Job",
                "field": "Campo:",
                "value": "Valor:"
            },
            
            "restrictions": {
                "title": "🚫 *Restricciones - {config}*",
                "select_option": "Selecciona una opción para gestionar restricciones:",
                "restricted": "👥 Restringidos",
                "restrict_peer": "🔒 Restringir Peer",
                "restricted_list": "🚫 *Peers Restringidos - {config}*",
                "getting_restricted": "👥 Obteniendo peers restringidos...",
                "available_list": "🔒 *Restringir Peer - {config}*",
                "getting_unrestricted": "🔒 Obteniendo peers...",
                "confirm_remove": "⚠️ *Confirmar Quitar Restricción*",
                "confirm_restrict": "⚠️ *Confirmar Restricción de Peer*",
                "removing": "🔓 Quitando restricción...",
                "restricting": "🔒 Restringiendo peer...",
                "finding_info": "🔍 Buscando información del peer..."
            },
            
            "traffic": {
                "title": "🧹 *Limpiar Tráfico - {config}*",
                "getting_peers": "🧹 Obteniendo peers de {config}...",
                "total_peers": "📊 Total peers: {count}",
                "select_peer": "Selecciona un peer para resetear su contador de datos:",
                "confirm": "⚠️ *Confirmar Limpiar Tráfico*",
                "current_data": "📊 Datos actuales:",
                "received": "⬇️ Recibido: {value}",
                "sent": "⬆️ Enviado: {value}",
                "total": "📊 Total: {value}",
                "confirm_message": "¿Estás seguro de que deseas resetear el contador de tráfico para este peer?",
                "irreversible": "Esta acción no se puede deshacer y pondrá los contadores de transferencia a cero.",
                "resetting": "🧹 Reseteando contador de datos..."
            },
            
            "operators": {
                "title": "👷 *Información de Operadores*",
                "getting_info": "👷 Obteniendo información de operadores...",
                "summary": "📊 **Resumen General**",
                "total_operators": "👷 Operadores: {count}",
                "total_peers": "📈 Total peers creados: {count}",
                "last_update": "📅 Última actualización: {date}",
                "detailed": "📋 **Información Detallada de Operadores**",
                "getting_detailed": "📋 Obteniendo información detallada de operadores...",
                "operator_name": "Operador {number}",
                "peers_created": "Peers creados"
            },
            
            "errors": {
                "access_denied": "❌ *Acceso restringido*\n\nEsta función solo está disponible para administradores.",
                "connection_error": "❌ *Error de conexión*\n{message}",
                "api_error": "❌ Error: {message}",
                "no_configs": "⚠️ No hay configuraciones WireGuard disponibles",
                "no_peers": "⚠️ No hay peers en {config}",
                "no_restricted": "✅ *No hay peers restringidos*\n\nTodos los peers tienen acceso normal.",
                "all_restricted": "ℹ️ *Todos los peers están restringidos*\n\nNo hay peers disponibles.",
                "invalid_index": "❌ Índice de peer inválido",
                "no_public_key": "❌ No se pudo obtener la clave pública",
                "no_operators": "ℹ️ No hay operadores registrados en el sistema."
            },
            
            "success": {
                "connection_ok": "✅ *Conexión exitosa*\nLa API de WGDashboard responde correctamente.",
                "restriction_removed": "✅ *Restricción quitada correctamente*\n\nPeer: {peer_name}\nAhora puede conectarse.",
                "peer_restricted": "✅ *Peer restringido correctamente*\n\nPeer: {peer_name}\nYa no podrá conectarse.",
                "peer_deleted": "✅ *Peer eliminado correctamente*\n\nEl peer ha sido eliminado de {config_name}.",
                "data_reset": "✅ *Contador de datos reseteado*\n\nPeer: {peer_name}\nConfiguración: {config_name}\n\nEl contador de datos ha sido puesto a cero.",
                "job_created": "✅ *Schedule Job creado correctamente*",
                "job_deleted": "✅ *Schedule Job eliminado correctamente*",
                "peer_created": "✅ *Peer '{name}' creado correctamente*"
            },
            
            "language": {
                "change": "🌐 Cambiar Idioma",
                "select": "🌐 *Selecciona tu idioma:*",
                "changed": "✅ Idioma cambiado a {language}",
                "spanish": "🇪🇸 Español",
                "english": "🇬🇧 Inglés"
            },
            
            "help": {
                "admin": "📚 *Ayuda para Administradores*\n\n*Comandos principales:*\n/start - Iniciar el bot y mostrar menú\n/help - Mostrar esta ayuda\n/stats - Estadísticas del sistema\n/configs - Listar configuraciones\n\n*Funciones completas:*\n• Gestionar todas las configuraciones WireGuard\n• Ver, crear, eliminar peers\n• Monitorear sistema\n• Gestionar schedule jobs\n• Controlar restricciones\n• Supervisar operadores",
                "operator": "📚 *Ayuda para Operadores*\n\n*Tu función:*\n1. *Crear Peer Temporal:*\n   - Usa el botón '➕ Crear Peer'\n   - Proporciona un nombre\n   - El bot genera automáticamente:\n     • Claves WireGuard\n     • IP única\n     • Límite de 1 GB de datos\n     • Expiración en 24 horas\n   - Descarga el archivo .conf\n\n*Límites:*\n• ⏰ Solo 1 peer cada 24 horas\n• 📊 1 GB de datos por peer\n• ⏳ 24 horas de duración\n\n*Comandos:*\n/start - Menú principal\n/help - Esta ayuda"
            },
            
            "actions": {
                "yes": "✅ Sí",
                "no": "❌ No",
                "confirm": "Confirmar",
                "cancel": "Cancelar",
                "delete": "Eliminar",
                "remove_restriction": "Quitar Restricción",
                "restrict": "Restringir",
                "clean_traffic": "Limpiar Tráfico",
                "download": "📥 Descargar",
                "back_to_config": "⬅️ Volver a Configuración",
                "try_again": "🔄 Intentar de nuevo",
                "view_list": "📋 Ver lista",
                "update_list": "🔄 Actualizar lista",
                "main_menu": "🏠 Menú principal"
            },
            
            "protocols": {
                "title": "⚡ *Protocolos habilitados*",
                "getting": "⚡ Obteniendo protocolos...",
                "wg": "✅ WG - WireGuard estándar",
                "awg": "⚙️ AWG - WireGuard avanzado",
                "notes": "*Notas:*\n- *WG*: WireGuard estándar\n- *AWG*: WireGuard avanzado"
            },
            
        "peer_creation": {
                "add_peer": "➕ *Agregar Peer a {config}*",
                "send_name": "Por favor, envía el *nombre* para el nuevo peer:",
                "name_accepted": "✅ Nombre aceptado: *{name}*",
                "send_endpoint": "🌐 Ahora envía el *endpoint* para este peer:",
                "endpoint_format": "*Formato:* `dominio.com:51820` o `IP:PUERTO`",
                "endpoint_examples": "*Ejemplos:*\n• `vpn.midominio.com:51820`\n• `192.168.1.100:51820`\n• `servidor-vpn.com:443`",
                "generating": "⚙️ Generando peer '{name}' para {config}...",
                "sending_data": "📡 Enviando datos a WGDashboard...",
                "limits_configured": "⏰ Configurando límites automáticos..."
            },
            
            "operator": {
                 "template_caption": "📄 Plantilla de configuración para {peer_name}",
                 "template_generated_title": "📄 *Plantilla generada para {peer_name}*",
                 "template_generated_body": "Se ha enviado una plantilla de configuración.\n\n*Información incluida:*\n• IP: `{allowed_ip}`\n• DNS: `{dns}`\n• Endpoint: `{endpoint_host}:{endpoint_port}`\n• Clave pública del servidor: `{server_public_key}...`\n\n*Para completar:*\n1. Contacta al administrador para obtener la clave privada\n2. Reemplaza `[TU_CLAVE_PRIVADA_AQUÍ]`\n3. Guarda el archivo como `{peer_name}.conf`\n4. Importa en tu cliente WireGuard\n\n*Nota:* Este peer tiene límites automáticos de 1GB/24h.",
                 "default_name": "Operador"
            },

            "schedule": {
                "delete_this": "🗑 Eliminar este Job",
                "add_new_button": "➕ Agregar Nuevo Job",
                "delete_one_button": "🗑 Eliminar un Job"
            },
            
            "restrictions": {
                "select_peer_unrestrict": "Selecciona un peer para quitar restricción:",
                "select_peer_restrict": "Selecciona un peer para restringir:"
            }
        }
    
    def _get_english_translations(self) -> Dict[str, Any]:
        """Complete English translations"""
        return {
            "commands": {
                "start": "Start",
                "help": "Help",
                "stats": "Statistics",
                "configs": "Configurations",
                "language": "Language"
            },
            
            "welcome": {
                "admin_title": "🤖 *Welcome Admin {name}!*",
                "admin_message": "With this bot you can manage your WireGuard configurations remotely.\n\n*Available functions:*\n• 📡 View and manage configurations\n• 👤 Manage peers (connected/disconnected)\n• 🖥 Monitor system status\n• ⚡ View enabled protocols\n• 📊 Detailed statistics\n• ⏰ Schedule Jobs (scheduled tasks)\n• 🚫 Manage peer restrictions\n• 👷 Supervise operators\n\nSelect an option from the menu or use /help to see all commands.",
                "operator_title": "👷 *Welcome Operator {name}!*",
                "operator_message": "You can create temporary peers for testing or limited access.\n\n*Instructions:*\n1. Tap the '➕ Create Peer' button\n2. Send a name for the peer\n3. The bot will automatically create:\n   • WireGuard keys\n   • Unique IP\n   • 1 GB data limit\n   • 24 hour expiration\n4. Download the configuration\n\n*Operator limits:*\n• ⏰ 1 peer every 24 hours\n• 📊 1 GB data per peer\n• ⏳ 24 hours duration"
            },
            
            "menu": {
                "main": "🤖 *Main Menu*",
                "select_option": "Select an option:",
                "configurations": "📡 Configurations",
                "system_status": "🖥 System Status",
                "protocols": "⚡ Protocols",
                "statistics": "📊 Statistics",
                "help": "❓ Help",
                "operators": "👷 View Operators",
                "create_peer": "➕ Create Peer",
                "back": "⬅️ Back",
                "refresh": "🔄 Refresh",
                "details": "📋 Details",
                "delete": "🗑 Delete",
                "add": "➕ Add",
                "restrictions": "🚫 Restrictions",
                "schedule_jobs": "⏰ Schedule Jobs",
                "clean_traffic": "🧹 Clean Traffic",
                "previous": "Previous",
                "next": "Next"
            },
            
            "system": {
                "status": "🖥 **System Status**",
                "connecting": "🔌 Testing connection to API...",
                "getting_stats": "📊 Getting system statistics...",
                "total_configs": "📡 **Total configurations:** {count}",
                "total_peers": "👥 **Total peers:** {count}",
                "connected_peers": "✅ **Connected peers:** {count}",
                "connection_rate": "📶 **Connection rate:** {percent:.1f}%",
                "active_configs": "🔧 **Active configurations:**",
                "port": "port {port}",
                "connected": "{connected}/{peers} peers connected",
                "and_more": "... and {count} more configurations",
                "last_update": "🕐 Last update: {date}",
                "cpu": "💻 **CPU**: {percent}%",
                "memory": "🧠 **Memory**: {percent:.1f}% used",
                "total": "Total: {total} | Available: {available}",
                "disks": "💾 **Main Disks:**",
                "network": "📡 **Network Interfaces:**",
                "wireguard": "🔗 **WireGuard Interfaces:**"
            },
            
            "configurations": {
                "title": "📡 *Configurations*",
                "getting": "📡 Getting configurations...",
                "page": "Page {current} of {total}",
                "total": "Total: {count} configurations",
                "select_config": "Select a configuration to see more options:",
                "detail": "⚙️ *Configuration: {name}*",
                "getting_info": "⚙️ Getting information for {name}...",
                "port": "📡 Port: `{port}`",
                "peers": "👥 Peers: *{connected}/{total}* connected",
                "restricted": "🚫 Restricted: *{count}* peers",
                "options": "*Available options:*",
                "full_details": "📋 Full details: Detailed information of all peers",
                "delete_peer": "🗑 Delete Peer: Delete an existing peer",
                "add_peer": "➕ Add Peer: Create a new peer automatically",
                "schedule_jobs": "⏰ Schedule Jobs: Manage scheduled jobs",
                "restrictions": "🚫 Restrictions: Manage restricted peers",
                "refresh": "🔄 Update: Refresh information",
                "summary": "📋 Summary",
                "public_key_label": "Public Key"
            },
            
            "menu": {
                "configurations": "📡 Configurations",
                "system_status": "🖥 System Status",
                "protocols": "⚡ Protocols",
                "statistics": "📊 Statistics",
                "help": "❓ Help",
                "operators": "👷 View Operators",
                "create_peer": "➕ Create Peer",
                "back": "⬅️ Back",
                "main": "🏠 Main Menu",
                "refresh": "🔄 Refresh",
                "next": "Next",
                "previous": "Previous",
                "schedule_jobs": "⏰ Schedule Jobs",
                "restrictions": "🚫 Restrictions",
                "clean_traffic": "🧹 Clean Traffic",
                "details_peers": "📋 Peer Details",
                "view_restricted": "👥 View Restricted",
                "restrict_peer": "🔒 Restrict Peer"
            },
            
            "peers": {
                "title": "👥 *Peers*",
                "getting": "Getting peers...",
                "no_peers": "⚠️ No peers to delete in {config}",
                "delete_title": "🗑 *Delete Peer - {config}*",
                "delete_select": "Select the peer you want to delete:",
                "confirm_delete": "⚠️ *Confirm deletion*",
                "confirm_delete_message": "Are you sure you want to delete this peer?",
                "config": "Configuration: {config}",
                "public_key": "Public key: `{key}...`",
                "irreversible": "⚠️ *This action cannot be undone.*",
                "list": "👥 *Peers of {config}*",
                "connected": "Connected: {connected}/{total}",
                "select": "Select a peer to view details:",
                "details": "📋 Peer Details - {config}",
                "page": "Page {current} of {total}",
                "showing": "Showing peers {start}-{end} of {total}",
                "add": "➕ Add Peer",
                "delete": "🗑 Delete Peer"
            },
            
            "schedule": {
                "title": "⏰ *Schedule Jobs - {config}*",
                "getting_peers": "⏰ Getting peers from {config}...",
                "total_peers": "Total peers: {count}",
                "select_peer": "Select a peer to manage its Schedule Jobs:",
                "for_peer": "⏰ Schedule Jobs for {peer}",
                "getting_peer_info": "⏰ Getting peer information...",
                "active_jobs": "Active jobs: {count}",
                "no_jobs": "ℹ️ *No active scheduled jobs.*",
                "add_new": "Add new Job:",
                "data_limit": "📊 Data limit (GB)",
                "data_limit_button": "📊 Data limit",
                "expiry_date": "📅 Expiry date",
                "expiry_date_button": "📅 Expiry date",
                "delete_job": "🗑 Delete Job",
                "delete_this": "🗑 Delete this Job",
                "add_new_button": "➕ Add New Job",
                "delete_one_button": "🗑 Delete a Job",
                "invalid_number": "❌ Invalid value. Must be an integer (e.g.: 50).\\nPlease send a valid number or type /cancel to cancel.",
                "invalid_date_format": "❌ Invalid date format. Must be dd/mm/yyyy (e.g.: 25/12/2025).\\nPlease send a valid date or type /cancel to cancel.",
                "invalid_date_value": "❌ Invalid date. Make sure the day, month and year are correct.\\nPlease send a valid date or type /cancel to cancel.",
                "config_label": "Configuration:",
                "peer_label": "Peer:",
                "back_list": "⬅️ Back to List",
                "update": "🔄 Update",
                "add_data_title": "⏰ <b>Add data limit for {peer}</b>",
                "add_data_msg": "Enter the amount of <b>GB</b> for the data limit:",
                "add_data_example": "<b>Example:</b> <code>50</code> for 50 GB limit",
                "add_data_auto": "The bot will automatically create a RESTRICT Schedule Job with total_data.",
                "send_cancel": "Send the value now or type /cancel to cancel.",
                "cancel_button": "⬅️ Cancel",
                "add_date_title": "⏰ <b>Add expiry date for {peer}</b>",
                "add_date_msg": "Enter the <b>date</b> for expiration:",
                "add_date_format": "<b>Format:</b> dd/mm/yyyy (e.g.: <code>25/12/2025</code>)",
                "add_date_auto": "The bot will automatically create a RESTRICT Schedule Job with date."
            },

            "input": {
                "invalid_name_length": "❌ Invalid name. Must be maximum 32 characters.\\nPlease send a valid name or type /cancel to cancel.",
                "invalid_name_chars": "❌ Invalid name. Only letters, numbers, hyphens and underscores are allowed.\\nPlease send a valid name or type /cancel to cancel.",
                "name_accepted": "✅ Name accepted: *{name}*",
                "send_endpoint": "🌐 Now send the *endpoint* for this peer:",
                "endpoint_format": "*Format:* `domain.com:51820` or `IP:PORT`",
                "endpoint_examples": "*Examples:*\n• `vpn.mydomain.com:51820`\n• `192.168.1.100:51820`\n• `vpn-server.com:443`",
                "send_cancel": "Send the endpoint now or type */cancel* to cancel.",
                "invalid_endpoint": "❌ Invalid endpoint format. Must be `domain:port` or `IP:port`.\\nPlease send a valid endpoint or type /cancel to cancel.",
                "invalid_port": "❌ Invalid port. Must be a number between 1 and 65535.\\nPlease send a valid endpoint or type /cancel to cancel.",
                "creation_cancel": "✅ Peer creation canceled.",
                "schedule_cancel": "✅ Schedule Job configuration canceled.",
                "operation_cancel_user": "✅ Operation canceled.",
                "operation_cancel_admin": "✅ Operation canceled. Use /start to return to main menu.",
                "operators_buttons_only": "❌ Operators can only use menu buttons.\n\nPlease use /start to see menu options.",
                "unknown_command": "I don't understand that command. Use /help to see available commands or select a menu option.\n\nYou can also use /cancel if you have an operation in progress.",
                "schedule_error": "❌ Error in Schedule Job configuration. Please cancel and try again.",
                "peer_not_found": "❌ Could not find peer information",
                "creating_job": "⏰ Creating Schedule Job...",
                "job_created_title": "✅ <b>Schedule Job created successfully</b>",
                "job_created_msg": "The peer will be restricted when the limit or date is reached.",
                "back_schedule": "⬅️ Back to Schedule Jobs",
                "add_another": "➕ Add another Job",
                "field": "Field:",
                "value": "Value:"
            },
            
            "restrictions": {
                "title": "🚫 *Restrictions - {config}*",
                "select_option": "Select an option to manage restrictions:",
                "restricted": "👥 Restricted",
                "restrict_peer": "🔒 Restrict Peer",
                "restricted_list": "🚫 *Restricted Peers - {config}*",
                "getting_restricted": "👥 Getting restricted peers...",
                "available_list": "🔒 *Restrict Peer - {config}*",
                "getting_unrestricted": "🔒 Getting peers...",
                "confirm_remove": "⚠️ *Confirm Remove Restriction*",
                "confirm_restrict": "⚠️ *Confirm Peer Restriction*",
                "removing": "🔓 Removing restriction...",
                "restricting": "🔒 Restricting peer...",
                "finding_info": "🔍 Finding peer information..."
            },
            
            "traffic": {
                "title": "🧹 *Clean Traffic - {config}*",
                "getting_peers": "🧹 Getting peers from {config}...",
                "total_peers": "📊 Total peers: {count}",
                "select_peer": "Select a peer to reset its data counter:",
                "confirm": "⚠️ *Confirm Clean Traffic*",
                "current_data": "📊 Current data:",
                "received": "⬇️ Received: {value}",
                "sent": "⬆️ Sent: {value}",
                "total": "📊 Total: {value}",
                "confirm_message": "Are you sure you want to reset the traffic counter for this peer?",
                "irreversible": "This action cannot be undone and will reset the transfer counters to zero.",
                "resetting": "🧹 Resetting data counter..."
            },
            
            "operators": {
                "title": "👷 *Operators Information*",
                "getting_info": "👷 Getting operators information...",
                "summary": "📊 **General Summary**",
                "total_operators": "👷 Operators: {count}",
                "total_peers": "📈 Total peers created: {count}",
                "last_update": "📅 Last update: {date}",
                "detailed": "📋 **Detailed Operators Information**",
                "getting_detailed": "📋 Getting detailed operators information...",
                "operator_name": "Operator {number}",
                "peers_created": "Peers created"
            },
            
            "errors": {
                "access_denied": "❌ *Access denied*\n\nThis function is only available for administrators.",
                "connection_error": "❌ *Connection error*\n{message}",
                "api_error": "❌ Error: {message}",
                "no_configs": "⚠️ No WireGuard configurations available",
                "no_peers": "⚠️ No peers in {config}",
                "no_restricted": "✅ *No restricted peers*\n\nAll peers have normal access.",
                "all_restricted": "ℹ️ *All peers are restricted*\n\nNo peers available.",
                "invalid_index": "❌ Invalid peer index",
                "no_public_key": "❌ Could not get public key",
                "no_operators": "ℹ️ No operators registered in the system."
            },
            
            "success": {
                "connection_ok": "✅ *Connection successful*\nThe WGDashboard API responds correctly.",
                "restriction_removed": "✅ *Restriction removed successfully*\n\nPeer: {peer_name}\nNow it can connect.",
                "peer_restricted": "✅ *Peer restricted successfully*\n\nPeer: {peer_name}\nIt will no longer be able to connect.",
                "peer_deleted": "✅ *Peer deleted successfully*\n\nThe peer has been removed from {config_name}.",
                "data_reset": "✅ *Data counter reset*\n\nPeer: {peer_name}\nConfiguration: {config_name}\n\nThe data counter has been set to zero.",
                "job_created": "✅ *Schedule Job created successfully*",
                "job_deleted": "✅ *Schedule Job deleted successfully*",
                "peer_created": "✅ *Peer '{name}' created successfully*"
            },
            
            "language": {
                "change": "🌐 Change Language",
                "select": "🌐 *Select your language:*",
                "changed": "✅ Language changed to {language}",
                "spanish": "🇪🇸 Spanish",
                "english": "🇬🇧 English"
            },
            
            "help": {
                "admin": "📚 *Help for Administrators*\n\n*Main commands:*\n/start - Start the bot and show menu\n/help - Show this help\n/stats - System statistics\n/configs - List configurations\n\n*Full functions:*\n• Manage all WireGuard configurations\n• View, create, delete peers\n• System monitoring\n• Manage schedule jobs\n• Control restrictions\n• Supervise operators",
                "operator": "📚 *Help for Operators*\n\n*Your role:*\n1. *Create Temporary Peer:*\n   - Use the '➕ Create Peer' button\n   - Provide a name\n   - The bot automatically creates:\n     • WireGuard keys\n     • Unique IP\n     • 1 GB data limit\n     • 24 hour expiration\n   - Download the .conf file\n\n*Limits:*\n• ⏰ Only 1 peer every 24 hours\n• 📊 1 GB data per peer\n• ⏳ 24 hours duration\n\n*Commands:*\n/start - Main menu\n/help - This help"
            },
            
            "actions": {
                "yes": "✅ Yes",
                "no": "❌ No",
                "confirm": "Confirm",
                "cancel": "Cancel",
                "delete": "Delete",
                "remove_restriction": "Remove Restriction",
                "restrict": "Restrict",
                "clean_traffic": "Clean Traffic",
                "download": "📥 Download",
                "back_to_config": "⬅️ Back to Configuration",
                "try_again": "🔄 Try again",
                "view_list": "📋 View list",
                "update_list": "🔄 Update list",
                "main_menu": "🏠 Main menu"
            },
            
            "protocols": {
                "title": "⚡ *Enabled Protocols*",
                "getting": "⚡ Getting protocols...",
                "wg": "✅ WG - Standard WireGuard",
                "awg": "⚙️ AWG - Advanced WireGuard",
                "notes": "*Notes:*\n- *WG*: Standard WireGuard\n- *AWG*: Advanced WireGuard"
            },
            
        "peer_creation": {
                "add_peer": "➕ *Add Peer to {config}*",
                "send_name": "Please send the *name* for the new peer:",
                "name_accepted": "✅ Name accepted: *{name}*",
                "send_endpoint": "🌐 Now send the *endpoint* for this peer:",
                "endpoint_format": "*Format:* `domain.com:51820` or `IP:PORT`",
                "endpoint_examples": "*Examples:*\n• `vpn.mydomain.com:51820`\n• `192.168.1.100:51820`\n• `vpn-server.com:443`",
                "generating": "⚙️ Generating peer '{name}' for {config}...",
                "sending_data": "📡 Sending data to WGDashboard...",
                "limits_configured": "⏰ Configuring automatic limits..."
            },
            
            "operator": {
                 "template_caption": "📄 Configuration template for {peer_name}",
                 "template_generated_title": "📄 *Template generated for {peer_name}*",
                 "template_generated_body": "A configuration template has been sent.\n\n*Included information:*\n• IP: `{allowed_ip}`\n• DNS: `{dns}`\n• Endpoint: `{endpoint_host}:{endpoint_port}`\n• Server Public Key: `{server_public_key}...`\n\n*To complete:*\n1. Contact admin to get the private key\n2. Replace `[YOUR_PRIVATE_KEY_HERE]`\n3. Save file as `{peer_name}.conf`\n4. Import into WireGuard client\n\n*Note:* This peer has automatic limits of 1GB/24h.",
                 "default_name": "Operator"
            },

            "schedule": {
                "delete_this": "🗑 Delete this Job",
                "add_new_button": "➕ Add New Job",
                "delete_one_button": "🗑 Delete a Job"
            },
            
            "restrictions": {
                "select_peer_unrestrict": "Select a peer to remove restriction from:",
                "select_peer_restrict": "Select a peer to restrict:"
            }
        }
    
    def get_user_language(self, user_id: int) -> str:
        """Obtiene el idioma del usuario"""
        return self.user_languages.get(str(user_id), "es")
    
    def set_user_language(self, user_id: int, language: str) -> bool:
        """Establece el idioma del usuario"""
        if language not in ["es", "en"]:
            return False
        
        self.user_languages[str(user_id)] = language
        self._save_user_languages()
        return True
    
    def t(self, user_id: int, key_path: str, **kwargs) -> str:
        """
        Obtiene traducción para un usuario
        
        Args:
            user_id: ID del usuario
            key_path: Ruta de la clave (ej: "welcome.admin_title")
            **kwargs: Parámetros para formatear
        
        Returns:
            str: Texto traducido
        """
        lang = self.get_user_language(user_id)
        translations = self.translations.get(lang, self.translations.get("es", {}))
        
        # Navegar por la ruta de claves
        keys = key_path.split(".")
        value = translations
        
        try:
            for key in keys:
                value = value[key]
            
            # Formatear si hay parámetros
            if kwargs and isinstance(value, str):
                return value.format(**kwargs)
            return str(value)
        
        except (KeyError, TypeError):
            # Fallback a español si la clave no existe
            if lang != "es":
                try:
                    es_translations = self.translations.get("es", {})
                    es_value = es_translations
                    for key in keys:
                        es_value = es_value[key]
                    
                    if kwargs and isinstance(es_value, str):
                        return es_value.format(**kwargs)
                    return str(es_value)
                except:
                    return f"[{key_path}]"
            return f"[{key_path}]"

# Instancia global
i18n = I18n()
