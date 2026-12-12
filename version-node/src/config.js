// Toda la configuración sale de variables de entorno (archivo .env).
// Así las claves nunca quedan escritas en el código.

function leer(nombre, porDefecto) {
  const v = process.env[nombre];
  return v && v.trim() !== "" ? v.trim() : porDefecto;
}

export const config = {
  puerto: Number(leer("PORT", "3000")),

  // Firecrawl: lee las tiendas en internet
  firecrawlKey: leer("FIRECRAWL_API_KEY", ""),
  firecrawlUrl: leer("FIRECRAWL_BASE_URL", "https://api.firecrawl.dev"),

  // Claude: analiza los resultados y recomienda
  anthropicKey: leer("ANTHROPIC_API_KEY", ""),
  anthropicUrl: leer("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
  modelo: leer("CLAUDE_MODEL", "claude-sonnet-5-5"),

  // Protección para no gastar créditos de más
  maxConsultasPorMinuto: Number(leer("MAX_CONSULTAS_POR_MINUTO", "6")),

  // Tiendas donde se busca (nombre, dominio)
  tiendas: [
    ["Amazon", "amazon.com"],
    ["eBay", "ebay.com"],
    ["AliExpress", "aliexpress.com"],
    ["Walmart", "walmart.com"],
  ],
};

export function faltanClaves() {
  const faltan = [];
  if (!config.firecrawlKey) faltan.push("FIRECRAWL_API_KEY");
  if (!config.anthropicKey) faltan.push("ANTHROPIC_API_KEY");
  return faltan;
}
