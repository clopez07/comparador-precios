"""Corre el bot de Telegram en su computadora, sin Render ni webhook.
Pregunta a Telegram cada pocos segundos si hay mensajes nuevos.

    python bot_local.py

Ojo: mientras corre, apaga el webhook de Render. Para volver a usar el bot
en Render, reinicie el servicio allá (al arrancar vuelve a registrarlo)."""

import asyncio

from app import config, telegram


async def principal():
    if not config.TELEGRAM_BOT_TOKEN:
        raise SystemExit("Falta TELEGRAM_BOT_TOKEN en .env (se lo da @BotFather en Telegram)")
    await telegram.llamar("deleteWebhook")
    yo = await telegram.llamar("getMe")
    print(f"Bot @{yo['result']['username']} escuchando. Ctrl+C para salir.")
    desde = 0
    while True:
        r = await telegram.llamar("getUpdates", offset=desde, timeout=25)
        for update in r.get("result", []):
            desde = update["update_id"] + 1
            asyncio.create_task(telegram.procesar_update(update))


if __name__ == "__main__":
    asyncio.run(principal())
