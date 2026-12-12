# Agente de compras: comparador de precios con red neuronal

Usted escribe un producto. El agente lo busca **primero en tiendas de Honduras** (Diunsa, Jetstereo, Walmart Honduras) y luego en Amazon, eBay, AliExpress, Walmart y otras tiendas. Descarta lo que no es el producto (fundas, cables, otros modelos) y recomienda la opción que más conviene: la más barata de Honduras, salvo que afuera salga más de 15 % más barato.

Se usa de dos formas, con el mismo agente detrás:

- **Página web**, publicada en Render, para que cualquiera (por ejemplo, el ingeniero) haga consultas.
- **Bot de Telegram**: se le escribe `audífonos sony` y responde solo.

Todo está hecho en **Python** (FastAPI).

---

## ¿Qué redes neuronales usa?

El proyecto usa **dos redes neuronales**, con papeles distintos:

| # | Red | Tipo | ¿Quién la entrenó? | ¿Dónde corre? | Para qué |
|---|---|---|---|---|---|
| 1 | **paraphrase-multilingual-MiniLM-L12-v2** | Transformer tipo BERT: 12 capas de atención, 118 M de parámetros | Ya viene entrenada (sentence-transformers) | En nuestro servidor, con ONNX Runtime | Convierte cada texto en un vector de 384 números. Textos con el mismo significado, en español o en inglés, quedan cerca. |
| 2 | **Clasificador MLP** (perceptrón multicapa) | Red densa: 8 → 16 → 8 → 1, ReLU + sigmoide, optimizador Adam | **Nosotros** (`entrenar/entrenar_red.py`) | En nuestro servidor | Decide si cada resultado **es** el producto pedido (probabilidad de 0 a 1). |
| 3 | LLM: Claude, o Nemotron vía NVIDIA NIM | Transformer generativo grande | Su fabricante | Por internet (API) | Lee el precio dentro del texto de cada tienda y redacta la recomendación. |

Las redes 1 y 2 son la parte propia del proyecto. El LLM se usa como servicio.

### Cómo trabaja la red propia

```
consulta: "audífonos sony wh-1000xm5"        título: "Funda rígida para Sony WH-1000XM5"
              │                                              │
              └──────────► Transformer MiniLM ◄──────────────┘
                          (vector de 384 c/u)
                                  │
                       similitud coseno = 0.71
                                  │
     + 7 señales más: palabras en común, códigos de modelo que coinciden,
       palabra de accesorio en el título ("funda"), "para/for", largo...
                                  │
                     MLP  8 → 16 → 8 → 1
                                  │
             probabilidad de ser el producto = 0.01  → se descarta
```

### Resultados del entrenamiento

Validación cruzada de 4 vueltas. En cada vuelta, los **productos de prueba nunca se vieron al entrenar**:

| Método | Precisión |
|---|---|
| Solo similitud coseno del Transformer (línea base) | 81.7 % |
| **Transformer + MLP entrenado** | **96.9 %** |

Ejemplo con la consulta "audífonos sony wh-1000xm5":

| Título | Probabilidad |
|---|---|
| Sony WH-1000XM5 Wireless Noise Canceling Headphones | 0.99 |
| Funda rígida para audífonos Sony WH-1000XM5 | 0.01 |
| Licuadora Oster 600 W | 0.04 |

La curva de la pérdida queda en `entrenar/curva_entrenamiento.png`.

> **Importante:** los 1 080 pares de entrenamiento son de ejemplo, armados a mano en `entrenar/generar_datos.py` (24 productos). Para una red más confiable, agreguen pares sacados de búsquedas reales en `entrenar/datos_reales.csv` (columnas `consulta,titulo,etiqueta,grupo`) y vuelvan a entrenar.

---

## Cómo funciona el agente completo

```
 Página web ─┐                                   ┌─► Firecrawl ─► Honduras: Diunsa, Jetstereo, Walmart HN
             ├─► app/main.py ─► app/agente.py ───┤               USA: Amazon, eBay, AliExpress, Walmart
 Telegram ───┘   (FastAPI)       1. buscar       │               y otras tiendas
                                 2. red neuronal ─► descarta lo que no es el producto
                                 3. LLM ──────────► saca precios (L o $), marca usados/agotados
                                 4. revisar: lempiras → dólares (tasa del día) y
                                    regla de prioridad Honduras (MARGEN_HONDURAS)
```

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `app/main.py` | Servidor web: la página, `/api/compare` y el webhook de Telegram |
| `app/agente.py` | El agente: los 4 pasos |
| `app/red_neuronal.py` | **La red neuronal propia** (Transformer + MLP) |
| `app/preparar_modelo.py` | Descarga el Transformer y lo prepara para que quepa en 512 MB |
| `app/llm.py` | Llamada al LLM (Claude o compatible con OpenAI) |
| `app/firecrawl.py` | Búsqueda en tiendas |
| `app/telegram.py` | El bot de Telegram |
| `app/config.py` | Lee las claves y ajustes |
| `static/index.html` | La página que ve el usuario |
| `entrenar/generar_datos.py` | Crea los pares de entrenamiento |
| `entrenar/entrenar_red.py` | Entrena el MLP y muestra las métricas |
| `modelo/clasificador.joblib` | El MLP ya entrenado (se sube con el proyecto) |
| `bot_local.py` | Corre el bot de Telegram en su computadora |
| `tests/` | Pruebas automáticas (no gastan créditos) |
| `render.yaml` | Configuración para Render |
| `version-node/` | La versión anterior en Node.js, solo como referencia |

---

## Correrlo en su computadora

Necesita Python 3.11.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env          # y ponga sus claves
python -m app.red_neuronal --descargar     # baja y prepara el Transformer (una vez, ~500 MB)

uvicorn app.main:app --reload
```

Abra http://localhost:8000

Otros comandos:

```bash
pytest -q                                      # pruebas, sin gastar créditos
python -m app.red_neuronal "audífonos sony"    # probar la red sola
python entrenar/generar_datos.py && python entrenar/entrenar_red.py   # reentrenar
python bot_local.py                            # bot de Telegram sin Render
```

### ¿Qué LLM usar?

En `.env` se elige con `LLM_PROVIDER`:

- `anthropic`: Claude. Necesita `ANTHROPIC_API_KEY` (https://console.anthropic.com). Modelo por defecto: `claude-opus-5-5`. Se puede cambiar con `CLAUDE_MODEL`, por ejemplo `claude-sonnet-5-5`, que es más barato.
- `openai`: cualquier servicio compatible con OpenAI. Por ejemplo, NVIDIA NIM con `LLM_BASE_URL=https://integrate.api.nvidia.com/v1` y `LLM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b` (Llama 3.3 fue retirado de NVIDIA en diciembre de 2026) u Ollama. **Ollama solo sirve en su computadora, no en Render.**

---

## Crear el bot de Telegram

1. En Telegram, busque **@BotFather** y escríbale `/newbot`.
2. Elija un nombre y un usuario que termine en `bot`.
3. BotFather le da un **token**. Póngalo en `TELEGRAM_BOT_TOKEN`.
4. En Render no hay que hacer nada más: al arrancar, el servidor le avisa a Telegram su dirección (webhook).

Uso del bot:

- `audífonos sony inalámbricos`
- `/buscar licuadora 600 W`
- `freidora de aire $80` (el número después de `$` es el presupuesto máximo)

---

## Desplegar en Render

1. **Subir el proyecto a GitHub** (repositorio privado o público). El archivo `.env` **no** se sube, porque ya está en `.gitignore`. Sí se suben `modelo/clasificador.joblib` y `entrenar/datos_pares.csv`.
   ```bash
   git init && git add . && git commit -m "Agente de compras"
   # cree el repositorio en github.com y siga las instrucciones para "push"
   ```
2. En https://dashboard.render.com: **New → Blueprint**, elija el repositorio. Render lee `render.yaml` solo.
3. Render le pide los valores secretos:
   - `FIRECRAWL_API_KEY`
   - `ANTHROPIC_API_KEY` (o cambie `LLM_PROVIDER` a `openai` y agregue `LLM_BASE_URL`, `LLM_API_KEY` y `LLM_MODEL`)
   - `TELEGRAM_BOT_TOKEN` (déjelo vacío si no usará el bot)
   - `CLAVE_ACCESO`: una contraseña para la página. **Recomendado**, porque cada consulta gasta créditos. Désela al ingeniero.
4. **Apply**. La primera construcción tarda unos 5 minutos porque descarga el Transformer.
5. Render le da una dirección como `https://comparador-precios.onrender.com`. Esa es la que comparte con el ingeniero.

Para revisar que todo quedó configurado, abra `https://SU-DIRECCION/health`. Debe decir `"ok": true`.

### Cosas que conviene saber del plan gratis

- **Memoria:** el plan gratis tiene 512 MB. El servidor completo usa unos 320 MB (medido en un contenedor limitado a 512 MB).
- **Se duerme:** tras 15 minutos sin visitas, Render apaga el servicio. La siguiente visita tarda alrededor de 1 minuto en despertarlo. Lo mismo pasa con el primer mensaje al bot. Antes de una demostración, abra la página un par de minutos antes.
- **Límites:** 6 consultas por minuto por persona y 60 por hora en total. Se cambian con `MAX_CONSULTAS_POR_MINUTO` y `MAX_CONSULTAS_POR_HORA`.

---

## Decisiones técnicas (para la exposición)

- **¿Por qué no usar solo el LLM?** Porque el LLM cuesta por cada palabra que lee. La red propia descarta antes lo que no sirve, así el LLM lee menos, responde más rápido y cuesta menos. Además, la red sí la entrenamos y la podemos explicar por dentro.
- **¿Por qué el MLP recibe 8 señales y no los 384 números del vector?** Lo probamos. Con 769 entradas (q·t, |q−t| y el coseno), la red memorizaba los títulos de entrenamiento y llegaba a darle 0.73 a una licuadora cuando se buscaban audífonos. Con 8 señales con significado claro, generaliza a productos que nunca vio: 96.9 %.
- **¿Cómo cabe un Transformer de 118 M de parámetros en 512 MB?** El 80 % de sus parámetros es la tabla de vocabulario (250 mil piezas × 384). `app/preparar_modelo.py` la saca del modelo y la deja en disco. Al consultar, solo se leen las filas de las palabras usadas (`numpy.memmap`). También se usa el tokenizador SentencePiece en lugar de `tokenizer.json`, que ocupaba 300 MB de RAM. Resultado: de ~715 MB a ~350 MB, con **exactamente** los mismos vectores (verificado).
- **Seguridad:** las claves solo viven en variables de entorno. El webhook de Telegram exige un secreto. El texto de las tiendas se trata como datos, no como órdenes. El servidor revisa la respuesta del LLM (ids que existan, precios válidos) antes de mostrarla.

- **Prioridad Honduras:** comprar en Honduras evita envío, aduana y espera, así que se recomienda la opción hondureña más barata salvo que afuera cueste más de `MARGEN_HONDURAS` (15 %) menos. La regla la aplica el código, no el LLM: si el LLM elige otra cosa, el servidor lo corrige y explica por qué. Los lempiras se pasan a dólares en el código con la tasa del día (open.er-api.com; si falla, `TASA_LEMPIRA`).
- **¿Por qué las tiendas de Honduras van en una sola consulta?** Firecrawl permite unas 10 consultas por minuto. Las tres tiendas van juntas y se pide el texto de cada página, porque su resumen casi nunca trae el precio. Así también se detecta si el producto está AGOTADO.

## Siguientes mejoras

- Etiquetar resultados reales de búsquedas y agregarlos a `entrenar/datos_reales.csv`.
- Entrar a cada página de producto para leer el precio exacto (Firecrawl `/v2/scrape`), porque hoy sale del texto del buscador y a veces no aparece.
- Guardar el historial de precios y avisar por Telegram cuando baje.
- Sumar al precio de afuera un estimado de envío e impuestos a Honduras, en lugar de usar un margen fijo.
