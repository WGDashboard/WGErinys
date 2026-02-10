"""
Funciones de utilidad para el bot
"""

import logging
import json
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import ContextTypes
import html

# Eliminado import circular directo
# from i18n import i18n 
from .config import ALLOWED_USERS, MAX_PEERS_DISPLAY, ROLE_ADMIN, ROLE_OPERATOR
from .operators import operators_db

logger = logging.getLogger(__name__)

# Las funciones de traducción se definen al final del archivo para evitar ciclos


# ================= SEGURIDAD ================= #
def is_allowed(update: Update) -> bool:
    """Verifica si el usuario está autorizado"""
    if not update.effective_user:
        return False
    
    user_id = update.effective_user.id
    is_allowed_user = user_id in ALLOWED_USERS
    
    if not is_allowed_user:
        username = update.effective_user.username or "Sin nombre"
        logger.warning(f"Intento de acceso no autorizado: {user_id} (@{username})")
    
    return is_allowed_user

def get_user_role(user_id: int) -> Optional[str]:
    """Obtiene el rol del usuario"""
    user_data = ALLOWED_USERS.get(user_id)
    if user_data:
        return user_data.get("role")
    return None

def is_admin(user_id: int) -> bool:
    """Verifica si el usuario es administrador"""
    return get_user_role(user_id) == ROLE_ADMIN

def is_operator(user_id: int) -> bool:
    """Verifica si el usuario es operador"""
    return get_user_role(user_id) == ROLE_OPERATOR

def can_operator_create_peer(user_id: int) -> tuple:
    """
    Verifica si un operador puede crear un peer.
    
    Returns:
        (bool, str, datetime) - (puede_crear, mensaje_error, proximo_permiso)
    """
    return operators_db.can_create_peer(user_id)

def get_user_name(update_or_user) -> str:
    """Obtiene el nombre del usuario para logging - Ahora acepta Update o User"""
    from telegram import Update, User, CallbackQuery
    
    if isinstance(update_or_user, Update):
        user = update_or_user.effective_user
    elif isinstance(update_or_user, CallbackQuery):
        user = update_or_user.from_user
    elif isinstance(update_or_user, User):
        user = update_or_user
    else:
        return "Desconocido"
    
    if not user:
        return "Desconocido"
    
    username = f"@{user.username}" if user.username else ""
    return f"{user.first_name} {username}".strip()

# ================= FORMATEO ================= #
def format_size(bytes_size: int) -> str:
    """Formatea bytes a tamaño legible"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} PB"

def format_handshake_time(seconds: Optional[int], user_id: int) -> str:
    """Formatea el tiempo desde último handshake"""
    if not seconds:
        return translate(user_id, "time.never")
    
    if seconds < 60:
        return translate(user_id, "time.seconds", count=seconds)
    elif seconds < 3600:
        return translate(user_id, "time.minutes", count=seconds // 60)
    elif seconds < 86400:
        return translate(user_id, "time.hours", count=seconds // 3600)
    else:
        return translate(user_id, "time.days", count=seconds // 86400)

def format_bytes_human(bytes_size: float) -> str:
    """Formatea bytes a formato humano legible (recibe MB)"""
    # Convertir MB a bytes
    bytes_size = bytes_size * 1024 * 1024
    
    if bytes_size == 0:
        return "0 B"
    
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    unit_index = 0
    size = float(bytes_size)
    
    while size >= 1024.0 and unit_index < len(units) - 1:
        size /= 1024.0
        unit_index += 1
    
    return f"{size:.2f} {units[unit_index]}"

def format_time_ago(seconds: int, user_id: int) -> str:
    """Formatea segundos a 'hace X tiempo'"""
    if seconds <= 0:
        return translate(user_id, "time.never")
    
    if seconds < 60:
        return translate(user_id, "time.ago_seconds", count=int(seconds))
    elif seconds < 3600:
        minutes = seconds // 60
        return translate(user_id, "time.ago_minutes", count=int(minutes))
    elif seconds < 86400:
        hours = seconds // 3600
        return translate(user_id, "time.ago_hours", count=int(hours))
    else:
        days = seconds // 86400
        return translate(user_id, "time.ago_days", count=int(days))

def format_time_remaining(seconds: int, user_id: int) -> str:
    """Formatea segundos restantes en formato legible"""
    if seconds <= 0:
        return translate(user_id, "time.now")
    
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    
    if hours > 0:
        return translate(user_id, "time.hm_format", hours=hours, minutes=minutes)
    else:
        return translate(user_id, "time.m_format", minutes=minutes)

def format_peer_info(peer: Dict, user_id: int) -> str:
    """Formatea la información de un peer"""
    lines = []
    
    # Información básica
    name = peer.get('name', translate(user_id, "common.no_name"))
    public_key = peer.get('id', '')  # En esta API, la clave pública está en 'id'
    lines.append(f"👤 **{name}**")
    
    # Estado de conexión
    status = peer.get('status', '')
    latest_handshake = peer.get('latest_handshake_seconds', 0)
    
    if status == 'running' and latest_handshake > 0:
        lines.append(f"   🔗 {ranslatet(user_id, 'peers.connected').split(':')[0]}: {format_handshake_time(latest_handshake, user_id)}")
        status_text = translate(user_id, "peers.status_connected")
    else:
        status_text = translate(user_id, "peers.status_disconnected")
    lines.append(f"   📊 {ranslatet(user_id, 'system.status')}: {status_text}")
    
    # Transferencia de datos (en MB)
    total_receive = peer.get('total_receive', 0)  # MB
    total_sent = peer.get('total_sent', 0)        # MB
    
    lines.append(f"   ⬇️ {translate(user_id, 'traffic.received', value=format_bytes_human(total_receive))}")
    lines.append(f"   ⬆️ {translate(user_id, 'traffic.sent', value=format_bytes_human(total_sent))}")
    
    # IPs
    allowed_ip = peer.get('allowed_ip', translate(user_id, "common.na"))
    endpoint = peer.get('endpoint', translate(user_id, "common.na"))
    lines.append(f"   📍 IP: `{allowed_ip}`")
    lines.append(f"   🌐 Endpoint: `{endpoint}`")
    
    # Información adicional si existe
    if 'keepalive' in peer:
        lines.append(f"   ♻️ Keepalive: {peer['keepalive']}s")
    
    return "\n".join(lines)

def format_system_status(status_data: Dict, user_id: int) -> str:
    """Formatea el estado del sistema"""
    lines = [translate(user_id, "system.title") + "\n"]
    
    # CPU
    cpu = status_data.get('CPU', {})
    cpu_percent = float(cpu.get('cpu_percent', 0))
    lines.append(translate(user_id, "system.cpu", percent=cpu_percent))
    
    # Memoria
    memory = status_data.get('Memory', {}).get('VirtualMemory', {})
    mem_percent = float(memory.get('percent', 0))
    mem_total = format_size(memory.get('total', 0))
    mem_available = format_size(memory.get('available', 0))
    lines.append(translate(user_id, "system.memory", percent=f"{float(mem_percent):.1f}"))
    lines.append(translate(user_id, "system.memory_details", total=mem_total, available=mem_available))
    
    # Swap
    swap = status_data.get('Memory', {}).get('SwapMemory', {})
    if swap.get('total', 0) > 0:
        swap_percent = float(swap.get('percent', 0))
        swap_total = format_size(swap.get('total', 0))
        lines.append(translate(user_id, "system.swap", percent=swap_percent, total=swap_total))
    
    # Discos (solo los principales)
    disks = status_data.get('Disks', [])
    if disks:
        lines.append(translate(user_id, "system.disks"))
        for disk in disks[:3]:  # Mostrar solo 3 discos
            mount = disk.get('mountPoint', 'N/A')
            percent = disk.get('percent', 0)
            free = format_size(disk.get('free', 0))
            lines.append(translate(user_id, "system.disk_details", mount=mount, percent=percent, free=free))
    
    # Interfaces de red - MODIFICADO PARA MOSTRAR TODAS LAS INTERFACES
    interfaces = status_data.get('NetworkInterfaces', {})
    if interfaces:
        lines.append(translate(user_id, "system.interfaces"))
        
        # Ordenar interfaces para mostrar primero las importantes
        interface_order = ['lo', 'ens3', 'eth0', 'eth1']  # Interfaces principales
        wgd_interfaces = []
        other_interfaces = []
        
        for iface_name, iface_data in interfaces.items():
            if iface_name.startswith('wg'):
                wgd_interfaces.append((iface_name, iface_data))
            elif iface_name not in interface_order:
                other_interfaces.append((iface_name, iface_data))
        
        # Mostrar interfaces en orden específico
        for iface_name in interface_order:
            if iface_name in interfaces:
                iface_data = interfaces[iface_name]
                sent = format_size(iface_data.get('bytes_sent', 0))
                recv = format_size(iface_data.get('bytes_recv', 0))
                lines.append(translate(user_id, "system.interface_details", name=iface_name, sent=sent, recv=recv))
        
        # Mostrar todas las interfaces WireGuard
        if wgd_interfaces:
            lines.append(translate(user_id, "system.wgd_interfaces"))
            for iface_name, iface_data in sorted(wgd_interfaces):
                sent = format_size(iface_data.get('bytes_sent', 0))
                recv = format_size(iface_data.get('bytes_recv', 0))
                lines.append(translate(user_id, "system.interface_details", name=iface_name, sent=sent, recv=recv))
        
        # Mostrar otras interfaces (limitado a 5 para no hacer muy largo el mensaje)
        if other_interfaces:
            lines.append(translate(user_id, "system.other_interfaces"))
            for iface_name, iface_data in sorted(other_interfaces)[:5]:  # Máximo 5
                sent = format_size(iface_data.get('bytes_sent', 0))
                recv = format_size(iface_data.get('bytes_recv', 0))
                lines.append(translate(user_id, "system.interface_details", name=iface_name, sent=sent, recv=recv))
            
            if len(other_interfaces) > 5:
                lines.append(translate(user_id, "operators.and_more", count=len(other_interfaces) - 5))
    
    return "\n".join(lines)

def format_config_summary(configs: List[Dict], user_id: int) -> str:
    """Formatea un resumen de todas las configuraciones"""
    if not configs:
        return translate(user_id, "summary.no_configs")
    
    lines = [translate(user_id, "summary.title") + "\n"]
    
    total_peers = 0
    total_connected = 0
    
    for config in configs:
        name = config.get('Name', 'Desconocido')
        peers = config.get('TotalPeers', 0)
        connected = config.get('ConnectedPeers', 0)
        listen_port = config.get('ListenPort', 'N/A')
        
        total_peers += peers
        total_connected += connected
        
        status_emoji = "✅" if connected > 0 else "⚠️"
        lines.append(translate(user_id, "summary.config_line", status=status_emoji, name=name, port=listen_port))
        lines.append(translate(user_id, "summary.peers_line", connected=connected, total=peers))
    
    lines.append(f"\n" + translate(user_id, "summary.totals", connected=total_connected, total=total_peers))
    
    return "\n".join(lines)

# ================= MANEJO DE MENSAJES ================= #
async def send_large_message(update, text: str, parse_mode: str = "Markdown", 
                           max_length: int = 4000, reply_markup=None) -> None:
    """Divide mensajes largos para evitar límites de Telegram"""
    if len(text) <= max_length:
        if hasattr(update, 'edit_message_text'):
            await update.edit_message_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
        return
    
    # Dividir por líneas si es posible
    lines = text.split('\n')
    current_part = []
    current_length = 0
    
    for line in lines:
        if current_length + len(line) + 1 > max_length:
            # Enviar parte actual
            part_text = '\n'.join(current_part)
            if hasattr(update, 'edit_message_text'):
                await update.edit_message_text(part_text, parse_mode=parse_mode)
            else:
                await update.message.reply_text(part_text, parse_mode=parse_mode)
            
            # Resetear para siguiente parte
            current_part = [line]
            current_length = len(line)
        else:
            current_part.append(line)
            current_length += len(line) + 1
    
    # Enviar última parte CON el botón de volver
    if current_part:
        part_text = '\n'.join(current_part)
        if hasattr(update, 'edit_message_text'):
            await update.edit_message_text(part_text, parse_mode=parse_mode, reply_markup=reply_markup)
        else:
            await update.message.reply_text(part_text, parse_mode=parse_mode, reply_markup=reply_markup)

def truncate_text(text: str, max_length: int = 100) -> str:
    """Trunca texto y agrega ... si es muy largo"""
    if len(text) <= max_length:
        return text
    return text[:max_length-3] + "..."

# ================= LOGGING MEJORADO ================= #
def log_command(update: Update, command: str):
    """Registra el uso de un comando"""
    user_id = update.effective_user.id
    username = get_user_name(update)
    role = get_user_role(user_id) or "sin_rol"
    logger.info(f"Comando '{command}' ejecutado por {username} ({user_id}) - Rol: {role}")

def log_command_with_role(update: Update, command: str):
    """Registra el uso de un comando incluyendo rol"""
    user_id = update.effective_user.id
    username = get_user_name(update)
    role = get_user_role(user_id) or "sin_rol"
    logger.info(f"Comando '{command}' por {username} ({user_id}) - Rol: {role}")

def log_callback(update: Update, callback_data: str):
    """Registra el uso de un callback"""
    user_id = update.effective_user.id
    username = get_user_name(update)
    logger.info(f"Callback '{callback_data}' por {username} ({user_id})")

def log_callback_with_role(update: Update, callback_data: str):
    """Registra el uso de un callback incluyendo rol"""
    user_id = update.effective_user.id
    username = get_user_name(update)
    role = get_user_role(user_id) or "sin_rol"
    logger.info(f"Callback '{callback_data}' por {username} ({user_id}) - Rol: {role}")

def log_error(update: Update, error: Exception, context: str = ""):
    """Registra un error con contexto"""
    user_info = f"Usuario: {get_user_name(update)}" if update else "Sin usuario"
    logger.error(f"Error en {context}: {str(error)} | {user_info}", exc_info=True)

def escape_markdown(text: str) -> str:
    """Escapa caracteres especiales de Markdown"""
    if not text:
        return text
    
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return ''.join(['\\' + char if char in escape_chars else char for char in text])

# ================= SISTEMA DE MENSAJES SEGUROS ================= #
def safe_message(text: str, parse_mode: str = "HTML", **kwargs) -> dict:
    """
    Crea mensajes seguros para Telegram con escape automático de variables.
    
    Args:
        text: Texto del mensaje con placeholders {nombre_variable}
        parse_mode: "HTML" (recomendado) o "Markdown"
        **kwargs: Variables para reemplazar en el texto
        
    Returns:
        dict: Diccionario listo para usar con ** en reply_text/edit_message_text
        
    Ejemplo:
        message_data = safe_message(
            "ℹ️ <b>Información de {peer}</b>\\n"
            "<b>Config:</b> {config}\\n"
            "<b>IP:</b> <code>{ip}</code>",
            peer=peer_name,
            config=config_name,
            ip=allowed_ip,
            parse_mode="HTML"
        )
        await update.message.reply_text(**message_data)
    """
    if parse_mode == "HTML":
        # Escapar todas las variables para HTML
        escaped_kwargs = {k: html.escape(str(v)) for k, v in kwargs.items()}
        formatted_text = text.format(**escaped_kwargs)
    elif parse_mode == "Markdown":
        # Escapar para Markdown
        escaped_kwargs = {}
        for k, v in kwargs.items():
            str_v = str(v)
            escaped_v = escape_markdown(str_v)
            escaped_kwargs[k] = escaped_v
        formatted_text = text.format(**escaped_kwargs)
    else:
        # Texto plano
        escaped_kwargs = {k: str(v) for k, v in kwargs.items()}
        formatted_text = text.format(**escaped_kwargs)
        parse_mode = None
    
    return {"text": formatted_text, "parse_mode": parse_mode}

def translate(user_id: int, key_path: str, **kwargs) -> str:
    """Función helper para obtener traducciones"""
    # Importar aquí para evitar dependencias circulares
    from i18n import i18n
    return i18n.t(user_id, key_path, **kwargs)

def get_user_language(user_id: int) -> str:
    """Obtiene el idioma del usuario"""
    from i18n import i18n
    return i18n.get_user_language(user_id)

def set_user_language(user_id: int, language: str) -> bool:
    """Establece el idioma del usuario"""
    from i18n import i18n
    return i18n.set_user_language(user_id, language)