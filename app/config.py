"""Toda la configuración sale de variables de entorno (archivo .env en su
computadora, o la sección "Environment" en Render). Así las claves nunca
quedan escritas en el código."""

import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def leer(nombre: str, por_defecto: str = "") -> str:
    valor = os.getenv(nombre, "")
    return valor.strip() if valor and valor.strip() else por_defecto


# --- Búsqueda en tiendas (Firecrawl) ---
FIRECRAWL_API_KEY = leer("FIRECRAWL_API_KEY")
FIRECRAWL_URL = leer("FIRECRAWL_BASE_URL", "https://api.firecrawl.dev")

# --- Modelo de lenguaje que lee precios y redacta la recomendación ---
# "anthropic" = Claude.  "openai" = cualquier servicio compatible con OpenAI
# (NVIDIA NIM, Groq, Ollama en su computadora, etc.)
LLM_PROVIDER = leer("LLM_PROVIDER", "anthropic").lower()
ANTHROPIC_API_KEY = leer("ANTHROPIC_API_KEY")
CLAUDE_MODEL = leer("CLAUDE_MODEL", "claude-opus-5-5")
LLM_BASE_URL = leer("LLM_BASE_URL")
LLM_API_KEY = leer("LLM_API_KEY")
LLM_MODEL = leer("LLM_MODEL")
# Solo para modelos que razonan (ej. Nemotron en NVIDIA): low, medium o high
LLM_RAZONAMIENTO = leer("LLM_RAZONAMIENTO")

# --- Red neuronal propia (emparejar productos) ---
EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2 (ONNX, 32 bits)"
CARPETA_MODELOS = RAIZ / "modelo"
ARCHIVO_CLASIFICADOR = CARPETA_MODELOS / "clasificador.joblib"
UMBRAL_COINCIDENCIA = float(leer("UMBRAL_COINCIDENCIA", "0.4"))

# --- Bot de Telegram ---
TELEGRAM_BOT_TOKEN = leer("TELEGRAM_BOT_TOKEN")
# Telegram solo acepta letras, números, "_" y "-" (máx. 256). Render genera el
# secreto con "+", "/" y "=", así que se convierte a un hash hexadecimal.
_secreto = leer("TELEGRAM_WEBHOOK_SECRET")
TELEGRAM_SECRETO = hashlib.sha256(_secreto.encode()).hexdigest() if _secreto else ""
# Render llena RENDER_EXTERNAL_URL solo; en otro hosting use URL_PUBLICA
URL_PUBLICA = leer("URL_PUBLICA", leer("RENDER_EXTERNAL_URL")).rstrip("/")

# --- Protección de créditos ---
MAX_POR_MINUTO = int(leer("MAX_CONSULTAS_POR_MINUTO", "6"))
MAX_POR_HORA_TOTAL = int(leer("MAX_CONSULTAS_POR_HORA", "60"))
CLAVE_ACCESO = leer("CLAVE_ACCESO")  # opcional: contraseña para la página web

# Tiendas de Honduras: se buscan juntas en UNA consulta (Firecrawl permite
# pocas por minuto) y tienen prioridad. Precios en lempiras.
TIENDAS_HONDURAS = [
    ("Diunsa", "diunsa.hn"),
    ("Jetstereo", "jetstereo.com"),
    ("Walmart Honduras", "walmart.com.hn"),
    ("Tecnova", "tecnova.hn"),
    ("CyD Tecnologia", "cdtechnologia.net"),
    ("Sycom", "sycomhn.com"),
    ("Skytek Security", "skyteksecurity.hn")
]
# Lempiras por dólar si no se puede leer la tasa del día
TASA_LEMPIRA = float(leer("TASA_LEMPIRA", "26.5"))
# Se recomienda Honduras salvo que USA salga más de este % más barato
# (comprar afuera suma envío, aduana y espera)
MARGEN_HONDURAS = float(leer("MARGEN_HONDURAS", "15")) / 100

# Tiendas de Estados Unidos donde se busca (nombre, dominio). Agregue más aquí.
TIENDAS = [
    ("Amazon", "amazon.com"),
    ("eBay", "ebay.com"),
    ("AliExpress", "aliexpress.com"),
    ("Walmart", "walmart.com"),
]


def faltan_claves() -> list[str]:
    faltan = []
    if not FIRECRAWL_API_KEY:
        faltan.append("FIRECRAWL_API_KEY")
    if LLM_PROVIDER == "anthropic":
        if not ANTHROPIC_API_KEY:
            faltan.append("ANTHROPIC_API_KEY")
    elif LLM_PROVIDER == "openai":
        if not LLM_BASE_URL:
            faltan.append("LLM_BASE_URL")
        if not LLM_MODEL:
            faltan.append("LLM_MODEL")
    else:
        faltan.append("LLM_PROVIDER (use 'anthropic' u 'openai')")
    return faltan
