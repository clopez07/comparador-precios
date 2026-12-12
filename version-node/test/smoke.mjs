// Prueba rápida SIN gastar créditos: levanta Firecrawl y Claude "de mentira",
// enciende el servidor real apuntando a ellos y revisa que todo responda bien.
//   npm test

import http from "node:http";
import { spawn } from "node:child_process";
import assert from "node:assert/strict";

function leerCuerpo(req) {
  return new Promise((ok) => {
    let t = "";
    req.on("data", (c) => (t += c));
    req.on("end", () => ok(JSON.parse(t || "{}")));
  });
}

// Servicios falsos
const falso = http.createServer(async (req, res) => {
  const cuerpo = await leerCuerpo(req);
  res.setHeader("Content-Type", "application/json");

  if (req.url === "/v2/search") {
    assert.equal(req.headers.authorization, "Bearer fc-prueba");
    const dominio = cuerpo.includeDomains?.[0] || "otra-tienda.com";
    return res.end(
      JSON.stringify({
        success: true,
        data: {
          web: [
            { url: `https://www.${dominio}/p/1`, title: `Audífonos A en ${dominio}`, description: "Precio $19.99 envío gratis" },
            { url: `https://www.${dominio}/p/2`, title: `Audífonos B en ${dominio}`, description: "Ahora $39.50" },
            { url: `http://inseguro.${dominio}/x`, title: "Sin https", description: "debe descartarse" },
          ],
        },
      })
    );
  }

  if (req.url === "/v1/messages") {
    assert.equal(req.headers["x-api-key"], "sk-prueba");
    const datos = JSON.parse(cuerpo.messages[0].content.split("RESULTADOS:\n")[1]);
    const ofertas = datos.map((d, i) => ({ id: d.id, producto: d.titulo, precio_usd: i === 0 ? 19.99 : 39.5, nota: "prueba" }));
    ofertas.push({ id: 9999, producto: "id inventado", precio_usd: 1, nota: "debe descartarse" });
    const texto = "Claro, aquí está:\n" + JSON.stringify({ recomendada_id: datos[0].id, porque: "Es la más barata.", consejo: "Confirme el envío.", ofertas });
    return res.end(JSON.stringify({ content: [{ type: "text", text: texto }] }));
  }

  res.statusCode = 404;
  res.end("{}");
});
await new Promise((ok) => falso.listen(0, "127.0.0.1", ok));
const pf = falso.address().port;

// Servidor real
const PUERTO = 3999;
const hijo = spawn("node", ["src/server.js"], {
  env: {
    ...process.env,
    PORT: String(PUERTO),
    FIRECRAWL_API_KEY: "fc-prueba",
    ANTHROPIC_API_KEY: "sk-prueba",
    FIRECRAWL_BASE_URL: `http://127.0.0.1:${pf}`,
    ANTHROPIC_BASE_URL: `http://127.0.0.1:${pf}`,
    MAX_CONSULTAS_POR_MINUTO: "3",
  },
  stdio: ["ignore", "pipe", "inherit"],
});
await new Promise((ok) => hijo.stdout.on("data", (d) => String(d).includes("http://localhost") && ok()));

const base = `http://127.0.0.1:${PUERTO}`;
const post = (b) => fetch(`${base}/api/compare`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });

let fallo = null;
try {
  const salud = await fetch(`${base}/health`);
  assert.equal(salud.status, 200);

  const pagina = await (await fetch(`${base}/`)).text();
  assert.match(pagina, /Comparador de precios/);

  const mala = await post({ producto: "a" });
  assert.equal(mala.status, 400);

  const buena = await post({ producto: "audífonos", pais: "Honduras", max: 50 });
  assert.equal(buena.status, 200);
  const j = await buena.json();
  assert.equal(j.total, 5);
  assert.equal(j.fallaron, 0);
  assert.ok(j.items.every((i) => i.url.startsWith("https://")), "solo enlaces https");
  assert.equal(j.items.length, 10, "5 consultas x 2 enlaces https");
  assert.equal(j.analisis.recomendada_id, j.items[0].id);
  assert.ok(!j.analisis.ofertas.some((o) => o.id === 9999), "descarta ids inventados");
  assert.equal(j.analisis.ofertas[0].precio_usd, 19.99);

  await post({ producto: "audífonos" });
  const limitada = await post({ producto: "audífonos" });
  assert.equal(limitada.status, 429, "límite por minuto");

  console.log("Todo bien: 7 comprobaciones pasaron.");
} catch (e) {
  fallo = e;
} finally {
  hijo.kill();
  falso.close();
}
if (fallo) {
  console.error("FALLÓ:", fallo.message);
  process.exit(1);
}
