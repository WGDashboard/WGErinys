"""
Manejadores de comandos y callbacks del bot WGDashboard
"""

import logging
import json
import secrets
import base64
import ipaddress
import re
import subprocess
import hashlib
import time
import urllib.parse
from html import escape as html_escape
from typing import Dict, List, Any, Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.error import BadRequest
from telegram.ext import ContextTypes, CallbackContext
import io
from datetime import datetime, timedelta

# Try to import cryptography for secure key generation
try:
    from cryptography.hazmat.primitives.asymmetric import x25519
    from cryptography.hazmat.primitives import serialization
    HAS_CRYPTOGRAPHY = True
except ImportError:
    HAS_CRYPTOGRAPHY = False

from .config import ROLE_OPERATOR, ALLOWED_USERS, ROLE_ADMIN, OPERATOR_DATA_LIMIT_GB, OPERATOR_TIME_LIMIT_HOURS
from .operators import operators_db
from .utils import is_allowed, is_admin, is_operator, can_operator_create_peer, log_command_with_role

from .config import ALLOWED_USERS
from .wgd_api import api_client
from .keyboards import (
    main_menu, config_menu, paginated_configs_menu, restrictions_menu,
    paginated_restricted_peers_menu, paginated_unrestricted_peers_menu,
    paginated_reset_traffic_menu, confirmation_menu, back_button,
    refresh_button, operator_main_menu,
    InlineKeyboardMarkup, decode_callback_data
)
from .utils import (
    is_allowed, get_user_name, format_peer_info,
    format_system_status, format_config_summary,
    send_large_message, log_command, log_callback, log_error,
    format_bytes_human, format_time_ago,
    log_callback_with_role, log_command_with_role,
    is_admin, is_operator, can_operator_create_peer,
    translate, get_user_language, set_user_language, escape_markdown
)

logger = logging.getLogger(__name__)

# ================= FUNCIONES AUXILIARES ================= #
def format_peer_for_list(peer: Dict, user_id: int) -> str:
    """Formatea un peer para la lista básica"""
    name = peer.get('name', translate(user_id, "common.no_name"))
    latest_handshake = peer.get('latest_handshake_seconds', 0)
    status = peer.get('status', 'stopped')
    
    # Determinar estado
    status_emoji = "✅" if status == 'running' and latest_handshake > 0 else "❌"
    last_seen = format_time_ago(latest_handshake, user_id)
    
    allowed_ip = peer.get('allowed_ip', translate(user_id, "common.na"))
    return f"{status_emoji} **{name}** - IP: `{allowed_ip}` - {translate(user_id, 'peers.connected').split(':')[0]}: {last_seen}"



def format_schedule_job_for_list(job: Dict, user_id: int) -> str:
    """Formatea un schedule job para la lista"""
    action = job.get('Action', 'desconocido')
    field = job.get('Field', 'desconocido')
    value = job.get('Value', translate(user_id, "common.na"))
    
    if field == "total_data":
        field_text = translate(user_id, "schedule.data_limit")
        value_display = f"{value} GB"
    elif field == "date":
        field_text = translate(user_id, "schedule.expiry_date")
        value_display = value
    else:
        field_text = field
        value_display = value
    
    return f"{action.upper()} {field_text}: {value_display}"

def format_peer_for_detail(peer: Dict, user_id: int) -> str:
    """Formatea un peer para vista detallada (con Markdown)"""
    name = peer.get('name', translate(user_id, "common.no_name"))
    status = peer.get('status', 'stopped')
    latest_handshake = peer.get('latest_handshake_seconds', 0)
    allowed_ip = peer.get('allowed_ip', translate(user_id, "common.na"))
    endpoint = peer.get('endpoint', translate(user_id, "common.na"))
    transfer_rx = peer.get('transfer_rx', 0)
    transfer_tx = peer.get('transfer_tx', 0)
    
    status_emoji = "✅" if status == 'running' and latest_handshake > 0 else "❌"
    status_text = translate(user_id, "peers.status_connected") if status == 'running' and latest_handshake > 0 else translate(user_id, "peers.status_disconnected")
    
    last_seen = format_time_ago(latest_handshake, user_id)
    
    # Formatear transferencia
    def format_bytes(size):
        power = 2**10
        n = 0
        power_labels = {0 : '', 1: 'K', 2: 'M', 3: 'G', 4: 'T'}
        while size > power:
            size /= power
            n += 1
        return f"{size:.2f} {power_labels[n]}B"
        
    rx_fmt = format_bytes(transfer_rx)
    tx_fmt = format_bytes(transfer_tx)
    
    lines = [
        f"{status_emoji} *{name}*",
        f"IP: `{allowed_ip}`",
        f"{translate(user_id, 'restrictions.status')}: {status_text}",
        f"{translate(user_id, 'peers.connected').split(':')[0]}: {last_seen}",
        f"{translate(user_id, 'traffic.received')}: {rx_fmt}",
        f"{translate(user_id, 'traffic.sent')}: {tx_fmt}",
        f"Endpoint: `{endpoint}`"
    ]
    
    return "\n".join(lines)

def format_peer_for_detail_plain(peer: Dict, user_id: int) -> str:
    """Formatea un peer para vista detallada (texto plano con TODOS los detalles)"""
    # Información básica
    name = peer.get('name', translate(user_id, "common.no_name"))
    status = peer.get('status', 'stopped')
    latest_handshake = peer.get('latest_handshake_seconds', 0)
    allowed_ip = peer.get('allowed_ip', translate(user_id, "common.na"))
    peer_id = peer.get('id', 'N/A')
    endpoint = peer.get('endpoint', 'N/A')
    remote_endpoint = peer.get('remote_endpoint', 'N/A')
    
    # Estado y tiempo
    status_emoji = "✅" if status == 'running' and latest_handshake > 0 else "❌"
    status_text = translate(user_id, "peers.status_connected") if status == 'running' and latest_handshake > 0 else translate(user_id, "peers.status_disconnected")
    last_seen = format_time_ago(latest_handshake, user_id)
    
    # Datos de tráfico
    total_receive = peer.get('total_receive', 0)
    total_sent = peer.get('total_sent', 0)
    total_data_limit = peer.get('total_data', 0)
    cumu_receive = peer.get('cumu_receive', 0)
    cumu_sent = peer.get('cumu_sent', 0)
    
    # Configuración técnica
    keepalive = peer.get('keepalive', 'N/A')
    mtu = peer.get('mtu', 'N/A')
    dns = peer.get('DNS', 'N/A')
    endpoint_allowed_ip = peer.get('endpoint_allowed_ip', 'N/A')
    preshared_key = peer.get('preshared_key', '')
    
    # Jobs (tareas programadas)
    jobs = peer.get('jobs', [])
    
    # ShareLinks
    share_links = peer.get('ShareLink', [])
    
    # Construir el mensaje detallado usando traducciones
    pub_display = f"{peer_id[:20]}...{peer_id[-10:] if len(peer_id) > 30 else ''}"
    preshared_status = translate(user_id, "peers.details_preshared_yes") if preshared_key else translate(user_id, "peers.details_preshared_no")

    lines = [
        translate(user_id, "peers.details_separator"),
        translate(user_id, "peers.details_name", emoji=status_emoji, name=name),
        translate(user_id, "peers.details_separator"),
        "",
        translate(user_id, "peers.details_network_header"),
        translate(user_id, "peers.details_assigned_ip", ip=allowed_ip),
        translate(user_id, "peers.details_local_endpoint", endpoint=endpoint),
        translate(user_id, "peers.details_remote_endpoint", remote=remote_endpoint),
        translate(user_id, "peers.details_endpoint_allowed_ip", value=endpoint_allowed_ip),
        translate(user_id, "peers.details_dns", dns=dns),
        "",
        translate(user_id, "peers.details_security_header"),
        translate(user_id, "peers.details_public_key", public=pub_display),
        translate(user_id, "peers.details_preshared", status=preshared_status),
        "",
        translate(user_id, "peers.details_connection_header"),
        translate(user_id, "peers.details_status", status=status_text),
        translate(user_id, "peers.details_last_handshake", last_seen=last_seen),
        translate(user_id, "peers.details_keepalive", keepalive=keepalive),
        "",
        translate(user_id, "peers.details_traffic_header"),
        translate(user_id, "peers.details_received_current", value=format_bytes_human(total_receive)),
        translate(user_id, "peers.details_sent_current", value=format_bytes_human(total_sent)),
        translate(user_id, "peers.details_total_current", value=format_bytes_human(total_receive + total_sent)),
        translate(user_id, "peers.details_received_cumu", value=format_bytes_human(cumu_receive)),
        translate(user_id, "peers.details_sent_cumu", value=format_bytes_human(cumu_sent)),
        (translate(user_id, "peers.details_data_limit", value=total_data_limit) if total_data_limit > 0 else translate(user_id, "peers.details_data_limit_none")),
        "",
        translate(user_id, "peers.details_technical_header"),
        translate(user_id, "peers.details_mtu", mtu=mtu),
        "",
    ]
    
    # Agregar Jobs si existen (usar traducciones)
    if jobs:
        lines.append(translate(user_id, "peers.details_jobs_header"))
        for i, job in enumerate(jobs, 1):
            action = job.get('Action', 'Desconocida')
            field = job.get('Field', 'Desconocido')
            value = job.get('Value', 'N/A')
            lines.append(translate(user_id, "peers.details_job_line", index=i, action=action, field=field, value=value))
        lines.append("")
    
    # Agregar ShareLinks si existen (usar traducciones)
    if share_links:
        lines.append(translate(user_id, "peers.details_share_links_header"))
        for i, link in enumerate(share_links, 1):
            share_id = link.get('ShareID', 'N/A')
            exp_date = link.get('ExpireDate', translate(user_id, "common.na"))
            short_id = f"{share_id[:15]}..."
            lines.append(translate(user_id, "peers.details_share_link_line", index=i, short=short_id, exp_date=exp_date))
        lines.append("")
    
    lines.append(translate(user_id, "peers.details_separator"))
    
    return "\n".join(lines)

# ================= GENERACIÓN DE CLAVES ================= #
def generate_wireguard_keys():
    """Genera un par de claves WireGuard válidas"""
    try:
        # Intentar usar el comando wg si está disponible
        private_key = subprocess.run(
            ["wg", "genkey"],
            capture_output=True,
            text=True,
            check=True
        ).stdout.strip()
        
        public_key = subprocess.run(
            ["wg", "pubkey"],
            input=private_key,
            capture_output=True,
            text=True,
            check=True
        ).stdout.strip()
        
        return private_key, public_key
        
    except (subprocess.CalledProcessError, FileNotFoundError):
        if HAS_CRYPTOGRAPHY:
            # Usar librería cryptography para generar claves seguras
            private_key_obj = x25519.X25519PrivateKey.generate()
            
            # Obtener bytes privados
            private_bytes = private_key_obj.private_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PrivateFormat.Raw,
                encryption_algorithm=serialization.NoEncryption()
            )
            
            # Generar clave pública
            public_key_obj = private_key_obj.public_key()
            public_bytes = public_key_obj.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw
            )
            
            # Convertir a base64
            private_key_b64 = base64.b64encode(private_bytes).decode('utf-8')
            public_key_b64 = base64.b64encode(public_bytes).decode('utf-8')
            
            return private_key_b64, public_key_b64
        else:
            # Fallback: generar claves base64 válidas (32 bytes)
            # NOTA: Esto es inseguro y genera par de claves inválido (la pública no corresponde a la privada)
            # Solo para pruebas o si no hay otra opción
            private_key = base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
            public_key = base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
            logger.warning("Usando claves simuladas (wg no disponible y cryptography no instalado)")
            return private_key, public_key

def generate_preshared_key():
    """Genera una pre-shared key para WireGuard"""
    try:
        # Usar wg genpsk si está disponible
        preshared_key = subprocess.run(
            ["wg", "genpsk"],
            capture_output=True,
            text=True,
            check=True
        ).stdout.strip()
        return preshared_key
        
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Fallback: generar clave base64 válida (32 bytes)
        preshared_key = base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
        return preshared_key

def create_peer_hash(config_name: str, public_key: str, peer_name: str) -> str:
    """Crea un hash único y corto para identificar un peer (versión simplificada)"""
    # Usar solo información básica para evitar problemas
    unique_string = f"{config_name}:{public_key}:{peer_name}"
    return hashlib.md5(unique_string.encode()).hexdigest()[:12]

# ================= COMANDOS ================= #
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manejador del comando /start"""
    if not is_allowed(update):
        return
    
    user_id = update.effective_user.id
    log_command_with_role(update, "start")
    
    welcome_text = ""
    
    if is_admin(user_id):
        welcome_text = translate(user_id, "welcome.admin_title", name=get_user_name(update)) + "\n\n"
        welcome_text += translate(user_id, "welcome.admin_message")
        keyboard = main_menu(is_admin(user_id), is_operator(user_id), user_id)
    
    elif is_operator(user_id):
        welcome_text = translate(user_id, "welcome.operator_title", name=get_user_name(update)) + "\n\n"
        welcome_text += translate(user_id, "welcome.operator_message")
        keyboard = operator_main_menu(user_id)

    await update.message.reply_text(
        welcome_text,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manejador del comando /help"""
    if not is_allowed(update):
        return
    
    user_id = update.effective_user.id
    log_command_with_role(update, "help")
    
    if is_admin(user_id):
        help_text = translate(user_id, "help.admin")
        keyboard = main_menu(is_admin(user_id), is_operator(user_id), user_id)
    
    elif is_operator(user_id):
        help_text = translate(user_id, "help.operator")
        keyboard = operator_main_menu(user_id)
    
    await update.message.reply_text(
        help_text,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    
async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manejador del comando /language"""
    if not is_allowed(update):
        return
    
    user_id = update.effective_user.id
    log_command_with_role(update, "language")
    
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                translate(user_id, "language.spanish"),
                callback_data="set_language:es"
            ),
            InlineKeyboardButton(
                translate(user_id, "language.english"),
                callback_data="set_language:en"
            )
        ],
        [
            InlineKeyboardButton(
                translate(user_id, "menu.back"),
                callback_data="main_menu"
            )
        ]
    ])
    
    await update.message.reply_text(
        translate(user_id, "language.select"),
        reply_markup=keyboard,
        parse_mode="Markdown"
    )    

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manejador del comando /stats"""
    if not is_allowed(update):
        return
    
    user_id = update.effective_user.id
    log_command(update, "stats")
    
    await update.message.reply_text(
        translate(user_id, "system.getting_stats"),
        reply_markup=refresh_button("system_status", user_id)
    )
    
    # Obtener datos
    result = api_client.get_system_status()
    
    if not result.get("status"):
        await update.message.reply_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("system_status", user_id)
        )
        return
    
    status_data = result.get("data", {})
    formatted_text = format_system_status(status_data, user_id)
    
    await update.message.reply_text(
        formatted_text,
        reply_markup=refresh_button("system_status", user_id),
        parse_mode="Markdown"
    )

async def configs_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manejador del comando /configs"""
    if not is_allowed(update):
        return
    
    user_id = update.effective_user.id
    log_command(update, "configs")
    
    await update.message.reply_text(
        translate(user_id, "configurations.getting"),
        reply_markup=refresh_button("configs", user_id)
    )
    
    result = api_client.get_configurations()
    
    if not result.get("status"):
        await update.message.reply_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("configs", user_id)
        )
        return
    
    configs = result.get("data", [])
    
    if not configs:
        await update.message.reply_text(
            translate(user_id, "errors.no_configs"),
            reply_markup=refresh_button("configs", user_id)
        )
        return
    
    # Crear menú paginado
    keyboard = paginated_configs_menu(configs, 0, user_id)
    
    total_configs = len(configs)
    total_pages = (total_configs - 1) // 8 + 1
    
    message = translate(user_id, "configurations.title") + "\n"
    message += translate(user_id, "configurations.page", current=1, total=total_pages) + "\n"
    message += translate(user_id, "configurations.total", count=total_configs) + "\n\n"
    message += translate(user_id, "configurations.select_config")
    
    await update.message.reply_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

# ================= CALLBACK HANDLERS ================= #
async def callback_handler(update: Update, context: CallbackContext):
    """Manejador central de callbacks"""
    if not is_allowed(update):
        return
    
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    user_id = query.from_user.id
    
    log_callback_with_role(update, callback_data)
    
    logger.debug(f"CALLBACK DEBUG: {callback_data}")
    
    # ================= VERIFICACIÓN DE ROLES ================= #
    # Lista de acciones permitidas solo para admins
    admin_only_actions = [
        "handshake", "configs", "configs_summary", "page_configs:",
        "system_status", "protocols", "stats",
        "cfg:", "peers:", "peers_detailed:", "peers_detailed_paginated:",
        "delete_peer:", "page_delete_peer:", "delete_peer_confirm:", "delete_peer_execute:",
        "schedule_jobs_menu:", "schedule_job_peer:", "add_schedule_job_data:", "add_schedule_job_date:",
        "delete_schedule_job_confirm:", "delete_schedule_job_execute:",
        "restrictions:", "restricted_peers:", "restrict_peer_menu:",
        "unrestrict:", "restrict:", "page_res:", "page_unres:",
        "reset_traffic:", "reset_traffic_confirm:", "reset_traffic_execute:"  # AGREGADOS
    ]
    
    # Verificar si es operador intentando acceder a funciones de admin
    if is_operator(user_id):
        for admin_action in admin_only_actions:
            if callback_data.startswith(admin_action):
                await query.edit_message_text(
                    translate(user_id, "errors.access_denied_operator"),
                    reply_markup=operator_main_menu(user_id),
                    parse_mode="Markdown"
                )
                return
    
    try:
        # ================= MANEJO DE ACCIONES DE OPERADORES ================= #
        if callback_data == "main_menu":
            if is_operator(user_id):
                await handle_operator_main_menu(query)
            else:
                await handle_main_menu(query)
        
        elif callback_data == "operator_main_menu":
            await handle_operator_main_menu(query)
        
        elif callback_data == "operator_create_peer_menu":
            await handle_operator_create_peer(query, context)
        
        # ================= MANEJO DE ACCIONES PRINCIPALES ================= #
        elif callback_data == "handshake":
            await handle_handshake(query)
        
        elif callback_data == "configs":
            await handle_configs(query)
        
        elif callback_data.startswith("configs_summary"):
            await handle_configs_summary(query)
        
        elif callback_data == "system_status":
            await handle_system_status(query)
        
        elif callback_data == "protocols":
            await handle_protocols(query)
        
        elif callback_data == "stats":
            await handle_stats(query)
        
        elif callback_data == "help":
            await handle_help(query)
        
        elif callback_data == "operators_list":
            await handle_operators_list(query, context)

        elif callback_data == "operators_detailed":
            await handle_operators_detailed(query, context)
        elif callback_data == "language_menu":
            await language_command_callback(query, context)
    
        elif callback_data.startswith("set_language:"):
            lang = callback_data.split(":")[1]
            if set_user_language(user_id, lang):
                await query.edit_message_text(
                    translate(user_id, "language.changed", language="Español" if lang == "es" else "English"),
                    reply_markup=main_menu(is_admin(user_id), is_operator(user_id), user_id),
                    parse_mode="Markdown"
                )            
    
        # ================= MANEJO DE RESTRICCIONES ================= #
        elif callback_data.startswith("restrictions:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                await handle_restrictions_menu(query, parts[1])
        
        elif callback_data.startswith("restricted_peers:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_restricted_peers_list(query, context, config_name, page)
        
        elif callback_data.startswith("restrict_peer_menu:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_unrestricted_peers_list(query, context, config_name, page)
        
        elif callback_data.startswith("unrestrict:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = int(parts[2])
                await handle_unrestrict_simple(query, context, config_name, peer_index)
        
        elif callback_data.startswith("restrict:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = int(parts[2])
                await handle_restrict_simple(query, context, config_name, peer_index)
        
        # ================= PAGINACIÓN DE RESTRICCIONES ================= #
        elif callback_data.startswith("page_res:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_restricted_peers_list(query, context, config_name, page)
        
        elif callback_data.startswith("page_unres:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_unrestricted_peers_list(query, context, config_name, page)
        
        # ================= MANEJO DE LIMPIAR TRÁFICO ================= #
        elif callback_data.startswith("reset_traffic:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_reset_traffic_menu(query, context, config_name, page)
        
        elif callback_data.startswith("reset_traffic_confirm:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = int(parts[2])
                page = int(parts[3])
                await handle_reset_traffic_confirm(query, config_name, peer_index, page)

        elif callback_data.startswith("reset_traffic_final:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = parts[2]
                page = parts[3]
                await handle_reset_traffic_final(query, context, config_name, peer_index, page)
        
        # ================= MANEJO DE PAGINACIÓN ================= #
        elif callback_data.startswith("page_configs:"):
            parts = callback_data.split(":")
            page = int(parts[1]) if len(parts) > 1 else 0
            await handle_configs(query, page)
        
        elif callback_data.startswith("page_delete_peer:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_delete_peer_menu(query, config_name, page)
        
        elif callback_data.startswith("page_schedule_jobs:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = parts[2]
                page = int(parts[3])
                await handle_schedule_jobs_list(query, context, config_name, peer_index, page)
        
        # ================= MANEJO DE CONFIGURACIONES ESPECÍFICAS ================= #
        elif callback_data.startswith("cfg:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                await handle_config_detail(query, parts[1])
        
        elif callback_data.startswith("peers_detailed:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                config_name = parts[1]
                await handle_peers_detailed(query, config_name)
        
        elif callback_data.startswith("peers_detailed_full:"):
            parts = callback_data.split(":")
            if len(parts) >= 2:
                config_name = parts[1]
                await handle_peers_detailed_full(query, config_name)
        
        elif callback_data.startswith("peers_detailed_paginated:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                page = int(parts[2])
                await handle_peers_detailed_paginated(query, config_name, page)
        
        # ================= MANEJO DE ELIMINACIÓN DE PEERS ================= #
        elif callback_data.startswith("delete_peer:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                await handle_delete_peer_menu(query, parts[1], 0)
        
        elif callback_data.startswith("delete_peer_confirm:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = parts[2]
                await handle_delete_peer_confirm(query, config_name, peer_index)
        
        elif callback_data.startswith("delete_peer_execute:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index_encoded = parts[2]
                peer_index = decode_callback_data(peer_index_encoded)
                await handle_delete_peer_final(query, config_name, peer_index)
        
        # ================= MANEJO DE AGREGAR PEER (AUTOMÁTICO) ================= #
        elif callback_data.startswith("add_peer:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                await handle_add_peer(query, context, parts[1])
        
        # ================= MANEJO DE DESCARGA DE CONFIGURACIÓN ================= #
        elif callback_data.startswith("download_config:"):
            parts = callback_data.split(":")
            if len(parts) >= 2:
                peer_hash = parts[1]
                await handle_download_peer_config(query, context, peer_hash)
        
        # ================= MANEJO DE SCHEDULE JOBS ================= #
        elif callback_data.startswith("schedule_jobs_menu:"):
            parts = callback_data.split(":")
            if len(parts) > 1:
                await handle_schedule_jobs_menu(query, context, parts[1])
        
        elif callback_data.startswith("schedule_job_peer:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = int(parts[2])
                await handle_schedule_job_peer_selected(query, context, config_name, peer_index)
        
        elif callback_data.startswith("add_schedule_job_data:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = parts[2]
                await handle_add_schedule_job_data(query, context, config_name, peer_index)
        
        elif callback_data.startswith("add_schedule_job_date:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = parts[2]
                await handle_add_schedule_job_date(query, context, config_name, peer_index)
        
        # ================= MANEJO DE ELIMINACIÓN DE SCHEDULE JOBS ================= #
        elif callback_data.startswith("delete_schedule_job_final:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = parts[2]
                job_index = parts[3]
                await handle_delete_schedule_job_execute(query, context, config_name, peer_index, job_index)
        
        elif callback_data.startswith("delete_schedule_job_all:"):
            parts = callback_data.split(":")
            if len(parts) >= 3:
                config_name = parts[1]
                peer_index = parts[2]
                await handle_delete_schedule_job_confirm(query, context, config_name, peer_index, "all")
        
        elif callback_data.startswith("delete_schedule_job_confirm:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = parts[2]
                job_index = parts[3]
                await handle_delete_schedule_job_confirm(query, context, config_name, peer_index, job_index)
        
        elif callback_data.startswith("delete_schedule_job_execute:"):
            parts = callback_data.split(":")
            if len(parts) >= 4:
                config_name = parts[1]
                peer_index = parts[2]
                job_index = parts[3]
                await handle_delete_schedule_job_execute(query, context, config_name, peer_index, job_index)
        
        # ================= ACCIÓN NO RECONOCIDA ================= #
        else:
            logger.warning(f"Acción no reconocida: {callback_data}")
            if is_operator(user_id):
                await query.edit_message_text(
                    f"❌ Acción no reconocida: {callback_data}",
                    reply_markup=operator_main_menu()
                )
            else:
                await query.edit_message_text(
                    f"❌ Acción no reconocida: {callback_data}",
                    reply_markup=back_button("main_menu")
                )
                
    except BadRequest as e:
        if "Message is not modified" in str(e):
            # Ignorar este error específico - el mensaje ya está actualizado
            await query.answer()
            logger.debug(f"Message not modified para callback: {callback_data}")
        else:
            log_error(update, e, f"callback_handler: {callback_data}")
            await query.answer(
                f"❌ Error: {str(e)[:50]}...",
                show_alert=True
            )
    except Exception as e:
        log_error(update, e, f"callback_handler: {callback_data}")
        try:
            if is_operator(user_id):
                await query.edit_message_text(
                    f"❌ Ocurrió un error al procesar la acción\n\nError: {str(e)[:100]}",
                    reply_markup=operator_main_menu()
                )
            else:
                await query.edit_message_text(
                    f"❌ Ocurrió un error al procesar la acción\n\nError: {str(e)[:100]}",
                    reply_markup=back_button("main_menu")
                )
        except BadRequest as edit_error:
            # Si también falla al editar, mostrar alerta
            if "Message is not modified" not in str(edit_error):
                await query.answer(
                    f"❌ Error: {str(e)[:50]}...",
                    show_alert=True
                )

async def handle_operator_main_menu(query):
    """Muestra el menú principal para operadores"""
    user = query.from_user
    user_id = user.id
    # Construir el nombre de usuario manualmente
    username = f"{user.first_name or ''}"
    if user.last_name:
        username += f" {user.last_name}"
    if user.username:
        username += f" (@{user.username})"
    
    if not username.strip():
        username = "Operador"
    
    welcome_text = translate(user_id, "welcome.operator_title", name=username) + "\n\n"
    welcome_text += translate(user_id, "welcome.operator_message")
    
    await query.edit_message_text(
        welcome_text,
        reply_markup=operator_main_menu(user_id),
        parse_mode="Markdown"
    )

# ================= HANDLERS DE RESTRICCIONES ================= #
async def handle_restrictions_menu(query, config_name: str):
    """Muestra el menú de restricciones"""
    user_id = query.from_user.id
    await query.edit_message_text(
        translate(user_id, "restrictions.title", config=config_name) + "\n\n" +
        translate(user_id, "restrictions.select_option"),
        reply_markup=restrictions_menu(config_name, user_id),
        parse_mode="Markdown"
    )

async def handle_restricted_peers_list(query, context: CallbackContext, config_name: str, page: int = 0):
    """Muestra la lista paginada de peers restringidos - VERSIÓN SIMPLIFICADA"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.getting_restricted"))
    
    result = api_client.get_peers(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button(f"restrictions:{config_name}", user_id)
        )
        return
    
    restricted_peers = result.get("restricted_data", [])
    
    if not restricted_peers:
        await query.edit_message_text(
            translate(user_id, "errors.no_restricted"),
            reply_markup=back_button(f"restrictions:{config_name}", user_id),
            parse_mode="Markdown"
        )
        return
    
    # Guardar en el contexto para uso posterior
    context.user_data[f'restricted_peers_{config_name}'] = restricted_peers
    
    total_peers = len(restricted_peers)
    total_pages = (total_peers - 1) // 6 + 1  # Cambiado a 6
    
    if page >= total_pages:
        page = total_pages - 1
    
    keyboard = paginated_restricted_peers_menu(restricted_peers, config_name, page, user_id)
    
    message = translate(user_id, "restrictions.restricted_list", config=config_name) + "\n\n"
    message += f"📊 Total: {total_peers}\n"
    message += translate(user_id, "configurations.page", current=page + 1, total=total_pages) + "\n\n"
    message += translate(user_id, "restrictions.select_peer_unrestrict")
    
    await query.edit_message_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def handle_unrestricted_peers_list(query, context: CallbackContext, config_name: str, page: int = 0):
    """Muestra la lista paginada de peers NO restringidos - VERSIÓN SIMPLIFICADA"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.getting_unrestricted"))
    
    result = api_client.get_peers(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button(f"restrictions:{config_name}", user_id)
        )
        return
    
    all_peers = result.get("data", [])
    restricted_peers = result.get("restricted_data", [])
    
    # Obtener claves de peers restringidos
    restricted_keys = {peer.get('id') for peer in restricted_peers}
    
    # Filtrar peers no restringidos
    unrestricted_peers = []
    for peer in all_peers:
        if peer.get('id') not in restricted_keys:
            unrestricted_peers.append(peer)
    
    if not unrestricted_peers:
        await query.edit_message_text(
            translate(user_id, "errors.all_restricted"),
            reply_markup=back_button(f"restrictions:{config_name}", user_id),
            parse_mode="Markdown"
        )
        return
    
    # Guardar en el contexto
    context.user_data[f'unrestricted_peers_{config_name}'] = unrestricted_peers
    
    total_peers = len(unrestricted_peers)
    total_pages = (total_peers - 1) // 6 + 1  # Cambiado a 6
    
    if page >= total_pages:
        page = total_pages - 1
    
    keyboard = paginated_unrestricted_peers_menu(unrestricted_peers, config_name, page, user_id)
    
    message = translate(user_id, "restrictions.available_list", config=config_name) + "\n\n"
    message += translate(user_id, "restrictions.available_peers", count=total_peers) + "\n"
    message += translate(user_id, "configurations.page", current=page + 1, total=total_pages) + "\n\n"
    message += translate(user_id, "restrictions.select_peer_restrict")
    
    await query.edit_message_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    
async def language_command_callback(query, context):
    """Callback para menú de idioma"""
    user_id = query.from_user.id
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                translate(user_id, "language.spanish"),
                callback_data="set_language:es"
            ),
            InlineKeyboardButton(
                translate(user_id, "language.english"),
                callback_data="set_language:en"
            )
        ],
        [
            InlineKeyboardButton(
                translate(user_id, "menu.back"),
                callback_data="main_menu"
            )
        ]
    ])
    
    await query.edit_message_text(
        translate(user_id, "language.select"),
        reply_markup=keyboard,
        parse_mode="Markdown"
    )    

async def handle_unrestrict_simple(query, context: CallbackContext, config_name: str, peer_index: int):
    """Quitar restricción de forma simplificada - VERSIÓN SEGURA CON MARKDOWN"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.removing"))
    
    # Obtener peers del contexto
    restricted_peers = context.user_data.get(f'restricted_peers_{config_name}', [])
    
    if peer_index < 0 or peer_index >= len(restricted_peers):
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index"),
            reply_markup=back_button(f"restricted_peers:{config_name}:0", user_id)
        )
        return
    
    peer = restricted_peers[peer_index]
    public_key = peer.get('id', '')
    peer_name = peer.get('name', 'Desconocido')
    
    if not public_key:
        await query.edit_message_text(
            translate(user_id, "errors.no_public_key"),
            reply_markup=back_button(f"restricted_peers:{config_name}:0", user_id)
        )
        return
    
    # Llamar a la API
    result = api_client.allow_access_peer(config_name, public_key)
    
    if result.get("status"):
        await query.edit_message_text(
            translate(user_id, "success.restriction_removed", peer_name=peer_name),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(translate(user_id, "actions.update_list"), callback_data=f"restricted_peers:{config_name}:0")],
                [InlineKeyboardButton(translate(user_id, "menu.back"), callback_data=f"restrictions:{config_name}")]
            ]),
            parse_mode="Markdown"
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        await query.edit_message_text(
            f"❌ *Error*\n\n{error_msg}",
            reply_markup=back_button(f"restricted_peers:{config_name}:0", user_id),
            parse_mode="Markdown"
        )

async def handle_restrict_simple(query, context: CallbackContext, config_name: str, peer_index: int):
    """Restringir peer de forma simplificada - VERSIÓN SEGURA CON MARKDOWN"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.restricting"))
    
    # Obtener peers del contexto
    unrestricted_peers = context.user_data.get(f'unrestricted_peers_{config_name}', [])
    
    if peer_index < 0 or peer_index >= len(unrestricted_peers):
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index"),
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id)
        )
        return
    
    peer = unrestricted_peers[peer_index]
    public_key = peer.get('id', '')
    peer_name = peer.get('name', 'Desconocido')
    
    if not public_key:
        await query.edit_message_text(
            translate(user_id, "errors.no_public_key"),
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id)
        )
        return
    
    # Llamar a la API
    result = api_client.restrict_peer(config_name, public_key)
    
    if result.get("status"):
        await query.edit_message_text(
            translate(user_id, "success.peer_restricted", peer_name=peer_name),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(translate(user_id, "actions.update_list"), callback_data=f"restrict_peer_menu:{config_name}:0")],
                [InlineKeyboardButton(translate(user_id, "menu.back"), callback_data=f"restrictions:{config_name}")]
            ]),
            parse_mode="Markdown"
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        await query.edit_message_text(
            f"❌ *Error*\n\n{error_msg}",
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id),
            parse_mode="Markdown"
        )

async def handle_unrestrict_confirm(query, context: CallbackContext, config_name: str, public_key_short: str, peer_index: str):
    """Muestra confirmación para quitar restricción a un peer"""
    await query.edit_message_text(f"🔍 Buscando información del peer...")
    
    # Obtener información del peer
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ Error: {result.get('message', 'Error desconocido')}",
            reply_markup=back_button(f"restricted_peers:{config_name}:0")
        )
        return
    
    restricted_peers = result.get("restricted_data", [])
    
    # Buscar el peer específico usando el índice
    try:
        idx = int(peer_index)
        if idx < 0 or idx >= len(restricted_peers):
            await query.edit_message_text(
                f"❌ Índice de peer inválido",
                reply_markup=back_button(f"restricted_peers:{config_name}:0")
            )
            return
        
        peer_info = restricted_peers[idx]
        public_key = peer_info.get('id', '')
        peer_name = peer_info.get('name', 'Desconocido')
        
        if not public_key:
            await query.edit_message_text(
                f"❌ No se pudo obtener la clave pública del peer",
                reply_markup=back_button(f"restricted_peers:{config_name}:0")
            )
            return
        
        allowed_ip = peer_info.get('allowed_ip', 'N/A')
        
        message = f"⚠️ *{translate(user_id, 'restrictions.confirm_remove')}*\n\n"
        message += f"{translate(user_id, 'restrictions.confirm_remove_message')}\n\n"
        message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name}\n"
        message += f"*{translate(user_id, 'schedule.config_label')}* {config_name}\n"
        message += f"*IP:* `{allowed_ip}`\n"
        message += f"*{translate(user_id, 'configurations.public_key_label')}* `{public_key[:30]}...`\n\n"
        message += translate(user_id, "restrictions.unrestrict_info")
        
        # Codificar la clave pública completa
        from keyboards import safe_callback_data
        safe_public_key = safe_callback_data(public_key)
        
        keyboard = confirmation_menu(config_name, safe_public_key, "unrestrict", translate(user_id, "restrictions.remove_restriction_button", default="Quitar Restricción"))
        
        await query.edit_message_text(
            message,
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        
    except Exception as e:
        logger.error(f"Error en confirmación de quitar restricción: {str(e)}")
        await query.edit_message_text(
            f"❌ Error al procesar la solicitud: {str(e)}",
            reply_markup=back_button(f"restricted_peers:{config_name}:0")
        )

async def handle_unrestrict_execute(query, config_name: str, public_key: str):
    """Ejecuta la acción de quitar restricción a un peer"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.removing"))
    
    result = api_client.allow_access_peer(config_name, public_key)
    
    if result.get("status"):
        await query.edit_message_text(
            f"{translate(user_id, 'restrictions.unrestrict_success')}\n\n"
            f"{translate(user_id, 'restrictions.unrestrict_success_msg', config=config_name)}",
            reply_markup=back_button(f"restricted_peers:{config_name}:0", user_id),
            parse_mode="Markdown"
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        await query.edit_message_text(
            f"{translate(user_id, 'restrictions.unrestrict_error')}\n\n"
            f"*{translate(user_id, 'errors.error_label')}:* {error_msg}",
            reply_markup=back_button(f"restricted_peers:{config_name}:0", user_id),
            parse_mode="Markdown"
        )

# Agregar estas funciones nuevas:

async def handle_reset_traffic_menu(query, context: CallbackContext, config_name: str, page: int = 0):
    """Muestra el menú para seleccionar peer para resetear tráfico"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "traffic.getting_peers", config=config_name))
    
    result = api_client.get_peers(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if not peers:
        await query.edit_message_text(
            translate(user_id, "errors.no_peers", config=config_name),
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    # Guardar en el contexto para uso posterior
    context.user_data[f'reset_traffic_peers_{config_name}'] = peers
    
    total_peers = len(peers)
    total_pages = (total_peers - 1) // 6 + 1
    
    if page >= total_pages:
        page = total_pages - 1
    
    keyboard = paginated_reset_traffic_menu(peers, config_name, page, user_id)
    
    message = translate(user_id, "traffic.title", config=config_name) + "\n\n"
    message += translate(user_id, "traffic.total_peers", count=total_peers) + "\n"
    message += translate(user_id, "configurations.page", current=page + 1, total=total_pages) + "\n\n"
    message += translate(user_id, "traffic.select_peer")
    
    await query.edit_message_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def handle_reset_traffic_confirm(query, config_name: str, peer_index: int, page: int):
    """Muestra confirmación para resetear tráfico de un peer - VERSIÓN SEGURA CON HTML"""
    user_id = query.from_user.id
    # Obtener información del peer
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button(f"reset_traffic:{config_name}:{page}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if peer_index < 0 or peer_index >= len(peers):
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index"),
            reply_markup=back_button(f"reset_traffic:{config_name}:{page}", user_id)
        )
        return
    
    peer = peers[peer_index]
    peer_name = peer.get('name', 'Desconocido')
    public_key = peer.get('id', '')
    
    if not public_key:
        await query.edit_message_text(
            translate(user_id, "errors.no_public_key"),
            reply_markup=back_button(f"reset_traffic:{config_name}:{page}", user_id)
        )
        return
    
    # Obtener datos actuales del peer
    total_receive = peer.get('total_receive', 0)  # MB
    total_sent = peer.get('total_sent', 0)        # MB
    
    from utils import format_bytes_human
    
    # Calcular total de datos
    total_data = format_bytes_human(total_receive + total_sent)
    
    # Escapar caracteres para evitar problemas
    peer_name_safe = escape_markdown(peer_name)
    config_name_safe = escape_markdown(config_name)
    public_key_short_safe = public_key[:30] + "..."
    
    message = f"⚠️ *{translate(user_id, 'traffic.confirm')}*\n\n"
    message += f"{translate(user_id, 'traffic.confirm_message')}\n\n"
    message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name_safe}\n"
    message += f"*{translate(user_id, 'schedule.config_label')}* {config_name_safe}\n"
    message += f"*{translate(user_id, 'traffic.current_data')}*\n"
    message += f"  ⬇️ {translate(user_id, 'traffic.received', value=format_bytes_human(total_receive))}\n"
    message += f"  ⬆️ {translate(user_id, 'traffic.sent', value=format_bytes_human(total_sent))}\n"
    message += f"  📊 {ranslatet(user_id, 'traffic.total', value=total_data)}\n\n"
    message += f"*{translate(user_id, 'configurations.public_key_label')}:* `{public_key_short_safe}`\n\n"
    message += f"⚠️ *{translate(user_id, 'traffic.irreversible')}*"
    
    # Crear teclado directamente sin usar confirmation_menu
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                translate(user_id, "actions.yes") + ", " + translate(user_id, "actions.clean_traffic"),
                callback_data=f"reset_traffic_final:{config_name}:{peer_index}:{page}"
            ),
            InlineKeyboardButton(
                translate(user_id, "actions.cancel"),
                callback_data=f"reset_traffic:{config_name}:{page}"
            )
        ]
    ])
    
    await query.edit_message_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
async def handle_reset_traffic_final(query, context: CallbackContext, config_name: str, peer_index: str, page: str):
    """Ejecuta el reset del tráfico de un peer - VERSIÓN SEGURA CON MARKDOWN"""
    try:
        user_id = query.from_user.id
        peer_idx = int(peer_index)
        page_num = int(page)
        
        logger.info(f"Reset traffic - Config: {config_name}, Peer idx: {peer_idx}, Page: {page_num}")
        
        await query.edit_message_text(translate(user_id, "traffic.resetting"))
        
        # Obtener información del peer para obtener su clave pública
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
                reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}", user_id)
            )
            return
        
        peers = result.get("data", [])
        
        if peer_idx < 0 or peer_idx >= len(peers):
            await query.edit_message_text(
                translate(user_id, "errors.invalid_index"),
                reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}", user_id)
            )
            return
        
        peer = peers[peer_idx]
        public_key = peer.get('id', '')
        peer_name = peer.get('name', 'Desconocido')
        
        if not public_key:
            await query.edit_message_text(
                translate(user_id, "errors.no_public_key"),
                reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}", user_id)
            )
            return
        
        logger.info(f"Enviando petición a API: endpoint=/resetPeerData/{config_name}, public_key={public_key[:30]}...")
        
        # Llamar a la API para resetear datos
        result = api_client.reset_peer_data(config_name, public_key)
        
        logger.info(f"Respuesta de API: status={result.get('status')}, message={result.get('message')}")
        
        if result.get("status"):
            # Variables para el mensaje
            peer_name_safe = escape_markdown(peer_name)
            config_name_safe = escape_markdown(config_name)
            
            await query.edit_message_text(
                translate(user_id, "success.data_reset", peer_name=peer_name_safe, config_name=config_name_safe),
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton(translate(user_id, "actions.update_list"), callback_data=f"reset_traffic:{config_name}:{page_num}")],
                    [InlineKeyboardButton(translate(user_id, "actions.back_to_config"), callback_data=f"cfg:{config_name}")]
                ]),
                parse_mode="Markdown"
            )
        else:
            error_msg = escape_markdown(result.get('message', 'Error desconocido'))
            await query.edit_message_text(
                f"❌ *{translate(user_id, 'errors.api_error', message=error_msg)}*\n\n"
                f"*Endpoint usado:* /resetPeerData/{config_name}\n"
                f"*Public key:* `{public_key[:30]}...`",
                reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}", user_id),
                parse_mode="Markdown"
            )
    
    except Exception as e:
        user_id = query.from_user.id
        logger.error(f"Error en reset_traffic_final: {str(e)}", exc_info=True)
        await query.edit_message_text(
            f"❌ *Error interno al procesar la solicitud*\n\n"
            f"*Error:* {str(e)}",
            reply_markup=back_button(f"cfg:{config_name}", user_id),
            parse_mode="Markdown"
        )

async def handle_reset_traffic_execute(query, context: CallbackContext, config_name: str, peer_index: str, page: str):
    """Ejecuta el reset del tráfico de un peer"""
    from keyboards import decode_callback_data
    
    logger.info(f"DEBUG - Reset traffic execute: config={config_name}, peer_index={peer_index}, page={page}")

    # Decodificar el índice
    try:
        peer_idx = int(decode_callback_data(peer_index))
        page_num = int(page)
        logger.info(f"DEBUG - Decoded: peer_idx={peer_idx}, page_num={page_num}")
    except Exception as e:
        logger.error(f"Error decodificando datos: {str(e)}")
        await query.edit_message_text(
            f"❌ Error procesando los datos",
            reply_markup=back_button(f"cfg:{config_name}")
        )
        return
    
    # Obtener información del peer para obtener su clave pública
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ Error: {result.get('message', 'Error desconocido')}",
            reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}")
        )
        return
    
    peers = result.get("data", [])
    
    if peer_idx < 0 or peer_idx >= len(peers):
        await query.edit_message_text(
            f"❌ Índice de peer inválido",
            reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}")
        )
        return
    
    peer = peers[peer_idx]
    public_key = peer.get('id', '')
    peer_name = peer.get('name', 'Desconocido')
    
    if not public_key:
        await query.edit_message_text(
            f"❌ No se pudo obtener la clave pública del peer",
            reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}")
        )
        return
    
    # Llamar a la API para resetear datos
    result = api_client.reset_peer_data(config_name, public_key)
    
    if result.get("status"):
        await query.edit_message_text(
            f"✅ *Contador de datos reseteado*\n\n"
            f"Peer: {peer_name}\n"
            f"Configuración: {config_name}\n\n"
            f"El contador de datos ha sido puesto a cero.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Ver lista actualizada", callback_data=f"reset_traffic:{config_name}:{page_num}")],
                [InlineKeyboardButton("⬅️ Volver a Configuración", callback_data=f"cfg:{config_name}")]
            ]),
            parse_mode="Markdown"
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        await query.edit_message_text(
            f"❌ *Error al resetear datos*\n\n"
            f"*Error:* {error_msg}",
            reply_markup=back_button(f"reset_traffic:{config_name}:{page_num}"),
            parse_mode="Markdown"
        )

async def handle_restrict_confirm(query, context: CallbackContext, config_name: str, public_key_short: str, peer_index: str):
    """Muestra confirmación para restringir un peer"""
    await query.edit_message_text(f"🔍 Buscando información del peer...")
    
    # Obtener información del peer
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ Error: {result.get('message', 'Error desconocido')}",
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0")
        )
        return
    
    all_peers = result.get("data", [])
    
    # Buscar el peer específico usando el índice
    try:
        idx = int(peer_index)
        if idx < 0 or idx >= len(all_peers):
            await query.edit_message_text(
                f"❌ Índice de peer inválido",
                reply_markup=back_button(f"restrict_peer_menu:{config_name}:0")
            )
            return
        
        peer_info = all_peers[idx]
        public_key = peer_info.get('id', '')
        peer_name = peer_info.get('name', 'Desconocido')
        
        if not public_key:
            await query.edit_message_text(
                f"❌ No se pudo obtener la clave pública del peer",
                reply_markup=back_button(f"restrict_peer_menu:{config_name}:0")
            )
            return
        
        allowed_ip = peer_info.get('allowed_ip', 'N/A')
        status = peer_info.get('status', 'stopped')
        status_text = translate(user_id, "status.connected") if status == 'running' else translate(user_id, "status.disconnected")
        
        # Construir mensaje de confirmación
        message = f"{translate(user_id, 'restrictions.confirm_title')}\n\n"
        message += f"{translate(user_id, 'restrictions.confirm_message')}\n\n"
        message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name}\n"
        message += f"*{translate(user_id, 'schedule.config_label')}* {config_name}\n"
        message += f"*{translate(user_id, 'restrictions.ip')}* `{allowed_ip}`\n"
        message += f"*{translate(user_id, 'restrictions.status')}* {status_text}\n"
        message += f"*{translate(user_id, 'restrictions.public_key')}* `{public_key[:30]}...`\n\n"
        message += translate(user_id, 'restrictions.warning')
        
        # Codificar la clave pública completa
        from keyboards import safe_callback_data
        safe_public_key = safe_callback_data(public_key)
        
        # Teclado de confirmación
        keyboard = confirmation_menu(config_name, safe_public_key, "restrict", translate(user_id, "actions.restrict"), user_id=user_id)
        
        await query.edit_message_text(
            message,
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        
    except Exception as e:
        logger.error(f"Error en confirmación de restricción: {str(e)}")
        await query.edit_message_text(
            f"❌ {translate(user_id, 'errors.request_processing_error', message=str(e))}",
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id)
        )

async def handle_restrict_execute(query, config_name: str, public_key: str):
    """Ejecuta la acción de restringir un peer"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "restrictions.restricting"))
    
    result = api_client.restrict_peer(config_name, public_key)
    
    if result.get("status"):
        await query.edit_message_text(
            f"{translate(user_id, 'restrictions.success')}\n\n"
            f"{translate(user_id, 'restrictions.success_msg', config=config_name)}",
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id),
            parse_mode="Markdown"
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        await query.edit_message_text(
            f"{translate(user_id, 'restrictions.error')}\n\n"
            f"{translate(user_id, 'restrictions.error_msg', message=error_msg)}",
            reply_markup=back_button(f"restrict_peer_menu:{config_name}:0", user_id),
            parse_mode="Markdown"
        )

# ================= HANDLERS ESPECÍFICOS (EXISTENTES) ================= #
async def handle_main_menu(query):
    """Muestra el menú principal para administradores"""
    user_id = query.from_user.id
    await query.edit_message_text(
        translate(user_id, "menu.main") + "\n" + translate(user_id, "menu.select_option"),
        reply_markup=main_menu(is_admin(user_id), is_operator(user_id), user_id),
        parse_mode="Markdown"
    )

async def handle_handshake(query):
    """Verifica la conexión con la API"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "system.connecting"))
    
    result = api_client.handshake()
    
    if result.get("status"):
        await query.edit_message_text(
            translate(user_id, "success.connection_ok"),
            reply_markup=refresh_button("handshake", user_id)
        )
    else:
        await query.edit_message_text(
            translate(user_id, "errors.connection_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("handshake", user_id)
        )

async def handle_configs(query, page: int = 0):
    """Muestra la lista de configuraciones"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "configurations.getting"))
    
    result = api_client.get_configurations()
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("configs", user_id)
        )
        return
    
    configs = result.get("data", [])
    
    if not configs:
        await query.edit_message_text(
            translate(user_id, "errors.no_configs"),
            reply_markup=refresh_button("configs", user_id)
        )
        return
    
    # Crear menú paginado
    keyboard = paginated_configs_menu(configs, page, user_id)
    
    total_configs = len(configs)
    total_pages = (total_configs - 1) // 8 + 1
    
    message = translate(user_id, "configurations.title") + "\n"
    message += translate(user_id, "configurations.page", current=page + 1, total=total_pages) + "\n"
    message += translate(user_id, "configurations.total", count=total_configs) + "\n\n"
    message += translate(user_id, "configurations.select_config")
    
    await query.edit_message_text(
        message,
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def handle_configs_summary(query):
    """Muestra un resumen de todas las configuraciones"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "configurations.getting_summary"))
    
    result = api_client.get_configurations()
    
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ {translate(user_id, 'errors.api_error', message=result.get('message', 'Error desconocido'))}",
            reply_markup=refresh_button("configs_summary", user_id)
        )
        return
    
    configs = result.get("data", [])
    formatted_text = format_config_summary(configs, user_id)
    
    await query.edit_message_text(
        formatted_text,
        reply_markup=refresh_button("configs_summary", user_id),
        parse_mode="Markdown"
    )

async def show_configurations(update: Update, context: ContextTypes.DEFAULT_TYPE, page: int = 0):
    """Función auxiliar para mostrar menú de configuraciones"""
    user_id = update.from_user.id if hasattr(update, 'message') else update.callback_query.from_user.id
    if hasattr(update, 'message'):
        await update.message.reply_text(translate(user_id, "configurations.getting"))
        query = update
        is_message = True
    else:
        query = update.callback_query
        is_message = False
    
    result = api_client.get_configurations()
    
    if not result.get("status"):
        error_msg = f"❌ {translate(user_id, 'errors.api_error', message=result.get('message', 'Error desconocido'))}"
        if is_message:
            await update.message.reply_text(error_msg)
        else:
            await query.edit_message_text(error_msg)
        return
    
    configs = result.get("data", [])
    
    if not configs:
        no_configs_msg = translate(user_id, "errors.no_configs_available")
        if is_message:
            await update.message.reply_text(no_configs_msg)
        else:
            await query.edit_message_text(no_configs_msg)
        return
    
    keyboard = paginated_configs_menu(configs, page, user_id)
    
    total_configs = len(configs)
    total_pages = (total_configs - 1) // 8 + 1
    
    message = f"{translate(user_id, 'configurations.available_configs')}\n"
    message += f"{translate(user_id, 'configurations.page', current=page + 1, total=total_pages)}\n"
    message += f"{translate(user_id, 'configurations.total_count', count=total_configs)}\n\n"
    message += translate(user_id, "configurations.select_config_options")
    
    if is_message:
        await update.message.reply_text(message, reply_markup=keyboard, parse_mode="Markdown")
    else:
        await query.edit_message_text(message, reply_markup=keyboard, parse_mode="Markdown")

async def handle_config_detail(query, config_name: str):
    """Muestra el menú de una configuración específica"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "configurations.getting_info", name=config_name))
    
    result = api_client.get_configuration_detail(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button("configs", user_id)
        )
        return
    
    config = result.get("data", {})
    
    # Información básica de la configuración
    listen_port = config.get('ListenPort', 'N/A')
    private_key = config.get('PrivateKey', '')
    public_key = config.get('PublicKey', '')
    total_peers = config.get('TotalPeers', 0)
    connected_peers = config.get('ConnectedPeers', 0)
    
    # Obtener información de peers restringidos
    peers_result = api_client.get_peers(config_name)
    restricted_count = 0
    if peers_result.get("status"):
        restricted_count = peers_result.get("metadata", {}).get("restricted", 0)
    
    message = translate(user_id, "configurations.detail", name=config_name) + "\n\n"
    message += translate(user_id, "configurations.port", port=listen_port) + "\n"
    message += f"🔑 {ranslatet(user_id, 'configurations.public_key_label')}: `{public_key[:30]}...`\n"
    message += translate(user_id, "configurations.peers", connected=connected_peers, total=total_peers) + "\n"
    message += translate(user_id, "configurations.restricted", count=restricted_count) + "\n\n"
    message += translate(user_id, "configurations.options") + "\n"
    message += translate(user_id, "configurations.full_details") + "\n"
    message += translate(user_id, "configurations.delete_peer") + "\n"
    message += translate(user_id, "configurations.add_peer") + "\n"
    message += translate(user_id, "configurations.schedule_jobs") + "\n"
    message += translate(user_id, "configurations.restrictions") + "\n"
    message += translate(user_id, "configurations.refresh")
    
    await query.edit_message_text(
        message,
        reply_markup=config_menu(config_name, user_id),
        parse_mode="Markdown"
    )

async def handle_operator_download_template(query, context: CallbackContext, config_name: str, peer_name: str, public_key: str, endpoint: str, user_id: int):
    """Descarga plantilla para operadores (sin claves privadas)"""
    try:
        # Obtener información del servidor por defecto
        from config import WGD_API_BASE_URL
        import urllib.parse
        
        parsed_url = urllib.parse.urlparse(WGD_API_BASE_URL)
        server_host = parsed_url.hostname
        
        # Obtener información de la configuración
        config_result = api_client.get_configuration_detail(config_name)
        if not config_result.get("status"):
            await query.edit_message_text(
                translate(user_id, "errors.config_info_error"),
                reply_markup=operator_main_menu(user_id)
            )
            return
        
        config_data = config_result.get("data", {})
        listen_port = config_data.get('ListenPort', '51820')
        server_public_key = config_data.get('PublicKey', '')
        dns = config_data.get('DNS', '1.1.1.1')
        
        # Obtener IP de peer_data si está disponible
        peer_hash = create_peer_hash(config_name, public_key, peer_name)
        peer_data = context.user_data.get(f'peer_{peer_hash}')
        allowed_ip = peer_data.get('allowed_ip', '10.21.0.2/32') if peer_data else "10.21.0.x/32"
        
        # Usar endpoint personalizado si existe
        from config import WGD_API_BASE_URL
        import urllib.parse
        
        parsed_url = urllib.parse.urlparse(WGD_API_BASE_URL)
        server_host = parsed_url.hostname
        
        if endpoint:
            endpoint_host, endpoint_port = endpoint.split(':')
        else:
            endpoint_host = server_host
            endpoint_port = listen_port
        
        # Construir plantilla internacionalizada
        template = f"{translate(user_id, 'operator.template_header', peer_name=peer_name)}"
        template += f"\n[Interface]\nPrivateKey = {translate(user_id, 'operator.template_private_key_placeholder')}\nAddress = {allowed_ip}\nDNS = {dns}\n\n[Peer]\nPublicKey = {server_public_key}\nAllowedIPs = 0.0.0.0/0\nEndpoint = {endpoint_host}:{endpoint_port}\nPersistentKeepalive = 21"
        template += f"{translate(user_id, 'operator.template_limits_notice')}"
        
        # Nombre del archivo
        filename = f"{peer_name}_TEMPLATE.conf"
        
        # Crear un archivo en memoria
        import io
        file_like = io.BytesIO(template.encode('utf-8'))
        file_like.name = filename
        
        # Enviar archivo
        await query.message.reply_document(
            document=InputFile(file_like, filename=filename),
            caption=translate(user_id, "operator.template_caption", peer_name=peer_name)
        )
        
        # Actualizar mensaje con instrucciones
        await query.edit_message_text(
            translate(user_id, "operator.template_generated_body", 
              peer_name=peer_name, allowed_ip=allowed_ip, dns=dns, 
              endpoint_host=endpoint_host, endpoint_port=endpoint_port, 
              server_public_key=server_public_key[:30]),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(translate(user_id, "actions.back_to_menu"), callback_data="operator_main_menu")]
            ]),
            parse_mode="Markdown"
        )
    
    except Exception as e:
        logger.error(f"Error al descargar plantilla para operador: {str(e)}")
        await query.edit_message_text(
            f"❌ {translate(user_id, 'operator.template_error')}\n\n"
            f"*{translate(user_id, 'errors.error_label')}* {str(e)}",
            reply_markup=operator_main_menu(user_id),
            parse_mode="Markdown"
        )

async def handle_peers_detailed(query, config_name: str):
    """Muestra información detallada de todos los peers - DIRECTO A PAGINADO"""
    # Cambio: Ir directamente a la vista paginada
    await handle_peers_detailed_paginated(query, config_name, 0)

async def handle_peers_detailed_paginated(query, config_name: str, page: int = 0):
    """Muestra información detallada de peers paginada - VERSIÓN SIN FORMATO"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "peers.preparing_details"))
    
    result = api_client.get_peers(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ {translate(user_id, 'errors.api_error', message=result.get('message', 'Error desconocido'))}",
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if not peers:
        await query.edit_message_text(
            translate(user_id, "peers.no_peers_in_config", config=config_name),
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    # Mostrar 2 peers por página para no exceder el límite
    peers_per_page = 2
    total_peers = len(peers)
    total_pages = (total_peers + peers_per_page - 1) // peers_per_page
    
    if page >= total_pages:
        page = total_pages - 1
    if page < 0:
        page = 0
    
    start_idx = page * peers_per_page
    end_idx = min(start_idx + peers_per_page, total_peers)
    page_peers = peers[start_idx:end_idx]
    
    # Construir mensaje para esta página - SIN FORMATO MARKDOWN
    message = f"{translate(user_id, 'peers.details_title', config=config_name)}\n\n"
    message += f"{translate(user_id, 'peers.page', current=page+1, total=total_pages)}\n"
    message += f"{translate(user_id, 'peers.showing', start=start_idx+1, end=min(end_idx, total_peers), total=total_peers)}\n\n"
    
    for i, peer in enumerate(page_peers, start_idx + 1):
        message += f"Peer #{i}\n"
        message += format_peer_for_detail_plain(peer, user_id)  # Usar versión sin formato
        message += "\n" + "─" * 30 + "\n\n"
    
    # Crear teclado de navegación
    keyboard = []
    
    # Botones de navegación
    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton(translate(user_id, "peers.nav_prev"), callback_data=f"peers_detailed_paginated:{config_name}:{page-1}")
        )
    
    if page < total_pages - 1:
        nav_buttons.append(
            InlineKeyboardButton(translate(user_id, "peers.nav_next"), callback_data=f"peers_detailed_paginated:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # ELIMINAR el botón "Ver todo en un mensaje"
    # keyboard.append([
    #     InlineKeyboardButton("📋 Ver todo en un mensaje", callback_data=f"peers_detailed_full:{config_name}")
    # ])
    
    keyboard.append([
        InlineKeyboardButton(translate(user_id, "peers.back_menu"), callback_data=f"cfg:{config_name}")
    ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=None  # SIN FORMATO
    )

async def handle_delete_peer_menu(query, config_name: str, page: int = 0):
    """Muestra el menú para seleccionar peer a eliminar"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "peers.getting"))
    
    result = api_client.get_peers(config_name)
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if not peers:
        await query.edit_message_text(
            translate(user_id, "peers.no_peers", config=config_name),
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    keyboard = []
    start_idx = page * 8  # 8 items por página
    end_idx = start_idx + 8
    page_peers = peers[start_idx:end_idx]
    
    for i, peer in enumerate(page_peers, start_idx):
        peer_name = peer.get('name', 'Sin nombre')
        button_text = f"{peer_name}"
        callback_data = f"delete_peer_confirm:{config_name}:{i}"
        
        keyboard.append([InlineKeyboardButton(button_text, callback_data=callback_data)])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️ Anterior", callback_data=f"page_delete_peer:{config_name}:{page-1}")
        )
    
    if end_idx < len(peers):
        nav_buttons.append(
            InlineKeyboardButton("Siguiente ▶️", callback_data=f"page_delete_peer:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botón para cancelar
    keyboard.append([InlineKeyboardButton(translate(user_id, "actions.cancel"), callback_data=f"cfg:{config_name}")])
    
    total_peers = len(peers)
    total_pages = (total_peers - 1) // 8 + 1
    
    message = translate(user_id, "peers.delete_title", config=config_name) + "\n"
    message += translate(user_id, "configurations.page", current=page + 1, total=total_pages) + "\n"
    message += translate(user_id, "configurations.total", count=total_peers) + "\n\n"
    message += translate(user_id, "peers.delete_select")
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def handle_delete_peer_confirm(query, config_name: str, peer_index: str):
    """Muestra confirmación para eliminar un peer - CORREGIDO"""
    try:
        user_id = query.from_user.id
        # Obtener el índice del peer
        idx = int(peer_index)
        
        # Obtener los peers para encontrar el peer específico
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        peers = result.get("data", [])
        
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                translate(user_id, "errors.invalid_index"),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        peer = peers[idx]
        peer_key = peer.get('id', '')
        peer_name = peer.get('name', 'Sin nombre')
        
        # Escapar nombre para Markdown
        peer_name = escape_markdown(peer_name)
        config_name = escape_markdown(config_name)
        
        if not peer_key:
            await query.edit_message_text(
                translate(user_id, "errors.no_public_key"),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        message = translate(user_id, "peers.confirm_delete") + "\n\n"
        message += translate(user_id, "peers.confirm_delete_message") + "\n\n"
        message += translate(user_id, "peers.config", config=config_name) + "\n"
        message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name}\n"
        message += translate(user_id, "peers.public_key", key=peer_key[:30]) + "\n\n"
        message += translate(user_id, "peers.irreversible")
        
        # CORREGIDO: Añadir el cuarto parámetro action_text
        await query.edit_message_text(
            message,
            reply_markup=confirmation_menu(config_name, peer_index, "delete_peer", translate(user_id, "actions.delete"), user_id=user_id),
            parse_mode="Markdown"
        )
        
    except ValueError as e:
        user_id = query.from_user.id
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index") + f"\n{str(e)}",
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )

async def handle_delete_peer_final(query, config_name: str, peer_index: str):
    """Elimina definitivamente el peer"""
    try:
        user_id = query.from_user.id
        # Obtener el índice del peer
        idx = int(peer_index)
        
        # Obtener el peer específico para obtener su clave pública
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        peers = result.get("data", [])
        
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                translate(user_id, "errors.invalid_index"),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        peer = peers[idx]
        peer_key = peer.get('id', '')
        
        if not peer_key:
            await query.edit_message_text(
                translate(user_id, "errors.no_public_key"),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        await query.edit_message_text(translate(user_id, "peers.deleting"))
        
        result = api_client.delete_peer(config_name, peer_key)
        
        if result.get("status"):
            await query.edit_message_text(
                translate(user_id, "success.peer_deleted", config_name=config_name),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
        else:
            await query.edit_message_text(
                translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
                reply_markup=back_button(f"cfg:{config_name}", user_id)
            )
            
    except ValueError as e:
        user_id = query.from_user.id
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index") + f"\n{str(e)}",
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )

async def handle_add_peer(query, context: CallbackContext, config_name: str):
    """Pide el nombre para generar un peer automáticamente"""
    user_id = query.from_user.id
    
    # Si es operador, verificar límites
    if is_operator(user_id):
        can_create, error_msg, next_allowed = can_operator_create_peer(user_id)
        
        if not can_create:
            if next_allowed:
                remaining = next_allowed - datetime.now()
                hours = int(remaining.total_seconds() // 3600)
                minutes = int((remaining.total_seconds() % 3600) // 60)
                
                if hours > 0:
                    time_msg = f"{hours} {translate(user_id, 'time.hours')} {translate(user_id, 'time.and')} {minutes} {translate(user_id, 'time.minutes')}"
                else:
                    time_msg = f"{minutes} {translate(user_id, 'time.minutes')}"
                
                await query.edit_message_text(
                    f"⏰ {translate(user_id, 'operator.limit_reached')}\n\n"
                    f"{error_msg}\n\n"
                    f"⏳ {translate(user_id, 'operator.time_remaining')}: *{time_msg}*\n\n"
                    f"{translate(user_id, 'operator.create_peer_after_time')}",
                    reply_markup=operator_main_menu(user_id),
                    parse_mode="Markdown"
                )
            else:
                await query.edit_message_text(
                    f"❌ {translate(user_id, 'operator.cannot_create_more_peers')}\n\n"
                    f"{error_msg}",
                    reply_markup=operator_main_menu(user_id),
                    parse_mode="Markdown"
                )
            return
    
    # Limpiar estado previo
    for key in ['waiting_for_peer_name', 'config_name_for_peer', 'waiting_for_peer_data',
                'waiting_for_admin_peer_name', 'config_name_for_admin_peer',
                'waiting_for_operator_peer_name', 'config_name_for_operator_peer']:
        if key in context.user_data:
            del context.user_data[key]
    
    # Guardar en el contexto que estamos esperando un nombre para esta configuración
    # Ahora tanto admin como operator usan el mismo flujo
    if is_operator(user_id):
        context.user_data['waiting_for_operator_peer_name'] = True
        context.user_data['config_name_for_operator_peer'] = config_name
    else:
        # Admin también usa el mismo flujo que operator
        context.user_data['waiting_for_operator_peer_name'] = True
        context.user_data['config_name_for_operator_peer'] = config_name
    
    # Obtener información de la configuración para mostrar detalles
    result = api_client.get_configuration_detail(config_name)
    if result.get("status"):
        config_data = result.get("data", {})
        address = config_data.get('Address', '10.21.0.0/24')
        listen_port = config_data.get('ListenPort', 'N/A')
        
        add_peer_title = translate(user_id, "peer_creation.add_peer", config=config_name)
        current_config = translate(user_id, "peer_creation.current_config")
        network = translate(user_id, "peer_creation.network", address=address)
        port_label = translate(user_id, "peer_creation.port_label", port=listen_port)
        message = f"{add_peer_title}\n\n"
        message += f"{current_config}\n"
        message += f"{network}\n"
        message += f"{port_label}\n\n"
    else:
        add_peer_title = translate(user_id, "peer_creation.add_peer", config=config_name)
        message = f"{add_peer_title}\n\n"
    
    send_name = translate(user_id, "peer_creation.send_name")
    requirements = translate(user_id, "peer_creation.requirements")
    req_chars = translate(user_id, "peer_creation.req_chars")
    req_length = translate(user_id, "peer_creation.req_length")
    req_example = translate(user_id, "peer_creation.req_example")
    send_now = translate(user_id, "peer_creation.send_now_or_cancel")
    message += f"{send_name}\n\n"
    message += f"{requirements}\n"
    message += f"{req_chars}\n"
    message += f"{req_length}\n"
    message += f"{req_example}\n\n"
    message += send_now
    
    if is_operator(user_id):
        keyboard = [[InlineKeyboardButton(translate(user_id, "actions.cancel"), callback_data="operator_main_menu")]]
    else:
        keyboard = [[InlineKeyboardButton(translate(user_id, "actions.cancel"), callback_data=f"cfg:{config_name}")]]
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def handle_download_peer_config(query, context: CallbackContext, peer_hash: str):
    """Descarga la configuración de un peer usando hash"""
    user_id = query.from_user.id
    
    await query.edit_message_text(translate(user_id, "operator.downloading"))
    
    try:
        # Obtener datos del peer desde el contexto
        peer_data = context.user_data.get(f'peer_{peer_hash}')
        
        # Si no está en el contexto, verificar si es operador y buscar en su DB
        if not peer_data and is_operator(user_id):
            operator_peer = operators_db.get_peer_by_hash(user_id, peer_hash)
            if operator_peer:
                # Reconstruir datos del peer
                peer_data = {
                    'config_name': operator_peer['config_name'],
                    'peer_name': operator_peer['peer_name'],
                    'public_key': operator_peer['public_key'],
                    'endpoint': operator_peer.get('endpoint'),  # Obtener endpoint guardado
                    # Nota: Para operadores, no tenemos las claves privadas en DB
                    # Solo permitiremos descargar plantilla
                }
        
        if not peer_data:
            await query.edit_message_text(
                translate(user_id, "errors.no_peer_info"),
                reply_markup=operator_main_menu(user_id) if is_operator(user_id) else main_menu(is_admin(user_id), is_operator(user_id), user_id)
            )
            return
        
        config_name = peer_data['config_name']
        peer_name = peer_data['peer_name']
        public_key = peer_data.get('public_key', '')
        private_key = peer_data.get('private_key', '')
        preshared_key = peer_data.get('preshared_key', '')
        allowed_ip = peer_data.get('allowed_ip', '10.21.0.2/32')
        endpoint = peer_data.get('endpoint', '')  # Obtener endpoint personalizado
        
        # Si es operador y no tiene clave privada, solo puede descargar plantilla
        if is_operator(user_id) and not private_key:
            await handle_operator_download_template(query, context, config_name, peer_name, public_key, endpoint, user_id)
            return
        
        # Obtener información del servidor (usar endpoint personalizado si existe)
        from config import WGD_API_BASE_URL
        import urllib.parse
        
        parsed_url = urllib.parse.urlparse(WGD_API_BASE_URL)
        server_host = parsed_url.hostname
        
        # Obtener información de la configuración
        config_result = api_client.get_configuration_detail(config_name)
        if not config_result.get("status"):
            await query.edit_message_text(
                translate(user_id, "errors.config_info_error"),
                reply_markup=operator_main_menu(user_id) if is_operator(user_id) else back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        config_data = config_result.get("data", {})
        listen_port = config_data.get('ListenPort', '51820')
        server_public_key = config_data.get('PublicKey', '')
        
        if not server_public_key:
            await query.edit_message_text(
                translate(user_id, "errors.server_key_error"),
                reply_markup=operator_main_menu(user_id) if is_operator(user_id) else back_button(f"cfg:{config_name}", user_id)
            )
            return
        
        # Usar endpoint personalizado si existe, de lo contrario usar el del servidor
        if endpoint:
            # endpoint ya viene en formato host:puerto
            endpoint_host, endpoint_port = endpoint.split(':')
        else:
            endpoint_host = server_host
            endpoint_port = listen_port
        
        # Construir el contenido del archivo .conf
        config_content = f"""[Interface]
PrivateKey = {private_key}
Address = {allowed_ip}
DNS = 1.1.1.1

[Peer]
PublicKey = {server_public_key}
AllowedIPs = 0.0.0.0/0
Endpoint = {endpoint_host}:{endpoint_port}
PersistentKeepalive = 21"""
        
        # Agregar pre-shared key si existe
        if preshared_key:
            config_content += f"\nPresharedKey = {preshared_key}"
        
        # Nombre del archivo
        filename = f"{peer_name}_{config_name}.conf"
        
        # Crear un archivo en memoria
        import io
        file_like = io.BytesIO(config_content.encode('utf-8'))
        file_like.name = filename
        
        # Primero, enviar el archivo
        await query.message.reply_document(
            document=InputFile(file_like, filename=filename),
            caption=translate(user_id, "operator.download_caption", peer_name=peer_name, config_name=config_name)
        )
        
        # Luego actualizar el mensaje original
        if is_operator(user_id):
            # Para operadores: botón para volver al menú
            keyboard = [
                [InlineKeyboardButton(translate(user_id, "actions.back_to_menu"), callback_data="operator_main_menu")],
                [InlineKeyboardButton(translate(user_id, "actions.download_again"), callback_data=f"download_config:{peer_hash}")]
            ]
            
            await query.edit_message_text(
                translate(user_id, "operator.download_success", filename=filename, host=endpoint_host, port=endpoint_port, ip=allowed_ip),
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        else:
            # Para admins: botones normales
            await query.edit_message_text(
                translate(user_id, "operator.download_success_admin", filename=filename, host=endpoint_host, port=endpoint_port, ip=allowed_ip),
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(translate(user_id, "actions.back_to_config"), callback_data=f"cfg:{config_name}"),
                        InlineKeyboardButton(translate(user_id, "actions.download_again"), callback_data=f"download_config:{peer_hash}")
                    ]
                ]),
                parse_mode="Markdown"
            )
        
    except Exception as e:
        logger.error(f"Error al descargar configuración: {str(e)}")
        await query.edit_message_text(
            translate(user_id, "operator.download_error", message=str(e)),
            reply_markup=operator_main_menu(user_id) if is_operator(user_id) else back_button("main_menu", user_id),
            parse_mode="Markdown"
        )

async def handle_schedule_jobs_menu(query, context: CallbackContext, config_name: str):
    """Muestra el menú inicial de Schedule Jobs con lista de peers"""
    user_id = query.from_user.id
    getting_peers_text = translate(user_id, "schedule.getting_peers", config=config_name)
    await query.edit_message_text(getting_peers_text)
    
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        error_msg = translate(user_id, "errors.api_error", message=result.get('message'))
        await query.edit_message_text(
            error_msg,
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if not peers:
        no_peers_text = translate(user_id, "errors.no_peers", config=config_name)
        await query.edit_message_text(
            no_peers_text,
            reply_markup=back_button(f"cfg:{config_name}", user_id)
        )
        return
    
    # Crear teclado con lista de peers
    keyboard = []
    for i, peer in enumerate(peers):
        peer_name = peer.get('name', f'Peer {i+1}')
        keyboard.append([
            InlineKeyboardButton(
                f"👤 {peer_name}",
                callback_data=f"schedule_job_peer:{config_name}:{i}"
            )
        ])
    
    # Botones de navegación
    back_text = translate(user_id, "menu.back")
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data=f"cfg:{config_name}")
    ])
    
    title = translate(user_id, "schedule.title", config=config_name)
    total_peers = translate(user_id, "schedule.total_peers", count=len(peers))
    select_peer = translate(user_id, "schedule.select_peer")
    
    message = f"{title}\n\n"
    message += f"{total_peers}\n\n"
    message += f"{select_peer}"
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def handle_schedule_job_peer_selected(query, context: CallbackContext, config_name: str, peer_index: int):
    """Muestra el menú de Schedule Jobs para un peer específico"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "schedule.getting_peer_info"))
    
    # Obtener información del peer usando el índice
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        error_msg = translate(user_id, "errors.api_error", message=result.get('message'))
        await query.edit_message_text(
            error_msg,
            reply_markup=back_button(f"schedule_jobs_menu:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    if peer_index < 0 or peer_index >= len(peers):
        await query.edit_message_text(
            translate(user_id, "errors.invalid_index"),
            reply_markup=back_button(f"schedule_jobs_menu:{config_name}", user_id)
        )
        return
    
    peer = peers[peer_index]
    public_key = peer.get('id', '')
    peer_name = peer.get('name', 'Desconocido')
    jobs = peer.get('jobs', [])
    
    # Guardar en el contexto para uso posterior
    context.user_data[f'schedule_peer_{config_name}_{peer_index}'] = {
        'public_key': public_key,
        'peer_name': peer_name
    }
    
    # Usar HTML en lugar de Markdown para evitar problemas de parsing
    peer_name_html = html_escape(peer_name)
    config_name_html = html_escape(config_name)
    
    title_text = translate(user_id, "schedule.for_peer", peer=peer_name_html)
    message = f"<b>{html_escape(title_text)}</b>\n\n"
    message += f"<b>{html_escape(translate(user_id, 'schedule.config_label'))}:</b> {config_name_html}\n"
    message += f"<b>{html_escape(translate(user_id, 'schedule.peer_label'))}:</b> {peer_name_html}\n\n"
    
    if jobs:
        active_jobs_text = translate(user_id, "schedule.active_jobs", count=len(jobs))
        message += f"<b>{html_escape(active_jobs_text)}</b>\n\n"
        for i, job in enumerate(jobs, 1):
            job_text = format_schedule_job_for_list(job, user_id)
            message += f"{i}. {html_escape(job_text)}\n"
        message += "\n"
    else:
        no_jobs_text = translate(user_id, "schedule.no_jobs")
        message += f"{html_escape(no_jobs_text)}\n"
    
    add_new_text = translate(user_id, "schedule.add_new")
    message += f"<b>{html_escape(add_new_text)}</b>"
    
    # Crear teclado
    keyboard = []
    
    # Botones para agregar jobs
    data_limit_text = translate(user_id, "schedule.data_limit_button")
    expiry_date_text = translate(user_id, "schedule.expiry_date_button")
    keyboard.append([
        InlineKeyboardButton(data_limit_text, callback_data=f"add_schedule_job_data:{config_name}:{peer_index}"),
        InlineKeyboardButton(expiry_date_text, callback_data=f"add_schedule_job_date:{config_name}:{peer_index}")
    ])
    
    # Si hay jobs, mostrar botones para eliminarlos
    if jobs:
        delete_job_text = translate(user_id, "schedule.delete_job")
        keyboard.append([
            InlineKeyboardButton(delete_job_text, callback_data=f"delete_schedule_job_all:{config_name}:{peer_index}")
        ])
    
    # Botones de navegación
    keyboard.append([
        InlineKeyboardButton(translate(user_id, "schedule.back_list"), callback_data=f"schedule_jobs_menu:{config_name}"),
        InlineKeyboardButton(translate(user_id, "schedule.update"), callback_data=f"schedule_job_peer:{config_name}:{peer_index}")
    ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )

async def handle_add_schedule_job_data(query, context: CallbackContext, config_name: str, peer_index: str):
    """Pide el valor para agregar un límite de datos en GB"""
    user_id = query.from_user.id
    idx = int(peer_index)
    
    # Obtener información del peer
    peer_data = context.user_data.get(f'schedule_peer_{config_name}_{idx}')
    if not peer_data:
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                f"❌ {translate(user_id, 'errors.get_peer_info_error', message=result.get('message'))}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
            )
            return
        
        peers = result.get("data", [])
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                f"❌ {translate(user_id, 'errors.invalid_index')}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
            )
            return
        
        peer = peers[idx]
        peer_data = {
            'public_key': peer.get('id', ''),
            'peer_name': peer.get('name', 'Desconocido')
        }
        context.user_data[f'schedule_peer_{config_name}_{idx}'] = peer_data
    
    peer_name = peer_data['peer_name']
    
    # Guardar en el contexto
    context.user_data['configuring_schedule_job'] = True
    context.user_data['schedule_job_config_name'] = config_name
    context.user_data['schedule_job_peer_index'] = idx
    context.user_data['schedule_job_public_key'] = peer_data['public_key']
    context.user_data['schedule_job_type'] = 'data'  # Tipo: data (total_data)
    
    # Usar HTML para evitar problemas de parsing
    peer_name_html = html_escape(peer_name)
    message = f"⏰ <b>{html_escape(translate(user_id, 'schedule.add_data_title', peer=peer_name_html))}</b>\n\n"
    message += html_escape(translate(user_id, "schedule.add_data_msg")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.add_data_example")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.add_data_auto")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.send_cancel"))
    
    # Guardar en el contexto que estamos esperando el valor
    context.user_data['waiting_for_schedule_job_value'] = True
    
    keyboard = [[InlineKeyboardButton(translate(user_id, "schedule.cancel_button"), callback_data=f"schedule_job_peer:{config_name}:{idx}")]]
    
    try:
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Error al mostrar formulario data job: {e}")
        await query.edit_message_text(
            "Error al mostrar formulario. Por favor intenta de nuevo.",
            reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
        )

async def handle_add_schedule_job_date(query, context: CallbackContext, config_name: str, peer_index: str):
    """Pide la fecha para agregar una fecha de expiración"""
    user_id = query.from_user.id
    idx = int(peer_index)
    
    # Obtener información del peer
    peer_data = context.user_data.get(f'schedule_peer_{config_name}_{idx}')
    if not peer_data:
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                f"❌ {translate(user_id, 'errors.get_peer_info_error', message=result.get('message'))}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
            )
            return
        
        peers = result.get("data", [])
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                f"❌ {translate(user_id, 'errors.invalid_index')}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
            )
            return
        
        peer = peers[idx]
        peer_data = {
            'public_key': peer.get('id', ''),
            'peer_name': peer.get('name', 'Desconocido')
        }
        context.user_data[f'schedule_peer_{config_name}_{idx}'] = peer_data
    
    peer_name = peer_data['peer_name']
    
    # Guardar en el contexto
    context.user_data['configuring_schedule_job'] = True
    context.user_data['schedule_job_config_name'] = config_name
    context.user_data['schedule_job_peer_index'] = idx
    context.user_data['schedule_job_public_key'] = peer_data['public_key']
    context.user_data['schedule_job_type'] = 'date'  # Tipo: date
    
    # Usar HTML para evitar problemas de parsing
    peer_name_html = html_escape(peer_name)
    message = f"⏰ <b>{html_escape(translate(user_id, 'schedule.add_date_title', peer=peer_name_html))}</b>\n\n"
    message += html_escape(translate(user_id, "schedule.add_date_msg")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.add_date_format")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.add_date_auto")) + "\n\n"
    message += html_escape(translate(user_id, "schedule.send_cancel"))
    
    # Guardar en el contexto que estamos esperando el valor
    context.user_data['waiting_for_schedule_job_value'] = True
    
    keyboard = [[InlineKeyboardButton(translate(user_id, "schedule.cancel_button"), callback_data=f"schedule_job_peer:{config_name}:{idx}")]]
    
    try:
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Error al mostrar formulario date job: {e}")
        await query.edit_message_text(
            "Error al mostrar formulario. Por favor intenta de nuevo.",
            reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id)
        )

async def handle_schedule_jobs_list(query, context: CallbackContext, config_name: str, peer_index: str, page: int = 0):
    """Muestra la lista paginada de Schedule Jobs"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "schedule.getting_peer_jobs"))
    
    # Obtener información del peer
    result = api_client.get_peers(config_name)
    if not result.get("status"):
        await query.edit_message_text(
            f"❌ {translate(user_id, 'errors.get_peer_info_error', message=result.get('message'))}",
            reply_markup=back_button(f"schedule_jobs_menu:{config_name}", user_id)
        )
        return
    
    peers = result.get("data", [])
    
    idx = int(peer_index)
    if idx < 0 or idx >= len(peers):
        await query.edit_message_text(
            f"❌ {translate(user_id, 'errors.invalid_index')}",
            reply_markup=back_button(f"schedule_jobs_menu:{config_name}", user_id)
        )
        return
    
    peer = peers[idx]
    peer_name = peer.get('name', 'Desconocido')
    jobs = peer.get('jobs', [])
    
    # Crear teclado paginado
    keyboard = []
    start_idx = page * 8
    end_idx = start_idx + 8
    page_jobs = jobs[start_idx:end_idx]
    
    for i, job in enumerate(page_jobs, start_idx):
        job_text = format_schedule_job_for_list(job, user_id)
        
        # Información del job
        keyboard.append([InlineKeyboardButton(f"{translate(user_id, 'peers.peer_number', number=i+1)}. {job_text}", callback_data="noop")])
        
        # Botón para eliminar este job - usando el callback_data correcto
        keyboard.append([
            InlineKeyboardButton(
                translate(user_id, "actions.delete_this_job"), 
                callback_data=f"delete_schedule_job_confirm:{config_name}:{idx}:{i}"
            )
        ])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton(translate(user_id, "menu.previous"), callback_data=f"page_schedule_jobs:{config_name}:{idx}:{page-1}")
        )
    
    if end_idx < len(jobs):
        nav_buttons.append(
            InlineKeyboardButton(translate(user_id, "menu.next"), callback_data=f"page_schedule_jobs:{config_name}:{idx}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botones de acción
    keyboard.append([
        InlineKeyboardButton(translate(user_id, "schedule.add_new_button"), callback_data=f"add_schedule_job_data:{config_name}:{idx}"),
        InlineKeyboardButton(translate(user_id, "schedule.delete_one_button"), callback_data=f"delete_schedule_job_all:{config_name}:{idx}")
    ])
    keyboard.append([
        InlineKeyboardButton(translate(user_id, "menu.back"), callback_data=f"schedule_job_peer:{config_name}:{idx}")
    ])
    
    total_jobs = len(jobs)
    total_pages = (total_jobs - 1) // 8 + 1
    
    message = f"⏰ *Schedule Jobs para {peer_name}*\n\n"
    message += f"Página {page + 1} de {total_pages}\n"
    message += f"Total: {total_jobs} jobs\n\n"
    message += "Selecciona 'Eliminar este Job' para eliminar un job específico."
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def handle_delete_schedule_job_confirm(query, context: CallbackContext, config_name: str, peer_index: str, job_index: str = None):
    """Muestra confirmación para eliminar un Schedule Job individual - CORREGIDO"""
    user_id = query.from_user.id  # FIX: Define user_id to prevent NameError
    
    try:
        idx = int(peer_index)
        
        # Obtener información actualizada del peer
        await query.edit_message_text(translate(user_id, "schedule.getting_jobs"))
        
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                f"❌ Error al obtener información del peer: {result.get('message')}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        peers = result.get("data", [])
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                f"❌ Índice de peer inválido",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        peer = peers[idx]
        peer_name = peer.get('name', 'Desconocido')
        # Escapar caracteres
        peer_name = escape_markdown(peer_name)
        config_name = escape_markdown(config_name)
        jobs = peer.get('jobs', [])
        
        if not jobs:
            await query.edit_message_text(
                f"ℹ️ No hay jobs programados en {peer_name}.",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        if job_index is None or job_index == "all":
            # Mostrar lista de jobs para eliminar uno específico
            keyboard = []
            for i, job in enumerate(jobs):
                job_text = format_schedule_job_for_list(job, user_id)
                keyboard.append([
                    InlineKeyboardButton(
                        f"{i+1}. {job_text}", 
                        callback_data=f"delete_schedule_job_final:{config_name}:{idx}:{i}"
                    )
                ])
            
            keyboard.append([
                InlineKeyboardButton(translate(user_id, "schedule.back_list"), callback_data=f"schedule_job_peer:{config_name}:{idx}")
            ])
            
            message = translate(user_id, "schedule.delete_confirm_title", peer=peer_name) + "\n\n"
            message += translate(user_id, "schedule.delete_select") + "\n\n"
            
            await query.edit_message_text(
                message,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
            return
        
        # Confirmación para eliminar un job específico
        job_idx = int(job_index)
        if job_idx < 0 or job_idx >= len(jobs):
            await query.edit_message_text(
                f"❌ Índice de job inválido",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        job = jobs[job_idx]
        job_id = job.get('JobID')
        
        if not job_id:
            await query.edit_message_text(
                f"❌ No se pudo obtener el JobID",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        # Formatear información del job
        action = job.get('Action', 'N/A')
        field = job.get('Field', 'N/A')
        value = job.get('Value', 'N/A')
        
        if field == "total_data":
            field_display = translate(user_id, "schedule.data_limit_label", value=value)
        elif field == "date":
            field_display = translate(user_id, "schedule.expiry_date_label", value=value)
        else:
            field_display = f"{field}: {value}"
        
        message = f"{translate(user_id, 'schedule.delete_confirm_single')}\n\n"
        message += f"{translate(user_id, 'schedule.delete_confirm_msg')}\n\n"
        message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name}\n"
        message += f"*{translate(user_id, 'schedule.config_label')}* {config_name}\n"
        message += f"*{translate(user_id, 'schedule.action_label')}* {action.upper()}\n"
        message += f"*{field_display}*\n\n"
        message += translate(user_id, "schedule.irreversible")
        
        # CORREGIDO: Usar el formato simplificado en lugar de confirmation_menu
        keyboard = [
            [
                InlineKeyboardButton(translate(user_id, "schedule.yes_delete"), callback_data=f"delete_schedule_job_execute:{config_name}:{idx}:{job_idx}"),
                InlineKeyboardButton(translate(user_id, "schedule.no_cancel"), callback_data=f"schedule_job_peer:{config_name}:{idx}")
            ]
        ]
        
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
        
    except Exception as e:
        logger.error(f"Error en confirmación de eliminación: {str(e)}")
        await query.edit_message_text(
            f"❌ Error al procesar la solicitud: {str(e)}",
            reply_markup=back_button(f"schedule_job_peer:{config_name}:{peer_index}")
        )

async def handle_delete_schedule_job_execute(query, context: CallbackContext, config_name: str, peer_index: str, job_index: str):
    """Ejecuta la eliminación de un Schedule Job individual"""
    user_id = query.from_user.id  # FIX: Define user_id to prevent NameError
    
    try:
        idx = int(peer_index)
        job_idx = int(job_index)
        
        await query.edit_message_text(translate(user_id, "schedule.deleting"))
        
        # Obtener información actualizada del peer
        result = api_client.get_peers(config_name)
        if not result.get("status"):
            await query.edit_message_text(
                f"❌ Error al obtener información del peer: {result.get('message')}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        peers = result.get("data", [])
        if idx < 0 or idx >= len(peers):
            await query.edit_message_text(
                f"❌ Índice de peer inválido",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        peer = peers[idx]
        peer_name = peer.get('name', 'Desconocido')
        jobs = peer.get('jobs', [])
        
        if job_idx < 0 or job_idx >= len(jobs):
            await query.edit_message_text(
                f"❌ Índice de job inválido",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        job = jobs[job_idx]
        job_id = job.get('JobID')
        public_key = peer.get('id', '')
        
        if not job_id or not public_key:
            await query.edit_message_text(
                f"❌ No se pudo obtener la información necesaria",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}")
            )
            return
        
        # Formatear información del job para mostrar
        job_info = format_schedule_job_for_list(job, user_id)
        
        # Intentar eliminar el job
        result = api_client.delete_schedule_job(config_name, public_key, job_id, job_data=job)
        
        if result.get("status"):
            # ESCAPAR CARACTERES HTML
            peer_name_escaped = peer_name
            job_info_escaped = job_info
            config_name_escaped = config_name
            
            await query.edit_message_text(
                f"{translate(user_id, 'schedule.delete_success_title')}\n\n"
                f"*{translate(user_id, 'schedule.peer_label')}* {peer_name_escaped}\n"
                f"*{translate(user_id, 'schedule.job_label')}* {job_info_escaped}\n\n"
                f"{translate(user_id, 'schedule.delete_permanent')}",
                reply_markup=back_button(f"schedule_job_peer:{config_name}:{idx}", user_id),
                parse_mode="Markdown"  # Markdown format
            )
        else:
            error_msg = result.get('message', 'Error desconocido')
            
            # Ofrecer opciones alternativas
            keyboard = [
                [
                    InlineKeyboardButton(translate(user_id, "actions.try_again"), callback_data=f"delete_schedule_job_execute:{config_name}:{idx}:{job_idx}"),
                    InlineKeyboardButton(translate(user_id, "actions.view_list"), callback_data=f"schedule_job_peer:{config_name}:{idx}")
                ],
                [
                    InlineKeyboardButton(translate(user_id, "menu.help"), callback_data="help"),
                    InlineKeyboardButton(translate(user_id, "menu.main"), callback_data="main_menu")
                ]
            ]
            
            await query.edit_message_text(
                f"❌ *{translate(user_id, 'schedule.delete_error_title')}*\n\n"
                f"*{translate(user_id, 'schedule.job_label')}* {job_info_escaped}\n"
                f"*Error:* {error_msg}\n\n"
                f"{translate(user_id, 'schedule.solutions')}",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"  # Markdown format
            )
    
    except Exception as e:
        logger.error(f"Error al eliminar schedule job: {str(e)}", exc_info=True)
        error_msg = str(e)
        await query.edit_message_text(
            f"❌ *{translate(user_id, 'schedule.delete_error_title')}*\n\n"
            f"*Error:* {error_msg}\n\n",
            reply_markup=back_button(f"schedule_job_peer:{config_name}:{peer_index}", user_id),
            parse_mode="Markdown"  # Markdown format
        )

async def handle_system_status(query):
    """Muestra el estado del sistema"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "system.getting_stats"))
    
    result = api_client.get_system_status()
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("system_status", user_id)
        )
        return
    
    status_data = result.get("data", {})
    formatted_text = format_system_status(status_data, user_id)
    
    await query.edit_message_text(
        formatted_text,
        reply_markup=refresh_button("system_status", user_id),
        parse_mode="Markdown"
    )

async def handle_protocols(query):
    """Muestra los protocolos habilitados"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "protocols.getting"))
    
    result = api_client.get_protocols()
    
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("protocols", user_id)
        )
        return
    
    protocols = result.get("data", [])
    
    if not protocols:
        await query.edit_message_text(
            translate(user_id, "errors.no_configs"),
            reply_markup=refresh_button("protocols", user_id)
        )
        return
    
    message = translate(user_id, "protocols.title") + "\n\n"
    
    for protocol in protocols:
        if protocol in ["wg", "awg"]:
            message += translate(user_id, f"protocols.{protocol}") + "\n"
        else:
            emoji = "✅" if protocol in ["wg", "awg"] else "⚙️"
            message += f"{emoji} {protocol.upper()}\n"
    
    message += "\n" + translate(user_id, "protocols.notes")
    
    await query.edit_message_text(
        message,
        reply_markup=refresh_button("protocols", user_id),
        parse_mode="Markdown"
    )

async def handle_stats(query):
    """Muestra estadísticas específicas de WireGuard sin datos de transferencia"""
    user_id = query.from_user.id
    await query.edit_message_text(translate(user_id, "system.getting_stats"))
    
    # Obtener todas las configuraciones para calcular estadísticas
    configs_result = api_client.get_configurations()
    
    if not configs_result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=configs_result.get('message', 'Error desconocido')),
            reply_markup=refresh_button("stats", user_id)
        )
        return
    
    configs = configs_result.get("data", [])
    
    if not configs:
        await query.edit_message_text(
            translate(user_id, "errors.no_configs"),
            reply_markup=refresh_button("stats", user_id)
        )
        return
    
    lines = []
    lines.append(translate(user_id, "system.status") + "\n")
    
    total_peers = 0
    total_connected = 0
    
    # Calcular estadísticas de todas las configuraciones
    for config in configs:
        config_name = config.get('Name', 'Desconocido')
        config_peers = config.get('TotalPeers', 0)
        config_connected = config.get('ConnectedPeers', 0)
        
        total_peers += config_peers
        total_connected += config_connected
    
    # Estadísticas generales
    lines.append(translate(user_id, "system.total_configs", count=len(configs)))
    lines.append(translate(user_id, "system.total_peers", count=total_peers))
    lines.append(translate(user_id, "system.connected_peers", count=total_connected))
    
    if total_peers > 0:
        connection_rate = (total_connected / total_peers) * 100
        lines.append(translate(user_id, "system.connection_rate", percent=connection_rate) + "\n")
    else:
        lines.append("\n")
    
    # Configuraciones individuales (mostrar solo las principales)
    lines.append(translate(user_id, "system.active_configs"))
    
    # Ordenar configuraciones por número de peers conectados (más activas primero)
    sorted_configs = sorted(configs, key=lambda x: x.get('ConnectedPeers', 0), reverse=True)
    
    for config in sorted_configs[:5]:  # Mostrar solo las primeras 5 configuraciones
        name = config.get('Name', 'Desconocido')
        peers = config.get('TotalPeers', 0)
        connected = config.get('ConnectedPeers', 0)
        listen_port = config.get('ListenPort', 'N/A')
        
        status_emoji = "✅" if connected > 0 else "⚠️"
        lines.append(f"   {status_emoji} **{name}** ({translate(user_id, 'system.port', port=listen_port)})")
        lines.append(f"      👥 {ranslatet(user_id, 'system.connected', connected=connected, peers=peers)}")
    
    if len(configs) > 5:
        lines.append(translate(user_id, "system.and_more", count=len(configs) - 5))
    
    # Agregar timestamp de la última actualización
    from datetime import datetime
    lines.append(translate(user_id, "system.last_update", date=datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    
    formatted_text = "\n".join(lines)
    
    await query.edit_message_text(
        formatted_text,
        reply_markup=refresh_button("stats", user_id),
        parse_mode="Markdown"
    )

async def handle_help(query):
    """Muestra la ayuda"""
    user_id = query.from_user.id
    
    if is_operator(user_id):
        help_text = translate(user_id, "help.operator")
        
        await query.edit_message_text(
            help_text,
            reply_markup=operator_main_menu(user_id),
            parse_mode="Markdown"
        )
    else:
        help_text = translate(user_id, "help.admin")
        
        await query.edit_message_text(
            help_text,
            reply_markup=main_menu(is_admin(user_id), is_operator(user_id), user_id),
            parse_mode="Markdown"
        )

async def handle_operators_list(query, context: CallbackContext):
    """Muestra la lista de operadores"""
    user_id = query.from_user.id
    
    if not is_admin(user_id):
        await query.edit_message_text(
            translate(user_id, "errors.access_denied"),
            reply_markup=main_menu(is_admin(user_id), is_operator(user_id), user_id),
            parse_mode="Markdown"
        )
        return
    
    await query.edit_message_text(translate(user_id, "operators.getting_info"))
    
    # Obtener información de todos los operadores
    operators_info = []
    
    # Filtrar solo usuarios con rol operator
    operator_users = {uid: info for uid, info in ALLOWED_USERS.items() 
                     if info.get('role') == ROLE_OPERATOR}
    
    if not operator_users:
        await query.edit_message_text(
            translate(user_id, "errors.no_operators"),
            reply_markup=refresh_button("operators_list", user_id),
            parse_mode="Markdown"
        )
        return
    
    # Construir mensaje con información detallada
    message_lines = [translate(user_id, "operators.title") + "\n"]
    
    total_peers_created = 0
    
    for uid, user_info in operator_users.items():
        user_name = user_info.get('name', f'ID: {uid}')
        
        # Traducir nombre si es el formato por defecto "Operator X" o "Operador X"
        import re
        match = re.search(r'(?:Operator|Operador)\s+(\d+)', user_name, re.IGNORECASE)
        if match:
            op_num = match.group(1)
            user_name = translate(user_id, "operators.operator_name", number=op_num)
            
        user_name = escape_markdown(user_name)
        
        # Obtener peers creados por este operador
        user_peers = operators_db.get_user_peers(uid)
        num_peers = len(user_peers)
        total_peers_created += num_peers
        
        # Verificar si puede crear otro peer
        can_create, error_msg, next_allowed = can_operator_create_peer(uid)
        
        # Formatear información del operador
        message_lines.append(f"\n**{user_name}**")
        message_lines.append(f"  👤 ID: `{uid}`")
        message_lines.append(f"  📊 {ranslatet(user_id, 'operators.peers_created')}: {num_peers}")
        
        # Información del último peer creado
        if user_peers:
            user_peers.sort(key=lambda x: x.get('created_at', ''), reverse=True)
            last_peer = user_peers[0]
            
            # Usamos datetime ya importado al principio del archivo
            try:
                last_created = datetime.fromisoformat(last_peer.get('created_at', ''))
                last_created_str = last_created.strftime("%d/%m/%Y %H:%M")
            except:
                last_created_str = translate(user_id, "errors.unknown_date")
            
            peer_name = escape_markdown(last_peer.get('peer_name', ''))
            config_name = escape_markdown(last_peer.get('config_name', ''))
            message_lines.append(f"  {translate(user_id, 'operators.last_peer', name=peer_name, date=last_created_str)}")
            message_lines.append(f"  {translate(user_id, 'operators.config', name=config_name)}")
            
            # Mostrar endpoint si está disponible
            endpoint = last_peer.get('endpoint')
            if endpoint:
                message_lines.append(f"  🌐 {ranslatet(user_id, 'operators.endpoint_label')}: `{endpoint}`")
        
        # Estado de creación
        if can_create:
            message_lines.append(f"  {translate(user_id, 'operators.can_create_now')}")
        else:
            if next_allowed:
                now = datetime.now()
                remaining = next_allowed - now
                hours = int(remaining.total_seconds() // 3600)
                minutes = int((remaining.total_seconds() % 3600) // 60)
                
                if hours > 0:
                    time_msg = f"{hours}h {minutes}m"
                else:
                    time_msg = f"{minutes}m"
                
                message_lines.append(f"  {translate(user_id, 'operators.can_create_in', time=time_msg)}")
            else:
                message_lines.append(f"  {translate(user_id, 'operators.cannot_create')}")
    
    # Resumen general
    message_lines.append(f"\n{translate(user_id, 'operators.summary')}")
    message_lines.append(translate(user_id, "operators.total_operators", count=len(operator_users)))
    message_lines.append(translate(user_id, "operators.total_peers", count=total_peers_created))
    # Usamos datetime ya importado al principio del archivo
    message_lines.append(translate(user_id, "operators.last_update", date=datetime.now().strftime('%d/%m/%Y %H:%M:%S')))
    
    message = "\n".join(message_lines)
    
    # Crear teclado con acciones adicionales
    keyboard = [
        [
            InlineKeyboardButton(translate(user_id, "menu.refresh"), callback_data="operators_list"),
            InlineKeyboardButton(translate(user_id, "operators.detailed_button"), callback_data="operators_detailed")
        ],
        [
            InlineKeyboardButton(translate(user_id, "menu.main"), callback_data="main_menu")
        ]
    ]
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# ================= MANEJO DE MENSAJES DE TEXTO ================= #
async def text_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Maneja mensajes de texto"""
    if not is_allowed(update):
        return
    
    message_text = update.message.text.strip()
    user_id = update.effective_user.id
    
    # Comando /cancel (mantener funcionalidad pero no mencionarlo en ayuda)
    if message_text.lower() == '/cancel':
        # Limpiar estado de creación de peer para operador/admin
        if context.user_data.get('waiting_for_operator_peer_name', False) or \
           context.user_data.get('waiting_for_operator_peer_endpoint', False):
            for key in ['waiting_for_operator_peer_name', 'config_name_for_operator_peer',
                       'operator_peer_name', 'waiting_for_operator_peer_endpoint']:
                if key in context.user_data:
                    del context.user_data[key]
            
            await update.message.reply_text(
                translate(user_id, "input.creation_cancel"),
                reply_markup=operator_main_menu() if is_operator(user_id) else main_menu(is_admin(user_id), is_operator(user_id))
            )
            return
        
        # Limpiar estado de schedule job si está activo
        if context.user_data.get('waiting_for_schedule_job_value', False):
            for key in ['configuring_schedule_job', 'schedule_job_config_name', 'schedule_job_peer_index',
                       'schedule_job_public_key', 'schedule_job_type', 
                       'waiting_for_schedule_job_value']:
                if key in context.user_data:
                    del context.user_data[key]
            
            await update.message.reply_text(
                translate(user_id, "input.schedule_cancel"),
                reply_markup=operator_main_menu() if is_operator(user_id) else main_menu(is_admin(user_id), is_operator(user_id))
            )
            return
        
        # Limpiar estado de agregar peer normal
        for key in ['waiting_for_peer_name', 'config_name_for_peer', 'waiting_for_peer_data']:
            if key in context.user_data:
                del context.user_data[key]
        
        if is_operator(user_id):
            await update.message.reply_text(
                translate(user_id, "input.operation_cancel_user"),
                reply_markup=operator_main_menu()
            )
        else:
            await update.message.reply_text(
                translate(user_id, "input.operation_cancel_admin"),
                reply_markup=main_menu(is_admin(user_id), is_operator(user_id))
            )
        return
    
    # Si es operador, solo permitir flujos específicos
    if is_operator(user_id):
        # Permitir el comando /help
        if message_text.lower() == '/help':
            # Ya está manejado por help_command, pero lo redirigimos
            await help_command(update, context)
            return
        
        # Permitir el comando /start
        if message_text.lower() == '/start':
            # Ya está manejado por start_command, pero lo redirigimos
            await start_command(update, context)
            return
        
    # Verificar si estamos en un flujo permitido para operadores
    if (context.user_data.get('waiting_for_operator_peer_name', False) or 
        context.user_data.get('waiting_for_operator_peer_endpoint', False) or  # ¡NUEVA CONDICIÓN!
        context.user_data.get('waiting_for_schedule_job_value', False) or
        context.user_data.get('waiting_for_peer_name', False)):
    # Continuar con el flujo normal
        pass
    else:
    # Si no está en un flujo permitido, ignorar el mensaje
        await update.message.reply_text(
            translate(user_id, "errors.operators_only_menu"),
            reply_markup=operator_main_menu(),
            parse_mode=None
        )
        return
    
    # Verificar si estamos esperando un valor para un Schedule Job
    if context.user_data.get('waiting_for_schedule_job_value', False):
        config_name = context.user_data.get('schedule_job_config_name')
        peer_index = context.user_data.get('schedule_job_peer_index')
        job_type = context.user_data.get('schedule_job_type')  # 'data' o 'date'
        
        if not all([config_name, peer_index, job_type]):
            await update.message.reply_text(
                translate(user_id, "errors.schedule_config_error"),
                parse_mode=None
            )
            return
        
        value = message_text.strip()
        
        # Obtener información del peer
        peer_data = context.user_data.get(f'schedule_peer_{config_name}_{peer_index}')
        if not peer_data:
            await update.message.reply_text(
                translate(user_id, "errors.peer_not_found"),
                parse_mode=None
            )
            return
        
        public_key = peer_data['public_key']
        peer_name = peer_data['peer_name']
        
        # Validar según el tipo
        if job_type == 'data':
            # Validar que sea un número
            if not value.isdigit():
                await update.message.reply_text(
                    translate(user_id, "schedule.invalid_number"),
                    parse_mode=None
                )
                return
            
            field = "total_data"
            field_display = translate(user_id, "schedule.data_limit")
            processed_value = value  # El número tal cual
            value_display = f"{value} GB"
            
        else:  # job_type == 'date'
            # Validar formato de fecha dd/mm/aaaa
            import re
            from datetime import datetime
            
            if not re.match(r'^\d{1,2}/\d{1,2}/\d{4}$', value):
                await update.message.reply_text(
                    translate(user_id, "schedule.invalid_date_format"),
                    parse_mode=None
                )
                return
            
            try:
                # Validar que sea una fecha válida
                day, month, year = map(int, value.split('/'))
                datetime(year, month, day)
                
                # Convertir a formato YYYY-MM-DD HH:MM:SS
                field = "date"
                field_display = translate(user_id, "schedule.expiry_date")
                processed_value = f"{year:04d}-{month:02d}-{day:02d} 00:00:00"
                value_display = value
                
            except ValueError:
                await update.message.reply_text(
                    translate(user_id, "schedule.invalid_date_value"),
                    parse_mode=None
                )
                return
        
        # Crear el objeto job
        job_data = {
            "Field": field,
            "Value": processed_value,
            "Operator": "lgt"
        }
        
        # Mensaje de progreso
        status_msg = await update.message.reply_text(translate(user_id, "input.creating_job"))
        
        # Enviar a la API
        result = api_client.create_schedule_job(config_name, public_key, job_data)
        
        # Limpiar el contexto
        for key in ['configuring_schedule_job', 'schedule_job_config_name', 'schedule_job_peer_index',
                   'schedule_job_public_key', 'schedule_job_type', 'waiting_for_schedule_job_value']:
            if key in context.user_data:
                del context.user_data[key]
        
        if result.get("status"):
            # Variables para el mensaje
            peer_name_escaped = peer_name
            config_name_escaped = config_name
            field_display_escaped = field_display
            value_display_escaped = value_display
            
            message = translate(user_id, "input.job_created_title") + "\n\n"
            message += f"*{translate(user_id, 'schedule.peer_label')}* {peer_name_escaped}\n"
            message += f"*{translate(user_id, 'schedule.config_label')}* {config_name_escaped}\n"
            message += f"*{translate(user_id, 'schedule.action_label')}* RESTRICT\n"
            message += f"*{translate(user_id, 'input.field')}* {field_display_escaped}\n"
            message += f"*{translate(user_id, 'input.value')}* {value_display_escaped}\n\n"
            message += translate(user_id, "input.job_created_msg")
            
            keyboard = [
                [
                    InlineKeyboardButton(translate(user_id, "input.back_schedule"), 
                                        callback_data=f"schedule_job_peer:{config_name}:{peer_index}"),
                    InlineKeyboardButton(translate(user_id, "input.add_another"), 
                                        callback_data=f"schedule_job_peer:{config_name}:{peer_index}")
                ],
                [InlineKeyboardButton(translate(user_id, "menu.main"), callback_data="main_menu")]
            ]
            
            await status_msg.edit_text(
                message,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        
        return
    
    # Verificar si operador está enviando nombre para peer
# Busca esta sección y actualízala:
    elif context.user_data.get('waiting_for_operator_peer_name', False):
        config_name = context.user_data.get('config_name_for_operator_peer')
    
        # Validar el nombre
        if not message_text or len(message_text) > 32:
            await update.message.reply_text(
                translate(user_id, "peer_creation.invalid_name_length"),
                parse_mode=None
            )
            return
    
        # Verificar caracteres válidos
        import re
        if not re.match(r'^[a-zA-Z0-9\-_]+$', message_text):
            await update.message.reply_text(
                "❌ Nombre inválido. Solo se permiten letras, números, guiones y guiones bajos.\n"
                "Por favor, envía un nombre válido o escribe /cancel para cancelar.",
                 parse_mode=None
            )
            return
    
        peer_name = message_text

        # Guardar el nombre y cambiar al estado de espera del endpoint
        context.user_data['operator_peer_name'] = peer_name
        context.user_data['waiting_for_operator_peer_endpoint'] = True
        context.user_data['waiting_for_operator_peer_name'] = False
    
        await update.message.reply_text(
            translate(user_id, "peer_creation.name_accepted", name=peer_name) + "\n\n" +
            translate(user_id, "peer_creation.send_endpoint") + "\n\n" +
            translate(user_id, "peer_creation.endpoint_format") + "\n" +
            translate(user_id, "peer_creation.endpoint_examples") + "\n\n" +
            "Envía el endpoint ahora o escribe */cancel* para cancelar.",
            parse_mode="Markdown"
        )
        return      

    # Verificar si operador está enviando endpoint para peer
    elif context.user_data.get('waiting_for_operator_peer_endpoint', False):
        endpoint = message_text.strip()
        
        # Validar formato básico de endpoint
        import re
        if not re.match(r'^[a-zA-Z0-9\.\-]+:\d+$', endpoint):
            await update.message.reply_text(
                translate(user_id, "peer_creation.invalid_endpoint_format"),
                parse_mode=None
            )
            return    

        # Verificar que el puerto sea válido
        try:
            host, port = endpoint.split(':')
            port_num = int(port)
            if port_num < 1 or port_num > 65535:
                raise ValueError
        except:
            await update.message.reply_text(
                translate(user_id, "peer_creation.invalid_port"),
                parse_mode=None
            )
            return

        # Obtener el nombre y configuración guardados
        peer_name = context.user_data.get('operator_peer_name')
        config_name = context.user_data.get('config_name_for_operator_peer')
        
        # Limpiar estados
        for key in ['waiting_for_operator_peer_endpoint', 'operator_peer_name', 'config_name_for_operator_peer']:
            if key in context.user_data:
                del context.user_data[key]
        
        # Generar el peer con el endpoint proporcionado
        await generate_peer_automatically(update, context, config_name, peer_name, user_id, endpoint)
        return

        # Limpiar el estado
        del context.user_data['waiting_for_operator_peer_name']
        del context.user_data['config_name_for_operator_peer']
        
        # Generar el peer automáticamente (para operador)
        await generate_peer_automatically(update, context, config_name, peer_name, user_id)
        return
    
    # Verificar si estamos esperando un nombre para generar un peer automáticamente
    elif context.user_data.get('waiting_for_peer_name', False):
        config_name = context.user_data.get('config_name_for_peer')
        
        # Validar el nombre
        if not message_text or len(message_text) > 32:
            await update.message.reply_text(
                translate(user_id, "peer_creation.invalid_name_length"),
                parse_mode=None
            )
            return
        
        # Verificar caracteres válidos
        import re
        if not re.match(r'^[a-zA-Z0-9\-_]+$', message_text):
            await update.message.reply_text(
                "❌ Nombre inválido. Solo se permiten letras, números, guiones y guiones bajos.\n"
                "Por favor, envía un nombre válido o escribe /cancel para cancelar.",
                parse_mode=None
            )
            return
        
        peer_name = message_text
        
        # Limpiar el estado
        del context.user_data['waiting_for_peer_name']
        del context.user_data['config_name_for_peer']
        
        # Generar el peer automáticamente
        await generate_peer_automatically(update, context, config_name, peer_name, user_id)
        return
    
    # Si no es ninguno de los casos anteriores y es operador, mostrar mensaje específico
    elif is_operator(user_id):
        await update.message.reply_text(
            "❌ Los operadores solo pueden usar los botones del menú.\n\n"
            "Por favor, usa /start para ver el menú de opciones.",
            reply_markup=operator_main_menu(),
            parse_mode=None
        )
        return
    
    # Si es admin y no es un flujo conocido
    elif is_admin(user_id):
        await update.message.reply_text(
            "No entiendo ese comando. Usa /help para ver los comandos disponibles o selecciona una opción del menú.\n\n"
            "También puedes usar /cancel si tienes una operación en curso.",
            reply_markup=main_menu(is_admin(user_id), is_operator(user_id)),
            parse_mode=None
        )

async def generate_peer_automatically(update: Update, context: ContextTypes.DEFAULT_TYPE, config_name: str, peer_name: str, user_id: int, endpoint: str = None):
    """Genera un peer automáticamente con el nombre y endpoint proporcionado"""
    
    # SI ES OPERADOR: VERIFICACIÓN DOBLE DE SEGURIDAD
    if is_operator(user_id):
        logger.info(f"Verificación doble para operador {user_id}")
        can_create, error_key, next_allowed = can_operator_create_peer(user_id)
        
        if not can_create:
            if next_allowed:
                remaining = next_allowed - datetime.now()
                hours = int(remaining.total_seconds() // 3600)
                minutes = int((remaining.total_seconds() % 3600) // 60)
                
                time_msg = translate(user_id, "rate_limit.hours_minutes", hours=hours, minutes=minutes) if hours > 0 else translate(user_id, "rate_limit.minutes", minutes=minutes)
                
                await update.message.reply_text(
                    f"{translate(user_id, 'rate_limit.title')}\n\n"
                    f"{translate(user_id, error_key, time=time_msg)}\n\n"
                    f"{translate(user_id, 'rate_limit.remaining', time=time_msg)}\n\n"
                    f"{translate(user_id, 'rate_limit.can_create_later')}",
                    reply_markup=operator_main_menu(user_id),
                    parse_mode="Markdown"
                )
                return
            else:
                await update.message.reply_text(
                    f"{translate(user_id, 'rate_limit.no_more_peers')}\n\n"
                    f"{translate(user_id, error_key or 'errors.access_denied')}",
                    reply_markup=operator_main_menu(user_id),
                    parse_mode="Markdown"
                )
                return
    
    await update.message.reply_text(translate(user_id, "peer_creation.generating", name=peer_name, config=config_name))
    
    # 1. Generar claves WireGuard y pre-shared key
    private_key, public_key = generate_wireguard_keys()
    preshared_key = generate_preshared_key()
    
    # 2. Obtener IPs disponibles usando el endpoint de la API (MÉTODO SEGURO)
    available_ips_result = api_client.get_available_ips(config_name)
    allowed_ip = None
    
    if available_ips_result.get("status"):
        # Obtener las IPs disponibles por red
        available_ips_by_network = available_ips_result.get("data", {})
        
        # Intentar asignar IP de la primera red disponible
        for network, available_ips in available_ips_by_network.items():
            if available_ips:
                # Usar la primera IP disponible de la red
                allowed_ip = available_ips[0]
                logger.info(f"[IP] Asignada IP disponible: {allowed_ip} de la red {network}")
                break
    
    # 3. Fallback: Si no hay IPs disponibles en API, calcular manualmente (respaldo)
    if not allowed_ip:
        logger.warning(f"[IP] No se encontraron IPs disponibles en API, usando cálculo manual")
        
        # Obtener información de la configuración
        config_result = api_client.get_configuration_detail(config_name)
        if not config_result.get("status"):
            await update.message.reply_text(
                translate(user_id, "errors.api_error", message=config_result.get('message', 'Error desconocido')),
                parse_mode=None
            )
            return
        
        config_data = config_result.get("data", {})
        address = config_data.get('Address', '10.21.0.0/24')
        
        # Obtener IPs usadas
        peers_result = api_client.get_peers(config_name)
        used_ips = []
        if peers_result.get("status"):
            peers = peers_result.get("data", [])
            for peer in peers:
                peer_ip = peer.get('allowed_ip', '')
                if peer_ip and '/' in peer_ip:
                    ip_part = peer_ip.split('/')[0]
                    used_ips.append(ip_part)
        
        # Encontrar IP disponible
        try:
            network = ipaddress.ip_network(address, strict=False)
            ip_found = None
            
            # Empezar desde .2 (.1 suele ser el servidor)
            start_ip = 2
            for i in range(start_ip, 255):
                ip = f"{network.network_address + i}"
                if ip not in used_ips:
                    ip_found = ip
                    break
            
            if not ip_found:
                ip_found = f"{network.network_address + start_ip}"
                
            allowed_ip = f"{ip_found}/32"
            logger.info(f"[IP] IP calculada manualmente: {allowed_ip}")
            
        except Exception as e:
            logger.error(f"[IP] Error calculando IP: {e}")
            allowed_ip = "10.21.0.2/32"
            logger.warning(f"[IP] Usando IP por defecto: {allowed_ip}")
    
    # 5. Preparar datos para la API - FORMATO EXACTO
    peer_data = {
        "name": peer_name,
        "public_key": public_key,
        "private_key": private_key,
        "allowed_ips": allowed_ip,
        "dns": "1.1.1.1",
        "persistent_keepalive": 21,
        "mtu": 1420,
        "preshared_key": preshared_key
    }
    
    # 6. Enviar a la API
    await update.message.reply_text(translate(user_id, "peer_creation.sending_data"))
    
    result = api_client.add_peer(config_name, peer_data)
    
    if result.get("status"):
        # Generar un hash para identificar el peer
        peer_hash = create_peer_hash(config_name, public_key, peer_name)
        
        # Guardar datos del peer en el contexto para descarga posterior
        context.user_data[f'peer_{peer_hash}'] = {
            'config_name': config_name,
            'peer_name': peer_name,
            'public_key': public_key,
            'private_key': private_key,
            'preshared_key': preshared_key,
            'allowed_ip': allowed_ip,
            'endpoint': endpoint
        }

        # ================= JOBS AUTOMÁTICOS PARA OPERADORES ================= #
        if is_operator(user_id):
            # Registrar peer en base de datos de operadores
            operators_db.register_peer(user_id, config_name, peer_name, public_key, endpoint)
            
            # Crear job de límite de datos (1 GB)
            job_data_gb = {
                "Field": "total_data",
                "Value": str(OPERATOR_DATA_LIMIT_GB),
                "Operator": "lgt"
            }
            
            # Crear job de límite de tiempo (24 horas)
            expire_date = (datetime.now() + timedelta(hours=OPERATOR_TIME_LIMIT_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
            job_data_date = {
                "Field": "date",
                "Value": expire_date,
                "Operator": "lgt"
            }
            
            # Enviar jobs a la API
            await update.message.reply_text(translate(user_id, "peer_creation.limits_configured"))
            
            result_gb = api_client.create_schedule_job(config_name, public_key, job_data_gb)
            result_date = api_client.create_schedule_job(config_name, public_key, job_data_date)
            
            jobs_status = ""
            if result_gb.get("status") and result_date.get("status"):
                jobs_status = translate(user_id, "peer_creation.creation_success_limit")
            else:
                jobs_status = translate(user_id, "peer_creation.creation_warn_limit")
                if not result_gb.get("status"):
                    jobs_status += translate(user_id, "peer_creation.limit_data_error", message=result_gb.get('message'))
                if not result_date.get("status"):
                    jobs_status += translate(user_id, "peer_creation.limit_time_error", message=result_date.get('message'))
                jobs_status += "\n"
        
        # ================= MENSAJE FINAL SEGÚN ROL ================= #
        if is_operator(user_id):
            # Para operadores: mostrar información específica con límites
            message = translate(user_id, "peer_creation.operator_success_msg", 
                       name=peer_name, config=config_name, ip=allowed_ip, 
                       endpoint=endpoint, limits_status=jobs_status,
                       public_key=public_key[:30], private_key=private_key[:30], 
                       preshared_key=preshared_key[:30])
            
            # Para operadores, mostrar solo botón de descarga
            keyboard = [
                [InlineKeyboardButton(translate(user_id, "actions.download"), callback_data=f"download_config:{peer_hash}")],
                [InlineKeyboardButton(translate(user_id, "menu.back"), callback_data="operator_main_menu")]
            ]
            
        else:  # Admin
            message = translate(user_id, "peer_creation.admin_success_msg",
                       name=peer_name, config=config_name, ip=allowed_ip,
                       endpoint=endpoint, public_key=public_key,
                       private_key=private_key, preshared_key=preshared_key)
            
            # Para admins, mostrar botones normales
            keyboard = [
                [
                    InlineKeyboardButton(translate(user_id, "actions.back_to_config"), callback_data=f"cfg:{config_name}"),
                    InlineKeyboardButton(translate(user_id, "actions.download"), callback_data=f"download_config:{peer_hash}")
                ]
            ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            message,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
    else:
        error_msg = result.get('message', 'Error desconocido')
        
        if is_operator(user_id):
            keyboard = [[InlineKeyboardButton(translate(user_id, "menu.back"), callback_data="operator_main_menu")]]
            text = translate(user_id, "peer_creation.creation_error_operator", message=error_msg)
        else:
            keyboard = [[InlineKeyboardButton(translate(user_id, "actions.back_to_config"), callback_data=f"cfg:{config_name}")]]
            text = f"❌ *Error al agregar peer*\n\n*Error:* {error_msg}\n\nIntenta nuevamente o contacta al administrador."
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            text,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )

# ================= HANDLERS PARA OPERADORES ================= #

async def handle_operator_create_peer(query, context: CallbackContext):
    """Inicia el proceso de creación de peer para operador"""
    user_id = query.from_user.id
    
    # Log para depuración
    logger.info(f"Operador {user_id} intentando crear peer")
    
    # Verificar si puede crear peer
    can_create, error_msg, next_allowed = can_operator_create_peer(user_id)
    
    logger.info(f"Resultado verificación: puede_crear={can_create}, mensaje={error_msg}")
    
    # Generar un identificador único para evitar mensajes idénticos
    import time
    timestamp = int(time.time())
    
    if not can_create:
        if next_allowed:
            remaining = next_allowed - datetime.now()
            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            
            time_msg = translate(user_id, "rate_limit.hours_minutes", hours=hours, minutes=minutes) if hours > 0 else translate(user_id, "rate_limit.minutes", minutes=minutes)
            
            # Use t() for localized title and message
            message_text = f"{translate(user_id, 'rate_limit.title')}\n\n" \
                          f"{translate(user_id, error_msg, time=time_msg)}\n\n" \
                          f"{translate(user_id, 'rate_limit.remaining', time=time_msg)}\n\n" \
                          f"{translate(user_id, 'rate_limit.can_create_later')} ({timestamp})"
            
            await query.edit_message_text(
                message_text,
                reply_markup=operator_main_menu(user_id),
                parse_mode="Markdown"
            )
            return
        else:
            await query.edit_message_text(
                f"{translate(user_id, 'rate_limit.no_more_peers')} ({timestamp})\n\n"
                f"{translate(user_id, error_msg or 'errors.access_denied')}",
                reply_markup=operator_main_menu(user_id),
                parse_mode="Markdown"
            )
            return
    
    # Obtener la primera configuración disponible
    result = api_client.get_configurations()
    if not result.get("status"):
        await query.edit_message_text(
            translate(user_id, "errors.api_error", message=result.get('message', 'Error desconocido')) + f" ({timestamp})",
            reply_markup=operator_main_menu(user_id)
        )
        return
    
    configs = result.get("data", [])
    if not configs:
        await query.edit_message_text(
            translate(user_id, "errors.no_configs") + f" ({timestamp})",
            reply_markup=operator_main_menu(user_id)
        )
        return
    
    # Usar la primera configuración
    config_name = configs[0].get('Name')
    
    # Guardar en el contexto que estamos esperando un nombre
    context.user_data['waiting_for_operator_peer_name'] = True
    context.user_data['config_name_for_operator_peer'] = config_name
    
    await query.edit_message_text(
        translate(user_id, "peer_creation.add_peer", config=config_name) + f" ({timestamp})\n\n" +
        translate(user_id, "peer_creation.send_name"),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(translate(user_id, "actions.cancel"), callback_data="operator_main_menu")]
        ]),
        parse_mode="Markdown"
    )
    
async def handle_operators_detailed(query, context: CallbackContext):
    """Muestra información detallada de todos los peers de operadores"""
    user_id = query.from_user.id
    
    if not is_admin(user_id):
        await query.edit_message_text(
            translate(user_id, "errors.access_denied"),
            reply_markup=main_menu(is_admin(user_id), is_operator(user_id), user_id),
            parse_mode="Markdown"
        )
        return
    
    await query.edit_message_text(translate(user_id, "operators.getting_detailed"))
    
    # Obtener información de todos los operadores
    operator_users = {uid: info for uid, info in ALLOWED_USERS.items() 
                     if info.get('role') == ROLE_OPERATOR}
    
    if not operator_users:
        await query.edit_message_text(
            translate(user_id, "errors.no_operators"),
            reply_markup=refresh_button("operators_list", user_id),
            parse_mode="Markdown"
        )
        return
    
    message_lines = [translate(user_id, "operators.detailed") + "\n"]
    
    all_peers = []
    
    for uid, user_info in operator_users.items():
        user_name = user_info.get('name', f'ID: {uid}')
        
        # Traducir nombre si es el formato por defecto "Operator X" o "Operador X"
        import re
        match = re.search(r'(?:Operator|Operador)\s+(\d+)', user_name, re.IGNORECASE)
        if match:
            op_num = match.group(1)
            user_name = translate(user_id, "operators.operator_name", number=op_num)
            
        user_name = escape_markdown(user_name)
            
        user_peers = operators_db.get_user_peers(uid)
        
        message_lines.append(f"\n**{user_name}** (ID: `{uid}`) ")
        message_lines.append(translate(user_id, "operators.total_peers_count", count=len(user_peers)))
        
        if user_peers:
            # Ordenar por fecha descendente
            user_peers.sort(key=lambda x: x.get('created_at', ''), reverse=True)
            
            for i, peer in enumerate(user_peers[:5], 1):  # Mostrar máximo 5 peers por operador
                peer_name = escape_markdown(peer.get('peer_name', 'Sin nombre'))
                config_name = escape_markdown(peer.get('config_name', 'N/A'))
                created_at = peer.get('created_at', '')
                public_key = peer.get('public_key', '')
                public_key_short = public_key[:20] + '...' if public_key else 'N/A'
                endpoint = peer.get('endpoint', 'N/A')
                
                try:
                    dt = datetime.fromisoformat(created_at)
                    created_str = dt.strftime("%d/%m/%Y %H:%M")
                except:
                    created_str = translate(user_id, "errors.unknown_date")
                
                message_lines.append(f"  {i}. **{peer_name}**")
                message_lines.append(f"     {translate(user_id, 'operators.created_at', date=created_str)}")
                message_lines.append(f"     {translate(user_id, 'operators.config', name=config_name)}")
                message_lines.append(f"     {translate(user_id, 'operators.endpoint', endpoint=endpoint)}")
                message_lines.append(f"     {translate(user_id, 'operators.key', key=public_key_short)}")
            
            if len(user_peers) > 5:
                message_lines.append(f"  {translate(user_id, 'operators.and_more', count=len(user_peers) - 5)}")
        
        all_peers.extend(user_peers)
    
    # Resumen
    message_lines.append(f"\n{translate(user_id, 'operators.summary')}")
    message_lines.append(translate(user_id, "operators.total_operators", count=len(operator_users)))
    message_lines.append(translate(user_id, "operators.total_peers", count=len(all_peers)))
    
    # Encontrar el peer más reciente
    if all_peers:
        all_peers.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        latest_peer = all_peers[0]
        latest_peer_name = latest_peer.get('peer_name', 'N/A')
        
        # Buscar el operador que creó este peer
        latest_operator_id = 'Desconocido'
        for uid in operator_users:
            user_peers = operators_db.get_user_peers(uid)
            for peer in user_peers:
                if peer.get('public_key') == latest_peer.get('public_key'):
                    latest_operator_id = uid
                    break
        
        try:
            latest_date = datetime.fromisoformat(latest_peer.get('created_at', ''))
            latest_date_str = latest_date.strftime("%d/%m/%Y %H:%M")
        except:
            latest_date_str = translate(user_id, "errors.unknown_date")
        
        latest_peer_name = escape_markdown(latest_peer_name)
        message_lines.append(translate(user_id, "operators.latest_created_by", peer=latest_peer_name, operator=latest_operator_id, date=latest_date_str))
    
    message = "\n".join(message_lines)
    
    # Dividir si es muy largo
    if len(message) > 4000:
        # Enviar en partes
        parts = [message[i:i+4000] for i in range(0, len(message), 4000)]
        
        for i, part in enumerate(parts):
            if i == 0:
                await query.edit_message_text(
                    part,
                    parse_mode="Markdown"
                )
            else:
                await query.message.reply_text(
                    part,
                    parse_mode="Markdown"
                )
        
        # Agregar teclado al último mensaje
        keyboard = [
            [InlineKeyboardButton(translate(user_id, "menu.back"), callback_data="operators_list")],
            [InlineKeyboardButton(translate(user_id, "menu.main"), callback_data="main_menu")]
        ]
        
        await query.message.reply_text(
            translate(user_id, "operators.end_report"),
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    else:
        # Enviar mensaje completo
        keyboard = [
            [InlineKeyboardButton(translate(user_id, "menu.back"), callback_data="operators_list")],
            [InlineKeyboardButton(translate(user_id, "menu.main"), callback_data="main_menu")]
        ]
        
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
