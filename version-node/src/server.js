import express from "express";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { config, faltanClaves } from "./config.js";
import { compararProducto } from "./compare.js";

const aqui = path.dirname(fileURLToPath(import.meta.url));
const app = express();
app.disable("x-powered-by");
app.use(express.json({ limit: "10kb" }));
app.use(express.static(path.join(aqui, "..", "public")));

// Límite sencillo por visitante: protege sus créditos de Firecrawl y Claude
const visitas = new Map();
function limitar(req, res, next) {
  const ahora = Date.now();
  const ip = req.ip;
  const recientes = (visitas.get(ip) || []).filter((t) => ahora - t < 60_000);
  if (recientes.length >= config.maxConsultasPorMinuto) {
    return res.status(429).json({ error: "Demasiadas consultas seguidas. Espere un minuto." });
  }
  recientes.push(ahora);
  visitas.set(ip, recientes);
  next();
}
setInterval(() => {
  const ahora = Date.now();
  for (const [ip, ts] of visitas) {
    if (!ts.some((t) => ahora - t < 60_000)) visitas.delete(ip);
  }
}, 5 * 60_000).unref();

app.get("/health", (_req, res) => {
  const faltan = faltanClaves();
  res.status(faltan.length ? 503 : 200).json({ ok: faltan.length === 0, faltan });
});

app.post("/api/compare", limitar, async (req, res) => {
  const faltan = faltanClaves();
  if (faltan.length) {
    return res.status(503).json({ error: `Falta configurar: ${faltan.join(", ")}` });
  }

  const producto = String(req.body?.producto ?? "").trim();
  const pais = String(req.body?.pais ?? "Honduras").trim().slice(0, 60) || "Honduras";
  const max = Number(req.body?.max) > 0 ? Number(req.body.max) : null;

  if (producto.length < 2 || producto.length > 120) {
    return res.status(400).json({ error: "Escriba un producto de 2 a 120 letras." });
  }

  try {
    const resultado = await compararProducto({ producto, pais, max });
    res.json(resultado);
  } catch (err) {
    console.error("[compare]", err);
    res.status(502).json({ error: "No pude completar la búsqueda. Intente de nuevo en un minuto." });
  }
});

app.listen(config.puerto, () => {
  console.log(`Comparador de precios en http://localhost:${config.puerto}`);
  const faltan = faltanClaves();
  if (faltan.length) console.warn(`Aviso: faltan claves en .env: ${faltan.join(", ")}`);
});
