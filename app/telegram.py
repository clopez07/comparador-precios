"""Bot de Telegram: recibe el nombre de un producto y responde con la mejor
opción. Usa la API HTTP de Telegram directamente.

- En Render funciona por "webhook": Telegram le avisa al servidor cada vez
  que alguien escribe (ver app/main.py).
- En su computadora puede correr con:  python bot_local.py"""

import html
import time

import httpx

from app import config
from app.agente import comparar_producto

API = "https://api.telegram.org/bot{token}/{metodo}"

BIENVENIDA = (
    "👋 Hola, soy su agente de compras.\n\n"
    "Escríbame lo que quiere comprar, por ejemplo:\n"
    "<code>audífonos sony inalámbricos</code>\n"
    "<code>/buscar licuadora 600 W</code>\n\n"
    "Puede poner presupuesto al final con $: <code>freidora de aire $80</code>\n\n"
    "Primero reviso tiendas de Honduras (Diunsa, Jetstereo, Walmart Honduras) y luego "
    "Amazon, eBay, AliExpress y Walmart de Estados Unidos. Le recomiendo comprar en "
    "Honduras, salvo que afuera salga bastante más barato."
)

_ultimas: dict[int, list[float]] = {}


async def llamar(metodo: str, **datos) -> dict:
    async with httpx.AsyncClient() as cliente:
        r = await cliente.post(API.format(token=config.TELEGRAM_BOT_TOKEN, metodo=metodo), json=datos, timeout=30)
        return r.json()


async def enviar(chat_id: int, texto: str) -> None:
    await llamar("sendMessage", chat_id=chat_id, text=texto, parse_mode="HTML", disable_web_page_preview=True)


def _limitado(chat_id: int) -> bool:
    ahora = time.time()
    recientes = [t for t in _ultimas.get(chat_id, []) if ahora - t < 60]
    if len(recientes) >= config.MAX_POR_MINUTO:
        return True
    _ultimas[chat_id] = recientes + [ahora]
    return False


def separar_presupuesto(texto: str) -> tuple[str, float | None]:
    """'freidora de aire $80' -> ('freidora de aire', 80.0)"""
    if "$" in texto:
        antes, _, despues = texto.rpartition("$")
        try:
            return antes.strip(), float(despues.strip().replace(",", ""))
        except ValueError:
            pass
    return texto.strip(), None


def _precio(o: dict) -> str:
    if o.get("precio_usd") is None:
        return "precio no visible"
    if o.get("precio_hnl"):
        return f"L {o['precio_hnl']:,.2f} (≈ ${o['precio_usd']:.2f})"
    return f"${o['precio_usd']:.2f}"


def formatear(resultado: dict, producto: str) -> str:
    e = html.escape
    items = {i["id"]: i for i in resultado["items"]}
    analisis = resultado.get("analisis")
    if not items or not analisis:
        if resultado["total"] and resultado["fallaron"] == resultado["total"]:
            return "😕 No pude leer las tiendas en este momento. Intente de nuevo en un minuto."
        return "😕 No encontré resultados. Pruebe con otro nombre del producto."

    partes = [f"🛒 <b>{e(producto)}</b>\n"]
    precio_de = {o["id"]: o for o in analisis["ofertas"]}
    rec = items.get(analisis["recomendada_id"])
    if rec:
        o = precio_de.get(rec["id"], {})
        precio = f" — <b>{_precio(o)}</b>" if o.get("precio_usd") is not None else ""
        partes.append(f"⭐ <b>Le conviene:</b> {e(o.get('producto') or rec['titulo'])}{precio}")
        texto_enlace = "Abrir página (varias opciones)" if rec.get("enlace") == "listado" else "Abrir publicación exacta"
        bandera = "🇭🇳 " if rec.get("pais") == "Honduras" else ""
        partes.append(f"🏬 {bandera}{e(rec['tienda'])} · <a href=\"{e(rec['url'], quote=True)}\">{texto_enlace}</a>")
    if analisis["porque"]:
        partes.append(f"\n💡 {e(analisis['porque'])}")
    if analisis["consejo"]:
        partes.append(f"📦 Antes de pagar: {e(analisis['consejo'])}")

    otras = [o for o in analisis["ofertas"] if not rec or o["id"] != rec["id"]][:6]
    if otras:
        partes.append("\n<b>Otras opciones</b> (Honduras primero, de menor a mayor precio):")
        grupo = None
        for o in otras:
            i = items[o["id"]]
            en_honduras = o.get("pais") == "Honduras"
            if en_honduras != grupo:
                grupo = en_honduras
                partes.append("🇭🇳 <i>En Honduras</i>" if en_honduras else "🌎 <i>Fuera de Honduras (sume envío e impuestos)</i>")
            precio = _precio(o)
            listado = " (varias opciones)" if i.get("enlace") == "listado" else ""
            partes.append(f"• {precio} · {e(i['tienda'])} · <a href=\"{e(i['url'], quote=True)}\">{e(o['producto'][:50] or i['titulo'][:50])}</a>{listado}")
            if o["nota"]:
                partes.append(f"   <i>{e(o['nota'][:90])}</i>")

    if resultado.get("descartados_red"):
        partes.append(f"\n🧠 La red neuronal descartó {resultado['descartados_red']} resultados que no eran el producto.")
    partes.append("<i>Los precios pueden haber cambiado; confírmelos en la tienda.</i>")
    return "\n".join(partes)


async def procesar_update(update: dict) -> None:
    mensaje = update.get("message") or {}
    chat_id = (mensaje.get("chat") or {}).get("id")
    texto = (mensaje.get("text") or "").strip()
    if not chat_id or not texto:
        return

    if texto.startswith(("/start", "/ayuda", "/help")):
        await enviar(chat_id, BIENVENIDA)
        return
    if texto.startswith("/buscar"):
        texto = texto[len("/buscar"):].strip()
    elif texto.startswith("/"):
        await enviar(chat_id, BIENVENIDA)
        return

    producto, maximo = separar_presupuesto(texto)
    if not 2 <= len(producto) <= 120:
        await enviar(chat_id, "Escriba un producto de 2 a 120 letras.")
        return
    if _limitado(chat_id):
        await enviar(chat_id, "⏳ Demasiadas consultas seguidas. Espere un minuto.")
        return

    await enviar(chat_id, f"🔎 Buscando <b>{html.escape(producto)}</b> en varias tiendas… (tarda unos 20 a 40 segundos)")
    await llamar("sendChatAction", chat_id=chat_id, action="typing")
    try:
        resultado = await comparar_producto(producto, "Honduras", maximo)
        await enviar(chat_id, formatear(resultado, producto))
    except Exception as err:  # el usuario siempre recibe respuesta
        print("[telegram]", repr(err))
        await enviar(chat_id, "⚠️ No pude completar la búsqueda. Intente de nuevo en un minuto.")


async def registrar_webhook() -> None:
    """Le dice a Telegram a qué dirección mandar los mensajes."""
    if not (config.TELEGRAM_BOT_TOKEN and config.URL_PUBLICA and config.TELEGRAM_SECRETO):
        return
    r = await llamar(
        "setWebhook",
        url=f"{config.URL_PUBLICA}/telegram/webhook",
        secret_token=config.TELEGRAM_SECRETO,
        allowed_updates=["message"],
        drop_pending_updates=True,
    )
    print("[telegram] webhook:", r.get("description", r))
