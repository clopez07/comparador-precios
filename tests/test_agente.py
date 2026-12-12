"""Pruebas SIN gastar créditos: Firecrawl y el LLM se reemplazan por
versiones "de mentira". La red neuronal sí es la real.

    pytest -q
"""

import pytest
from fastapi.testclient import TestClient

from app import agente, config, enlaces, llm, main, telegram

TITULOS = {
    "amazon.com": ["Sony WH-1000XM5 Wireless Noise Canceling Headphones", "Funda rígida para audífonos Sony WH-1000XM5"],
    "ebay.com": ["SONY WH1000XM5 Bluetooth Headphones Black", "Licuadora Oster 600 W"],
}


async def buscar_falso(cliente, consulta, dominios=None, limite=5):
    dominio = (dominios or ["otra-tienda.com"])[0]
    if dominio == "walmart.com":
        raise RuntimeError("tienda caída")
    titulos = TITULOS.get(dominio, ["Sony WH-1000XM5 Headphones"])
    res = [{"url": f"https://www.{dominio}/p/{n}", "title": t, "description": f"Precio ${20 + n * 10}.99"} for n, t in enumerate(titulos)]
    res.append({"url": f"http://inseguro.{dominio}/x", "title": "Sin https", "description": "debe descartarse"})
    return res


recibido = {}


async def llm_falso(instrucciones, mensaje):
    import json

    datos = json.loads(mensaje.split("RESULTADOS:\n")[1])
    recibido["titulos"] = [d["titulo"] for d in datos]
    ofertas = [{"id": d["id"], "producto": d["titulo"][:40], "precio_usd": 50.0 - i, "nota": "prueba"} for i, d in enumerate(datos)]
    ofertas.append({"id": 9999, "producto": "id inventado", "precio_usd": 1, "nota": "debe descartarse"})
    ofertas.append({"id": datos[0]["id"], "producto": "precio negativo", "precio_usd": -5, "nota": ""})
    return {"recomendada_id": datos[-1]["id"], "porque": "Es la más barata.", "consejo": "Confirme el envío.", "ofertas": ofertas}


async def sin_ofertas(cliente, url):
    return []


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(agente, "buscar_web", buscar_falso)
    monkeypatch.setattr(llm, "analizar", llm_falso)
    monkeypatch.setattr(enlaces, "ofertas_del_listado", sin_ofertas)
    monkeypatch.setattr(config, "FIRECRAWL_API_KEY", "fc-prueba")
    monkeypatch.setattr(config, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(config, "TELEGRAM_SECRETO", "secreto-prueba")
    monkeypatch.setattr(config, "CLAVE_ACCESO", "")
    monkeypatch.setattr(config, "MAX_POR_MINUTO", 3)
    main._por_ip.clear()
    main._global.clear()
    with TestClient(main.app) as c:
        yield c


def test_pagina_y_salud(cliente):
    assert cliente.get("/health").status_code == 200
    assert "Comparador de precios" in cliente.get("/").text
    assert "MLP" in cliente.get("/api/info").json()["red_neuronal"]


def test_comparar(cliente):
    assert cliente.post("/api/compare", json={"producto": "a"}).status_code == 400

    r = cliente.post("/api/compare", json={"producto": "audífonos sony wh-1000xm5", "max": 60})
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 5 and j["fallaron"] == 1
    assert all(i["url"].startswith("https://") for i in j["items"])

    # La red neuronal descartó la licuadora y no se la mandó al LLM
    assert j["descartados_red"] >= 1
    assert "Licuadora Oster 600 W" not in recibido["titulos"]
    assert any("WH-1000XM5" in t or "WH1000XM5" in t for t in recibido["titulos"])

    a = j["analisis"]
    ids = {o["id"] for o in a["ofertas"]}
    assert 9999 not in ids, "descarta ids inventados"
    assert all(o["precio_usd"] is None or o["precio_usd"] >= 0 for o in a["ofertas"])
    precios = [o["precio_usd"] for o in a["ofertas"] if o["precio_usd"] is not None]
    assert precios == sorted(precios), "ordenado de menor a mayor"
    assert a["recomendada_id"] in {i["id"] for i in j["items"]}


def test_limite_por_minuto(cliente):
    for _ in range(3):
        cliente.post("/api/compare", json={"producto": "audífonos"})
    assert cliente.post("/api/compare", json={"producto": "audífonos"}).status_code == 429


def test_clave_de_acceso(cliente, monkeypatch):
    monkeypatch.setattr(config, "CLAVE_ACCESO", "ingeniero123")
    assert cliente.post("/api/compare", json={"producto": "audífonos"}).status_code == 401
    r = cliente.post("/api/compare", json={"producto": "audífonos"}, headers={"X-Clave": "ingeniero123"})
    assert r.status_code == 200


def test_webhook_telegram(cliente, monkeypatch):
    enviados = []

    async def llamar_falso(metodo, **datos):
        enviados.append((metodo, datos))
        return {"ok": True}

    monkeypatch.setattr(telegram, "llamar", llamar_falso)
    update = {"message": {"chat": {"id": 42}, "text": "/buscar audífonos sony $60"}}

    assert cliente.post("/telegram/webhook", json=update).status_code == 403, "sin secreto no entra"
    r = cliente.post("/telegram/webhook", json=update, headers={"X-Telegram-Bot-Api-Secret-Token": "secreto-prueba"})
    assert r.status_code == 200

    textos = [d["text"] for m, d in enviados if m == "sendMessage"]
    assert "Buscando" in textos[0]
    assert "Le conviene" in textos[-1] and "https://" in textos[-1]


def test_separar_presupuesto():
    assert telegram.separar_presupuesto("freidora de aire $80") == ("freidora de aire", 80.0)
    assert telegram.separar_presupuesto("licuadora") == ("licuadora", None)


def test_extraer_json_de_modelos_abiertos():
    assert llm.extraer_json('Claro, aquí está:\n{"a": 1}\nSaludos') == {"a": 1}


# --- Enlaces exactos ---


def test_clasificar_y_normalizar_enlaces():
    casos = {
        "https://www.amazon.com/clp/B09Z2QYYD1": ("producto", "https://www.amazon.com/dp/B09Z2QYYD1"),
        "https://www.ebay.com/p/7055061110": ("listado", None),
        "https://www.ebay.com/p/160?iid=820423415519": ("producto", "https://www.ebay.com/itm/820423415519"),
        "https://www.walmart.com/c/kp/sony-wh-xm5": ("listado", None),
        "https://www.aliexpress.com/w/wholesale-sony.html": ("listado", None),
        "https://www.jetstereo.com/product/audifonos-sony?srsltid=AY6E": ("producto", "https://www.jetstereo.com/product/audifonos-sony"),
    }
    for url, (tipo_esperado, normal) in casos.items():
        n = enlaces.normalizar(url)
        assert enlaces.tipo(n) == tipo_esperado, url
        if normal:
            assert n == normal


def test_listado_recomendado_se_cambia_por_publicacion_exacta(monkeypatch):
    import asyncio

    async def buscar_listado(cliente, consulta, dominios=None, limite=5):
        if dominios == ["ebay.com"]:
            return [{"url": "https://www.ebay.com/p/14063155157", "title": "Sony WH-1000XM5 Wireless Headphones", "description": "$239.00"}]
        return []

    async def llm_elige_listado(instrucciones, mensaje):
        import json

        datos = json.loads(mensaje.split("RESULTADOS:\n")[1])
        assert datos[0]["enlace"] == "listado"
        return {"recomendada_id": datos[0]["id"], "porque": "Barato.", "consejo": "", "ofertas": [{"id": datos[0]["id"], "producto": "Sony XM5", "precio_usd": 239.0, "nota": ""}]}

    async def scrape_falso(cliente, url):
        return [
            {"titulo": "Bose QuietComfort Headphones", "precio_usd": 134.99, "url": "https://www.ebay.com/itm/111", "condicion": "New"},
            {"titulo": "Sony WH-1000XM5 Wireless Headphones Black", "precio_usd": 239.0, "url": "https://www.ebay.com/itm/940031172394", "condicion": "New"},
            {"titulo": "Sony WH-1000XM5 Headphones", "precio_usd": 179.99, "url": "https://www.ebay.com/p/22054478105", "condicion": "New"},
        ]

    monkeypatch.setattr(agente, "buscar_web", buscar_listado)
    monkeypatch.setattr(llm, "analizar", llm_elige_listado)
    monkeypatch.setattr(enlaces, "ofertas_del_listado", scrape_falso)

    r = asyncio.run(agente.comparar_producto("audífonos sony wh-1000xm5"))
    rec = next(i for i in r["items"] if i["id"] == r["analisis"]["recomendada_id"])
    assert rec["url"] == "https://www.ebay.com/itm/940031172394", "el de $239, no el Bose ni el catálogo /p/"
    assert rec["enlace"] == "producto"
    assert rec["url_listado"] == "https://www.ebay.com/p/14063155157"
    assert "Enlace exacto" in r["analisis"]["ofertas"][0]["nota"]
