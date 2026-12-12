"""Servidor web (FastAPI). Atiende tres cosas:
  - La página web para hacer consultas            GET  /
  - La consulta que manda la página               POST /api/compare
  - Los mensajes que Telegram reenvía al bot      POST /telegram/webhook

Correr en su computadora:   uvicorn app.main:app --reload
"""

import asyncio
import hmac
import time
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app import config, red_neuronal, telegram
from app.agente import comparar_producto


@asynccontextmanager
async def inicio(_app: FastAPI):
    # Carga la red neuronal al arrancar para que la primera consulta no espere
    await asyncio.to_thread(red_neuronal.codificador)
    print("[red] Método:", red_neuronal.metodo())
    faltan = config.faltan_claves()
    if faltan:
        print("Aviso: faltan variables:", ", ".join(faltan))
    try:
        await telegram.registrar_webhook()
    except Exception as err:
        print("[telegram] no se pudo registrar el webhook:", err)
    yield


app = FastAPI(title="Comparador de precios", lifespan=inicio, docs_url=None, redoc_url=None)

# --- Límites para proteger los créditos ---
_por_ip: dict[str, list[float]] = {}
_global: list[float] = []


def _ip(request: Request) -> str:
    # Render pone la IP del visitante primero. Si alguien la falsifica, igual
    # lo frena el límite global por hora.
    reenviada = request.headers.get("x-forwarded-for", "")
    return reenviada.split(",")[0].strip() or (request.client.host if request.client else "?")


def _excede_limite(ip: str) -> str | None:
    ahora = time.time()
    _global[:] = [t for t in _global if ahora - t < 3600]
    if len(_global) >= config.MAX_POR_HORA_TOTAL:
        return "Se alcanzó el límite de consultas de esta hora. Intente más tarde."
    recientes = [t for t in _por_ip.get(ip, []) if ahora - t < 60]
    if len(recientes) >= config.MAX_POR_MINUTO:
        return "Demasiadas consultas seguidas. Espere un minuto."
    _por_ip[ip] = recientes + [ahora]
    _global.append(ahora)
    if len(_por_ip) > 5000:
        _por_ip.clear()
    return None


class Consulta(BaseModel):
    producto: str = ""
    pais: str = "Honduras"
    max: float | None = None


@app.get("/")
async def pagina():
    return FileResponse(config.RAIZ / "static" / "index.html")


@app.get("/vivo")
async def vivo():
    """Render revisa esta dirección para saber que el servidor está encendido."""
    return {"ok": True}


@app.get("/health")
async def salud():
    faltan = config.faltan_claves()
    return JSONResponse({"ok": not faltan, "faltan": faltan}, status_code=503 if faltan else 200)


@app.get("/api/info")
async def info():
    return {
        "requiere_clave": bool(config.CLAVE_ACCESO),
        "red_neuronal": red_neuronal.metodo(),
        "llm": config.CLAUDE_MODEL if config.LLM_PROVIDER == "anthropic" else config.LLM_MODEL,
        "tiendas": [n for n, _ in config.TIENDAS_HONDURAS + config.TIENDAS],
        "telegram": bool(config.TELEGRAM_BOT_TOKEN),
    }


@app.post("/api/compare")
async def comparar(consulta: Consulta, request: Request, x_clave: str = Header(default="")):
    if config.CLAVE_ACCESO and not hmac.compare_digest(x_clave.encode(), config.CLAVE_ACCESO.encode()):
        return JSONResponse({"error": "Clave de acceso incorrecta."}, status_code=401)
    faltan = config.faltan_claves()
    if faltan:
        return JSONResponse({"error": f"Falta configurar: {', '.join(faltan)}"}, status_code=503)

    producto = consulta.producto.strip()
    pais = consulta.pais.strip()[:60] or "Honduras"
    maximo = consulta.max if consulta.max and consulta.max > 0 else None
    if not 2 <= len(producto) <= 120:
        return JSONResponse({"error": "Escriba un producto de 2 a 120 letras."}, status_code=400)

    error = _excede_limite(_ip(request))
    if error:
        return JSONResponse({"error": error}, status_code=429)

    try:
        return await comparar_producto(producto, pais, maximo)
    except Exception as err:
        print("[compare]", repr(err))
        return JSONResponse({"error": "No pude completar la búsqueda. Intente de nuevo en un minuto."}, status_code=502)


@app.post("/telegram/webhook")
async def webhook(request: Request, tareas: BackgroundTasks, x_telegram_bot_api_secret_token: str = Header(default="")):
    # Solo Telegram conoce el secreto; así nadie más puede usar el bot gratis
    if not config.TELEGRAM_SECRETO or not hmac.compare_digest(
        x_telegram_bot_api_secret_token.encode(), config.TELEGRAM_SECRETO.encode()
    ):
        return JSONResponse({"error": "no autorizado"}, status_code=403)
    update = await request.json()
    # Se responde enseguida a Telegram y la búsqueda sigue en segundo plano
    tareas.add_task(telegram.procesar_update, update)
    return {"ok": True}
