"""El modelo de lenguaje (LLM): lee los resultados, saca precios y redacta la
recomendación. Es una red neuronal grande tipo Transformer que se usa por
internet; no se entrena aquí.

Se puede usar Claude (LLM_PROVIDER=anthropic) o cualquier servicio
compatible con OpenAI (LLM_PROVIDER=openai), por ejemplo NVIDIA NIM o Ollama."""

import json

from app import config

# Forma exacta de la respuesta que pedimos
ESQUEMA = {
    "type": "object",
    "properties": {
        "recomendada_id": {"type": ["integer", "null"]},
        "porque": {"type": "string"},
        "consejo": {"type": "string"},
        "ofertas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "producto": {"type": "string"},
                    "precio": {"type": ["number", "null"]},
                    "moneda": {"type": "string", "enum": ["USD", "HNL"]},
                    "apta": {"type": "boolean"},
                    "nota": {"type": "string"},
                },
                "required": ["id", "producto", "precio", "moneda", "apta", "nota"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["recomendada_id", "porque", "consejo", "ofertas"],
    "additionalProperties": False,
}


async def analizar(instrucciones: str, mensaje: str) -> dict:
    if config.LLM_PROVIDER == "anthropic":
        return await _con_claude(instrucciones, mensaje)
    return await _con_openai(instrucciones, mensaje)


async def _con_claude(instrucciones: str, mensaje: str) -> dict:
    import anthropic

    cliente = anthropic.AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY)
    try:
        respuesta = await cliente.beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=instrucciones,
            messages=[{"role": "user", "content": mensaje}],
            # Tarea de lectura sencilla: esfuerzo bajo = más rápido y barato
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}},
            # Si el modelo declina la petición, la API reintenta con otro modelo
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise RuntimeError("La clave de Claude no es válida (ANTHROPIC_API_KEY)") from e
    except anthropic.RateLimitError as e:
        raise RuntimeError("Claude está limitando las consultas; espere un momento") from e
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude respondió {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise RuntimeError("No se pudo conectar con Claude") from e

    if respuesta.stop_reason == "refusal":
        raise RuntimeError("Claude no quiso analizar esta búsqueda")
    texto = "".join(b.text for b in respuesta.content if b.type == "text")
    return json.loads(texto)


async def _con_openai(instrucciones: str, mensaje: str) -> dict:
    import openai

    # Ollama no pide clave, pero la librería exige un texto cualquiera
    cliente = openai.AsyncOpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY or "sin-clave", timeout=90)
    extra = {}
    if config.LLM_RAZONAMIENTO:
        # Modelos que "piensan" antes de responder (ej. Nemotron): con "low"
        # piensan poco, responden en ~40 s y eligen bien
        extra["reasoning_effort"] = config.LLM_RAZONAMIENTO
    try:
        respuesta = await cliente.chat.completions.create(
            model=config.LLM_MODEL,
            # Espacio de sobra: el razonamiento también cuenta en este límite
            max_tokens=12000,
            **extra,
            messages=[
                {"role": "system", "content": instrucciones},
                {"role": "user", "content": mensaje},
            ],
        )
    except openai.AuthenticationError as e:
        raise RuntimeError("La clave del modelo de lenguaje no es válida (LLM_API_KEY)") from e
    except openai.RateLimitError as e:
        raise RuntimeError("El proveedor del modelo está limitando las consultas; espere un momento") from e
    except openai.APIStatusError as e:
        if e.status_code in (404, 410):
            raise RuntimeError(
                f"El modelo '{config.LLM_MODEL}' ya no existe en {config.LLM_BASE_URL}. "
                "Cambie LLM_MODEL por uno disponible (vea el README)."
            ) from e
        raise RuntimeError(f"El proveedor del modelo respondió {e.status_code}") from e
    except openai.APIConnectionError as e:
        raise RuntimeError(f"No se pudo conectar con {config.LLM_BASE_URL}") from e
    opcion = respuesta.choices[0]
    if opcion.finish_reason == "length" and not opcion.message.content:
        raise RuntimeError("El modelo gastó todo el espacio pensando; use LLM_RAZONAMIENTO=low")
    return extraer_json(opcion.message.content or "")


def extraer_json(texto: str) -> dict:
    """Los modelos abiertos a veces agregan texto antes o después del JSON."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin == -1:
        raise RuntimeError("El modelo no devolvió JSON")
    return json.loads(texto[inicio : fin + 1])
