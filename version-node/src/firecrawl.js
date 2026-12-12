// Conexión directa con Firecrawl (API REST, sin librerías extra).
// Documentación: https://docs.firecrawl.dev/api-reference/endpoint/search

import { config } from "./config.js";

/**
 * Busca en la web con Firecrawl.
 * @param {string} query            Lo que se busca
 * @param {object} opciones
 * @param {string[]} [opciones.dominios]  Limitar a estas tiendas (ej. ["amazon.com"])
 * @param {number}   [opciones.limite]    Cuántos resultados traer
 * @returns {Promise<Array<{url:string,title:string,description:string}>>}
 */
export async function buscarWeb(query, { dominios, limite = 5 } = {}) {
  const cuerpo = {
    query,
    limit: limite,
    sources: [{ type: "web" }],
  };
  if (dominios && dominios.length) cuerpo.includeDomains = dominios;

  const respuesta = await fetch(`${config.firecrawlUrl}/v2/search`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${config.firecrawlKey}`,
    },
    body: JSON.stringify(cuerpo),
    signal: AbortSignal.timeout(60_000),
  });

  if (!respuesta.ok) {
    const detalle = (await respuesta.text()).slice(0, 200);
    throw new Error(`Firecrawl respondió ${respuesta.status}: ${detalle}`);
  }

  const json = await respuesta.json();
  const web = json?.data?.web;
  return Array.isArray(web) ? web : [];
}
