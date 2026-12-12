"""Conexión con Firecrawl: busca el producto en internet y trae título,
enlace y texto de cada resultado. No es una red neuronal, es el "mensajero".
Documentación: https://docs.firecrawl.dev/api-reference/endpoint/search"""

import httpx

from app import config


async def buscar_web(cliente: httpx.AsyncClient, consulta: str, dominios: list[str] | None = None, limite: int = 5, con_contenido: bool = False) -> list[dict]:
    """con_contenido=True trae también el texto de cada página ("markdown").
    Cuesta 1 crédito más por resultado; se usa en tiendas cuyo resumen no
    muestra el precio."""
    cuerpo = {"query": consulta, "limit": limite, "sources": [{"type": "web"}]}
    if dominios:
        cuerpo["includeDomains"] = dominios
    if con_contenido:
        cuerpo["scrapeOptions"] = {"formats": ["markdown"], "onlyMainContent": True}

    respuesta = await cliente.post(
        f"{config.FIRECRAWL_URL}/v2/search",
        json=cuerpo,
        headers={"Authorization": f"Bearer {config.FIRECRAWL_API_KEY}"},
        timeout=90,
    )
    if respuesta.status_code != 200:
        raise RuntimeError(f"Firecrawl respondió {respuesta.status_code}: {respuesta.text[:200]}")

    web = (respuesta.json().get("data") or {}).get("web")
    return web if isinstance(web, list) else []
