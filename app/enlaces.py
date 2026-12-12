"""Enlaces exactos.

Las tiendas devuelven dos tipos de páginas:
  - "producto": una sola publicación, con su precio (lo que queremos).
  - "listado":  categoría, búsqueda o catálogo con muchos vendedores.
    Ej.: ebay.com/p/..., walmart.com/c/..., aliexpress.com/w/...

Este módulo:
  1. Arregla los enlaces que se pueden arreglar sin costo. Ej.: amazon.com/clp/ASIN
     pasa a amazon.com/dp/ASIN, que es la página exacta del producto.
  2. Dice si un enlace es de producto o de listado.
  3. Si el producto recomendado está en un listado, entra a esa página con
     Firecrawl, saca las ofertas individuales y elige la que corresponde.
"""

import re
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import httpx

from app import config, red_neuronal

# Parámetros de rastreo que no cambian la página
_RASTREO = re.compile(r"^(srsltid|aff_|utm_|ref|_trk|spm|gclid|fbclid|sk$|sk_|tag$|psc$|th$|hash$|mkcid|mkevt|campid|toolid)", re.I)

# Patrones de páginas de UN producto, por tienda
_PRODUCTO = {
    # Honduras (van primero: "walmart.com.hn" debe ganarle a "walmart.")
    "walmart.com.hn": re.compile(r"/p/?$"),
    "jetstereo.": re.compile(r"/product/"),
    "diunsa.": re.compile(r"-\d{5,}/?$"),
    "lacuracaonline.": re.compile(r"/p/?$"),
    "amazon.": re.compile(r"/(dp|gp/product|gp/aw/d)/[A-Z0-9]{10}", re.I),
    "ebay.": re.compile(r"/itm/\d+"),
    "walmart.": re.compile(r"/ip/"),
    "aliexpress.": re.compile(r"/item/\d+"),
}
# Patrones de listados en cualquier tienda
_LISTADO = re.compile(
    r"(/s[/?]|/s$|/search|/sch/|/b/|/c/|/cp/|/browse|/category|/categories|/collections/?$|/clp/|/stores/|"
    r"/wholesale|/w/|/shop/?$|/brand/|/kp/|[?&](q|k|query|searchtext|_nkw)=)",
    re.I,
)


def _tienda(host: str) -> str | None:
    return next((t for t in _PRODUCTO if t in host), None)


def normalizar(url: str) -> str:
    """Quita rastreo y convierte enlaces conocidos a la página exacta."""
    partes = urlsplit(url)
    host, ruta = partes.netloc.lower(), partes.path
    params = {k: v for k, v in parse_qs(partes.query).items() if not _RASTREO.match(k)}

    if "amazon." in host:
        asin = re.search(r"/(?:clp|dp|gp/product|gp/aw/d)/([A-Z0-9]{10})(?:[/?]|$)", ruta + "/", re.I)
        if asin:
            return f"https://{host}/dp/{asin.group(1).upper()}"
    if "ebay." in host:
        # ebay.com/p/CATALOGO?iid=123 es la publicación 123 dentro del catálogo
        iid = (params.get("iid") or [None])[0]
        if iid and iid.isdigit():
            return f"https://{host}/itm/{iid}"
        item = re.search(r"/itm/(?:[^/]+/)?(\d+)", ruta)
        if item:
            return f"https://{host}/itm/{item.group(1)}"
    if "aliexpress." in host:
        item = re.search(r"/item/(\d+)\.html", ruta)
        if item:
            return f"https://{host}/item/{item.group(1)}.html"

    return urlunsplit((partes.scheme, partes.netloc, ruta, urlencode(params, doseq=True), ""))


def tipo(url: str) -> str:
    partes = urlsplit(url)
    host = partes.netloc.lower()
    ruta = partes.path + ("?" + partes.query if partes.query else "")
    tienda = _tienda(host)
    if tienda:
        return "producto" if _PRODUCTO[tienda].search(ruta) else "listado"
    if _LISTADO.search(ruta) or ruta in ("", "/"):
        return "listado"
    return "producto"  # otras tiendas: casi siempre es la página del producto


ESQUEMA_OFERTAS = {
    "type": "object",
    "properties": {
        "ofertas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "titulo": {"type": "string"},
                    "precio_usd": {"type": ["number", "null"]},
                    "url": {"type": "string"},
                    "condicion": {"type": "string"},
                },
                "required": ["titulo", "precio_usd", "url", "condicion"],
            },
        }
    },
    "required": ["ofertas"],
}

INSTRUCCION_OFERTAS = (
    "List each individual product listing or offer on this page with its exact title, "
    "price in USD (null if not shown), condition (new, used, refurbished, open box, for parts) "
    "and the direct URL to that specific listing (on eBay links with /itm/, on Amazon /dp/, "
    "on Walmart /ip/, on AliExpress /item/). Do not include links to search or category pages."
)


async def ofertas_del_listado(cliente: httpx.AsyncClient, url: str) -> list[dict]:
    """Entra al listado con Firecrawl y saca las publicaciones individuales.
    Cuesta ~5 créditos de Firecrawl y tarda ~15 segundos."""
    respuesta = await cliente.post(
        f"{config.FIRECRAWL_URL}/v2/scrape",
        headers={"Authorization": f"Bearer {config.FIRECRAWL_API_KEY}"},
        json={
            "url": url,
            "formats": [{"type": "json", "schema": ESQUEMA_OFERTAS, "prompt": INSTRUCCION_OFERTAS}],
            "onlyMainContent": False,
            "timeout": 60000,
        },
        timeout=90,
    )
    if respuesta.status_code != 200:
        raise RuntimeError(f"Firecrawl scrape respondió {respuesta.status_code}: {respuesta.text[:200]}")
    datos = ((respuesta.json().get("data") or {}).get("json") or {}).get("ofertas") or []
    return [o for o in datos if isinstance(o, dict) and isinstance(o.get("url"), str)]


def elegir_oferta(producto: str, url_listado: str, ofertas: list[dict], precio_esperado: float | None) -> dict | None:
    """De las ofertas del listado, se queda con las que:
      - son una publicación exacta de la misma tienda,
      - la red neuronal confirma que son el producto pedido,
    y elige la del precio que dijo el LLM; si no está, la más barata nueva."""
    host = urlsplit(url_listado).netloc.lower()
    dominio = ".".join(host.split(".")[-2:])
    candidatas = []
    for o in ofertas:
        url = o["url"]
        if url.startswith("/"):
            url = f"https://{host}{url}"
        if not url.startswith("https://"):
            continue
        url = normalizar(url)
        if dominio not in urlsplit(url).netloc.lower() or tipo(url) != "producto":
            continue
        precio = o.get("precio_usd")
        candidatas.append({
            "titulo": str(o.get("titulo") or "")[:160],
            "url": url,
            "precio_usd": float(precio) if isinstance(precio, (int, float)) and not isinstance(precio, bool) and precio > 0 else None,
            "condicion": str(o.get("condicion") or "")[:40],
        })
    if not candidatas:
        return None

    probs = red_neuronal.probabilidades(producto, [c["titulo"] for c in candidatas])
    candidatas = [c for c, p in zip(candidatas, probs) if p >= config.UMBRAL_COINCIDENCIA and c["precio_usd"]]
    if not candidatas:
        return None

    if precio_esperado:
        iguales = [c for c in candidatas if abs(c["precio_usd"] - precio_esperado) <= max(0.01 * precio_esperado, 0.5)]
        if iguales:
            return iguales[0]
    nuevas = [c for c in candidatas if "new" in c["condicion"].lower() or "nuevo" in c["condicion"].lower()]
    return min(nuevas or candidatas, key=lambda c: c["precio_usd"])
