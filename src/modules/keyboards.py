"""
Módulo para generar teclados inline
"""

import base64
from typing import List, Dict, Any, Optional
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .config import ITEMS_PER_PAGE
from .utils import translate

def safe_callback_data(text: str) -> str:
    """Codifica texto para hacerlo seguro para callback_data"""
    # Codificar en base64 y luego reemplazar caracteres problemáticos
    encoded = base64.urlsafe_b64encode(text.encode()).decode()
    return encoded

def decode_callback_data(encoded: str) -> str:
    """Decodifica texto de callback_data seguro"""
    try:
        decoded = base64.urlsafe_b64decode(encoded.encode()).decode()
        return decoded
    except:
        return encoded

def main_menu(is_admin: bool = True, is_operator: bool = False, user_id: int = None) -> InlineKeyboardMarkup:
    """Teclado del menú principal según rol con soporte para idioma"""
    
    # Obtener textos traducidos
    if user_id:
        configs_text = t(user_id, "menu.configurations")
        status_text = t(user_id, "menu.system_status")
        protocols_text = t(user_id, "menu.protocols")
        stats_text = t(user_id, "menu.statistics")
        help_text = t(user_id, "menu.help")
        operators_text = t(user_id, "menu.operators")
        create_peer_text = t(user_id, "menu.create_peer")
        language_text = t(user_id, "language.change")
    else:
        configs_text = "📡 Configuraciones"
        status_text = "🖥 Estado del Sistema"
        protocols_text = "⚡ Protocolos"
        stats_text = "📊 Estadísticas"
        help_text = "❓ Ayuda"
        operators_text = "👷 Ver Operadores"
        create_peer_text = "➕ Crear Peer"
        language_text = "🌐 Idioma"
    
    if is_admin:
        keyboard = [
            [
                InlineKeyboardButton(configs_text, callback_data="configs"),
                InlineKeyboardButton(status_text, callback_data="system_status")
            ],
            [
                InlineKeyboardButton(protocols_text, callback_data="protocols"),
                InlineKeyboardButton(stats_text, callback_data="stats")
            ],
            [
                InlineKeyboardButton(help_text, callback_data="help"),
                InlineKeyboardButton(operators_text, callback_data="operators_list")
            ],
            [
                InlineKeyboardButton(language_text, callback_data="language_menu")
            ]
        ]
    
    elif is_operator:
        keyboard = [
            [InlineKeyboardButton(create_peer_text, callback_data="operator_create_peer_menu")],
            [InlineKeyboardButton(language_text, callback_data="language_menu")]
        ]
    
    else:
        # Por defecto, menú admin (para compatibilidad)
        keyboard = [
            [
                InlineKeyboardButton(configs_text, callback_data="configs"),
                InlineKeyboardButton(status_text, callback_data="system_status")
            ],
            [
                InlineKeyboardButton(protocols_text, callback_data="protocols"),
                InlineKeyboardButton(stats_text, callback_data="stats")
            ],
            [
                InlineKeyboardButton(help_text, callback_data="help"),
                InlineKeyboardButton(language_text, callback_data="language_menu")
            ]
        ]
    
    return InlineKeyboardMarkup(keyboard)

def operator_create_peer_menu(user_id: int = None) -> InlineKeyboardMarkup:
    """Menú para que operadores creen peers"""
    create_text = t(user_id, "menu.create_peer") if user_id else "➕ Crear Peer"
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    
    keyboard = [
        [InlineKeyboardButton(create_text, callback_data="operator_choose_config")],
        [InlineKeyboardButton(back_text, callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(keyboard)

def operator_my_peers_menu(peers: List[Dict], page: int = 0, user_id: int = None) -> InlineKeyboardMarkup:
    """Menú de peers creados por operador"""
    keyboard = []
    start_idx = page * 5
    end_idx = start_idx + 5
    page_peers = peers[start_idx:end_idx]
    
    for peer in page_peers:
        peer_name = peer.get('peer_name', t(user_id, "operator.default_name") if user_id else 'Sin nombre')
        created_at = peer.get('created_at', '')
        config_name = peer.get('config_name', '')
        
        # Formatear fecha
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(created_at)
            date_str = dt.strftime("%d/%m %H:%M")
        except:
            date_str = t(user_id, "errors.unknown_date") if user_id else "Fecha desconocida"
        
        button_text = f"📄 {peer_name} ({date_str})"
        
        # Crear hash para identificar este peer
        import hashlib
        peer_hash = hashlib.md5(
            f"{config_name}:{peer.get('public_key', '')}:{peer_name}".encode()
        ).hexdigest()[:12]
        
        keyboard.append([
            InlineKeyboardButton(button_text, callback_data=f"operator_download:{peer_hash}")
        ])
    
    # Botones de navegación
    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"operator_peers_page:{page-1}")
        )
    
    if end_idx < len(peers):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"operator_peers_page:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data="main_menu")
    ])
    
    return InlineKeyboardMarkup(keyboard)

def operator_choose_config_menu(configs: List[Dict], user_id: int = None) -> InlineKeyboardMarkup:
    """Menú para que operadores elijan configuración donde crear peer"""
    keyboard = []
    
    for config in configs:
        config_name = config.get('Name', t(user_id, "errors.unknown_name") if user_id else 'Sin nombre')
        total_peers = config.get('TotalPeers', 0)
        connected = config.get('ConnectedPeers', 0)
        
        button_text = f"{config_name} ({connected}/{total_peers})"
        keyboard.append([
            InlineKeyboardButton(button_text, callback_data=f"operator_add_peer:{config_name}")
        ])
    
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data="operator_create_peer_menu")
    ])
    
    return InlineKeyboardMarkup(keyboard)

def config_menu(config_name: str, user_id: int = None) -> InlineKeyboardMarkup:
    """Menú para una configuración específica con soporte para idioma"""
    
    # Obtener textos traducidos
    if user_id:
        details_text = t(user_id, "menu.details_peers")
        delete_text = t(user_id, "peers.delete")
        add_text = t(user_id, "peers.add")
        schedule_text = t(user_id, "menu.schedule_jobs")
        restrictions_text = t(user_id, "menu.restrictions")
        traffic_text = t(user_id, "menu.clean_traffic")
        refresh_text = t(user_id, "menu.refresh")
        back_text = t(user_id, "menu.back")
    else:
        details_text = "📋 Detalles Peers"
        delete_text = "🗑 Eliminar Peer"
        add_text = "➕ Agregar Peer"
        schedule_text = "⏰ Schedule Jobs"
        restrictions_text = "🚫 Restricciones"
        traffic_text = "🧹 Limpiar Tráfico"
        refresh_text = "🔄 Actualizar"
        back_text = "⬅️ Volver"
    
    keyboard = [
        [InlineKeyboardButton(details_text, callback_data=f"peers_detailed_paginated:{config_name}:0")],
        [InlineKeyboardButton(delete_text, callback_data=f"delete_peer:{config_name}")],
        [InlineKeyboardButton(add_text, callback_data=f"add_peer:{config_name}")],
        [InlineKeyboardButton(schedule_text, callback_data=f"schedule_jobs_menu:{config_name}")],
        [InlineKeyboardButton(restrictions_text, callback_data=f"restrictions:{config_name}")],
        [InlineKeyboardButton(traffic_text, callback_data=f"reset_traffic:{config_name}:0")],
        [InlineKeyboardButton(refresh_text, callback_data=f"cfg:{config_name}")],
        [InlineKeyboardButton(back_text, callback_data="configs")]
    ]
    return InlineKeyboardMarkup(keyboard)

def paginated_reset_traffic_menu(peers: List[Dict], config_name: str, page: int, user_id: int = None) -> InlineKeyboardMarkup:
    """Crea un teclado paginado para seleccionar peer para resetear tráfico"""
    keyboard = []
    start_idx = page * 6
    end_idx = start_idx + 6
    page_peers = peers[start_idx:end_idx]
    
    for i, peer in enumerate(page_peers, start_idx):
        peer_name = peer.get('name', f'Peer {i+1}')
        button_text = f"🧹 {peer_name[:15]}"
        keyboard.append([
            InlineKeyboardButton(
                button_text,
                callback_data=f"reset_traffic_confirm:{config_name}:{i}:{page}"
            )
        ])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"reset_traffic:{config_name}:{page-1}")
        )
    
    if end_idx < len(peers):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"reset_traffic:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botones de acción
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data=f"cfg:{config_name}")
    ])
    
    return InlineKeyboardMarkup(keyboard)

def restrictions_menu(config_name: str, user_id: int = None) -> InlineKeyboardMarkup:
    """Menú de restricciones para una configuración"""
    
    if user_id:
        restricted_text = t(user_id, "menu.view_restricted")
        restrict_peer_text = t(user_id, "menu.restrict_peer")
        back_text = t(user_id, "menu.back")
    else:
        restricted_text = "👥 Ver Restringidos"
        restrict_peer_text = "🔒 Restringir Peer"
        back_text = "⬅️ Volver"

    keyboard = [
        [InlineKeyboardButton(restricted_text, callback_data=f"restricted_peers:{config_name}:0")],
        [InlineKeyboardButton(restrict_peer_text, callback_data=f"restrict_peer_menu:{config_name}:0")],
        [InlineKeyboardButton(back_text, callback_data=f"cfg:{config_name}")]
    ]
    return InlineKeyboardMarkup(keyboard)

def paginated_restricted_peers_menu(peers: List[Dict], config_name: str, page: int, user_id: int = None) -> InlineKeyboardMarkup:
    """Crea un teclado paginado con peers restringidos"""
    keyboard = []
    start_idx = page * 6  # REDUCIDO a 6 items por página
    end_idx = start_idx + 6
    page_peers = peers[start_idx:end_idx]
    
    for i, peer in enumerate(page_peers, start_idx):
        peer_name = peer.get('name', f'Peer {i+1}')
        # Usar solo el índice en callback_data - MUY CORTO
        button_text = f"🔓 {peer_name[:15]}"
        keyboard.append([
            InlineKeyboardButton(
                button_text,
                callback_data=f"unrestrict:{config_name}:{i}"
            )
        ])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"page_res:{config_name}:{page-1}")
        )
    
    if end_idx < len(peers):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"page_res:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botones de acción
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data=f"restrictions:{config_name}")
    ])
    
    return InlineKeyboardMarkup(keyboard)


def paginated_unrestricted_peers_menu(peers: List[Dict], config_name: str, page: int, user_id: int = None) -> InlineKeyboardMarkup:
    """Crea un teclado paginado con peers NO restringidos"""
    keyboard = []
    start_idx = page * 6  # REDUCIDO a 6 items por página
    end_idx = start_idx + 6
    page_peers = peers[start_idx:end_idx]
    
    for i, peer in enumerate(page_peers, start_idx):
        peer_name = peer.get('name', f'Peer {i+1}')
        # Usar solo el índice en callback_data - MUY CORTO
        button_text = f"🔒 {peer_name[:15]}"
        keyboard.append([
            InlineKeyboardButton(
                button_text,
                callback_data=f"restrict:{config_name}:{i}"
            )
        ])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"page_unres:{config_name}:{page-1}")
        )
    
    if end_idx < len(peers):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"page_unres:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botones de acción
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    keyboard.append([
        InlineKeyboardButton(back_text, callback_data=f"restrictions:{config_name}")
    ])
    
    return InlineKeyboardMarkup(keyboard)

def paginated_configs_menu(configs: List[Dict], page: int = 0, user_id: int = None) -> InlineKeyboardMarkup:
    """Menú paginado de configuraciones con soporte para idioma"""
    start_idx = page * ITEMS_PER_PAGE
    end_idx = start_idx + ITEMS_PER_PAGE
    page_configs = configs[start_idx:end_idx]
    
    keyboard = []
    
    # Botones de configuraciones
    for config in page_configs:
        config_name = config.get('Name', 'Sin nombre')
        total_peers = config.get('TotalPeers', 0)
        connected = config.get('ConnectedPeers', 0)
        
        button_text = f"{config_name} ({connected}/{total_peers})"
        keyboard.append([
            InlineKeyboardButton(button_text, callback_data=f"cfg:{config_name}")
        ])
    
    # Botones de navegación - USAR TEXTO TRADUCIDO
    nav_buttons = []
    
    if page > 0:
        prev_text = "◀️ " + (t(user_id, "menu.previous") if user_id else "Anterior")
        nav_buttons.append(
            InlineKeyboardButton(prev_text, callback_data=f"page_configs:{page-1}")
        )
    
    if end_idx < len(configs):
        next_text = (t(user_id, "menu.next") if user_id else "Siguiente") + " ▶️"
        nav_buttons.append(
            InlineKeyboardButton(next_text, callback_data=f"page_configs:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botones de acción global - USAR TEXTO TRADUCIDO
    if user_id:
        refresh_text = t(user_id, "menu.refresh")
        summary_text = t(user_id, "configurations.summary")
        back_text = t(user_id, "menu.back")
    else:
        refresh_text = "🔄 Actualizar"
        summary_text = "📋 Resumen"
        back_text = "⬅️ Menú Principal"
    
    keyboard.extend([
        [
            InlineKeyboardButton(refresh_text, callback_data="configs"),
            InlineKeyboardButton(summary_text, callback_data="configs_summary")
        ],
        [InlineKeyboardButton(back_text, callback_data="main_menu")]
    ])
    
    return InlineKeyboardMarkup(keyboard)

def peers_selection_menu(peers: List[Dict], config_name: str, action: str, page: int = 0, user_id: int = None) -> InlineKeyboardMarkup:
    """Menú para seleccionar peers (para eliminar, ver detalles, etc.)"""
    start_idx = page * ITEMS_PER_PAGE
    end_idx = start_idx + ITEMS_PER_PAGE
    page_peers = peers[start_idx:end_idx]
    
    keyboard = []
    
    for peer in page_peers:
        peer_name = peer.get('name', 'Sin nombre')
        peer_key = peer.get('id', '')  # 'id' es la clave pública
        # Codificar la clave pública para callback_data seguro
        safe_peer_key = safe_callback_data(peer_key)
        
        button_text = f"{peer_name}"
        keyboard.append([
            InlineKeyboardButton(
                button_text,
                callback_data=f"{action}_confirm:{config_name}:{safe_peer_key}"
            )
        ])
    
    # Botones de navegación
    nav_buttons = []
    
    if page > 0:
        prev_text = "◀️ " + (t(user_id, "menu.previous") if user_id else "Anterior")
        nav_buttons.append(
            InlineKeyboardButton(prev_text, callback_data=f"page_{action}:{config_name}:{page-1}")
        )
    
    if end_idx < len(peers):
        next_text = (t(user_id, "menu.next") if user_id else "Siguiente") + " ▶️"
        nav_buttons.append(
            InlineKeyboardButton(next_text, callback_data=f"page_{action}:{config_name}:{page+1}")
        )
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Botón para cancelar/volver
    cancel_text = t(user_id, "actions.cancel") if user_id else "❌ Cancelar"
    keyboard.append([
        InlineKeyboardButton(cancel_text, callback_data=f"cfg:{config_name}")
    ])
    
    return InlineKeyboardMarkup(keyboard)

def confirmation_menu(config_name: str, peer_identifier: str, action_type: str, action_text: str = None, extra_data: str = None, user_id: int = None) -> InlineKeyboardMarkup:
    """Crea un menú de confirmación para acciones críticas"""
    # Si no se proporciona action_text, usar un valor por defecto basado en action_type
    if action_text is None:
        action_text_map = {
            "delete_peer": t(user_id, "actions.delete") if user_id else "Eliminar",
            "unrestrict": t(user_id, "actions.remove_restriction") if user_id else "Quitar Restricción",
            "restrict": t(user_id, "actions.restrict") if user_id else "Restringir",
            "delete_schedule_job": t(user_id, "actions.delete") if user_id else "Eliminar Job",
            "reset_traffic": t(user_id, "actions.clean_traffic") if user_id else "Limpiar Tráfico"
        }
        action_text = action_text_map.get(action_type, t(user_id, "actions.confirm") if user_id else "Confirmar")
    
    if user_id is None:
        yes_text = "✅ Sí"
        no_text = "❌ No"
    else:
        yes_text = t(user_id, "actions.yes")
        no_text = t(user_id, "actions.no")

    # Construir callback_data
    if extra_data:
        callback_yes = f"{action_type}_execute:{config_name}:{peer_identifier}:{extra_data}"
    else:
        callback_yes = f"{action_type}_execute:{config_name}:{peer_identifier}"
    
    # Determinar ruta de retorno
    if action_type == "delete_peer":
         callback_no = f"cfg:{config_name}"
    elif action_type == "unrestrict" or action_type == "restrict":
         # Volver a la lista correspondiente
         callback_no = f"restrictions:{config_name}"
    elif action_type == "reset_traffic":
        callback_no = f"reset_traffic:{config_name}:0" # default to page 0
    else:
         callback_no = f"cfg:{config_name}"

    keyboard = [
        [
            InlineKeyboardButton(f"{yes_text}, {action_text}", callback_data=callback_yes),
            InlineKeyboardButton(no_text, callback_data=callback_no)
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def refresh_button(target: str, user_id: int = None) -> InlineKeyboardMarkup:
    """Botón para refrescar la vista actual con soporte para idioma"""
    if user_id:
        refresh_text = t(user_id, "menu.refresh")
        back_text = t(user_id, "menu.back")
    else:
        refresh_text = "🔄 Actualizar"
        back_text = "⬅️ Volver"
    
    keyboard = [
        [
            InlineKeyboardButton(refresh_text, callback_data=target),
            InlineKeyboardButton(back_text, callback_data="main_menu")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def back_button(target: str = "main_menu", user_id: int = None) -> InlineKeyboardMarkup:
    """Botón simple para volver con soporte para idioma"""
    back_text = t(user_id, "menu.back") if user_id else "⬅️ Volver"
    
    keyboard = [[InlineKeyboardButton(back_text, callback_data=target)]]
    return InlineKeyboardMarkup(keyboard)

def operator_main_menu(user_id: int = None) -> InlineKeyboardMarkup:
    """Menú principal específico para operadores"""
    if user_id:
        create_peer_text = t(user_id, "menu.create_peer")
        language_text = t(user_id, "language.change")
    else:
        create_peer_text = "➕ Crear Peer"
        language_text = "🌐 Idioma"

    keyboard = [
        [InlineKeyboardButton(create_peer_text, callback_data="operator_create_peer_menu")],
        [InlineKeyboardButton(language_text, callback_data="language_menu")]
    ]
    return InlineKeyboardMarkup(keyboard)
