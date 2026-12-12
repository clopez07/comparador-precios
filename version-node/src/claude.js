// Conexión directa con Claude (API de Anthropic, sin librerías extra).
// Claude es el "cerebro" que lee los resultados y decide qué conviene.

import { config } from "./config.js";

/**
 * Le manda un texto a Claude y devuelve su respuesta como texto.
 */
export async function preguntar(instrucciones, mensaje, { maxTokens = 2000 } = {}) {
  const respuesta = await fetch(`${config.anthropicUrl}/v1/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": config.anthropicKey,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({
      model: config.modelo,
      max_tokens: maxTokens,
      system: instrucciones,
      messages: [{ role: "user", content: mensaje }],
    }),
    signal: AbortSignal.timeout(90_000),
  });

  if (!respuesta.ok) {
    const detalle = (await respuesta.text()).slice(0, 200);
    throw new Error(`Claude respondió ${respuesta.status}: ${detalle}`);
  }

  const json = await respuesta.json();
  return (json.content || [])
    .filter((b) => b.type === "text")
    .map((b) => b.text)
    .join("");
}

/**
 * Igual que preguntar(), pero espera que la respuesta sea JSON.
 */
export async function preguntarJson(instrucciones, mensaje, opciones) {
  const texto = await preguntar(instrucciones, mensaje, opciones);
  const inicio = texto.indexOf("{");
  const fin = texto.lastIndexOf("}");
  if (inicio === -1 || fin === -1) throw new Error("Claude no devolvió JSON");
  return JSON.parse(texto.slice(inicio, fin + 1));
}
