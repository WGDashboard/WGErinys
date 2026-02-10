"""
Punto de entrada principal del bot WGDashboard
"""

import signal
import sys
import asyncio

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes
)

# Importar configuraciones y módulos
from modules import config

from modules.setup_logging import logger
from modules.handlers import (
    callback_handler, configs_command, help_command, language_command, 
    start_command, stats_command, text_message_handler
)
from modules.utils import is_allowed, translate

# ================= FUNCIONES DE UTILIDAD ================= #
def validate_environment():
    """Valida que todas las variables necesarias estén configuradas"""
    errors = config.validate_config()
    
    if errors:
        logger.error("❌ Errores de configuración encontrados:")
        for error in errors:
            logger.error(f"   - {error}")
        return False
    
    logger.info("✅ Configuración validada correctamente")
    return True

async def post_init(application):
    """Tareas a ejecutar después de inicializar el bot"""
    logger.info("🤖 Bot WGDashboard inicializado")
    logger.info(f"👥 Usuarios autorizados: {len(config.ALLOWED_USERS)}")
    
    # Información sobre el bot
    bot = await application.bot.get_me()
    logger.info(f"🤖 Nombre del bot: {bot.first_name}")
    logger.info(f"🤖 Username: @{bot.username}")
    logger.info(f"🤖 ID: {bot.id}")

async def post_stop(application):
    """Tareas a ejecutar al detener el bot"""
    logger.info("🛑 Bot deteniéndose...")
    # Aquí puedes agregar cleanup si es necesario

async def error_handler(update, context):
    """Maneja errores globales del bot"""
    logger.error(f"Excepción manejada por error handler: {context.error}", exc_info=context.error)
    
    # Intentar enviar un mensaje al usuario si es posible
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "⚠️ Ocurrió un error inesperado. Los administradores han sido notificados.",
                parse_mode="HTML"
            )
    except Exception as e:
        logger.error(f"Error al enviar mensaje de error: {e}")

# ================= HANDLERS ================= #
def setup_handlers(application):
    """Configura todos los handlers del bot"""
    
    # Comandos principales
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("language", language_command))
    
    # Comandos solo para administradores
    from utils import is_admin
    async def stats_command_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if not is_admin(user_id):
            await update.message.reply_text(
                translate(user_id, "errors.access_denied"),
                parse_mode="Markdown"
            )
            return
        await stats_command(update, context)
    
    async def configs_command_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if not is_admin(user_id):
            await update.message.reply_text(
                translate(user_id, "errors.access_denied"),
                parse_mode="Markdown"
            )
            return
        await configs_command(update, context)
    
    application.add_handler(CommandHandler("stats", stats_command_admin))
    application.add_handler(CommandHandler("configs", configs_command_admin))
    
    # Callbacks (botones inline)
    application.add_handler(CallbackQueryHandler(callback_handler))
    
    # Handler para mensajes de texto (para agregar peers)
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        text_message_handler
    ))
    
    logger.info("✅ Handlers configurados correctamente")

# ================= MANEJO DE SEÑALES ================= #
def signal_handler(signum, frame):
    """Maneja señales de sistema para shutdown graceful"""
    logger.info(f"📡 Señal {signum} recibida, deteniendo bot...")
    # Esto se manejará en el loop principal

# ================= MAIN ================= #
def main():
    """Función principal"""
    
    logger.info("🚀 Iniciando Bot WGDashboard...")
    
    # Validar configuración
    if not validate_environment():
        sys.exit(1)
    
    try:
        # Configurar request con mayores timeouts para conexiones lentas
        from telegram.request import HTTPXRequest
        request = HTTPXRequest(
            connection_pool_size=8, 
            read_timeout=120.0,  # Aumentado de 60s a 120s
            write_timeout=120.0, # Aumentado de 60s a 120s
            connect_timeout=120.0, # Aumentado de 60s a 120s
            pool_timeout=120.0  # Aumentado de 60s a 120s
        )

        # Crear aplicación de Telegram
        application = ApplicationBuilder() \
            .token(config.TELEGRAM_BOT_TOKEN) \
            .request(request) \
            .post_init(post_init) \
            .post_shutdown(post_stop) \
            .build()
        
        # Agregar error handler global
        application.add_error_handler(error_handler)
        
        # Configurar handlers
        setup_handlers(application)
        
        # Configurar manejo de señales
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Iniciar el bot
        logger.info("🔄 Iniciando polling...")
        application.run_polling(
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=True,
            close_loop=False
        )
        
    except Exception as e:
        logger.error(f"❌ Error crítico al iniciar el bot: {str(e)}", exc_info=True)
        sys.exit(1)
    
    logger.info("👋 Bot detenido correctamente")

if __name__ == "__main__":
    main()