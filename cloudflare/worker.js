// Calculadora de lotaje para Telegram (Cloudflare Worker, gratis).
// Comandos:
//   /calc                  -> lote para las alertas recientes con $500, $1,000, $5,000 y $10,000 pesos
//   /calc 3000             -> lo mismo con el monto que escribas
//   /calc EURUSD 20        -> par y stop en pips (montos estándar)
//   /calc EURUSD 20 3000   -> par, stop en pips y monto
//   /ayuda                 -> instrucciones
// Variables (Settings > Variables and Secrets): BOT_TOKEN (secreto), WEBHOOK_SECRET (secreto), CHAT_ID (opcional).
// Activar una vez: abrir https://<tu-worker>.workers.dev/setup?key=<WEBHOOK_SECRET>

const REPO = "https://raw.githubusercontent.com/Oikodatia/-fx-swing/main/data/";
const TIERS = [500, 1000, 5000, 10000];
const RISK_PCT = 1; // % de la cuenta que se busca arriesgar por operación
const FALLBACK = { MXN: 19.5, JPY: 155, GBP: 0.79, CHF: 0.89, CAD: 1.39, AUD: 1.53, EUR: 0.93 };

const pipSize = (p) => (p.includes("JPY") ? 0.01 : p.startsWith("XAU") ? 0.1 : 0.0001);
const units = (p) => (p.startsWith("XAU") ? 1 : 1000); // unidades en 0.01 lote
const decimals = (p) => (p.includes("JPY") ? 3 : p.startsWith("XAU") ? 2 : 5);
const fmt = (n) => "$" + Math.round(n).toLocaleString("en-US");

function normPair(s) {
  const t = s.toUpperCase().replace(/[^A-Z]/g, "");
  if (t === "GOLD" || t === "ORO") return "XAU/USD";
  return t.length === 6 ? `${t.slice(0, 3)}/${t.slice(3)}` : null;
}

async function rates() {
  try {
    const r = await fetch("https://open.er-api.com/v6/latest/USD", { cf: { cacheTtl: 3600 } });
    const j = await r.json();
    return { ...FALLBACK, ...j.rates };
  } catch {
    return FALLBACK;
  }
}

// Dólares por 1 unidad de la moneda cotizada (la segunda del par)
function usdPerQuote(pair, price, fx) {
  const q = pair.slice(4);
  if (q === "USD") return 1;
  if (pair.startsWith("USD/")) return 1 / price;
  return 1 / (fx[q] || FALLBACK[q] || 1);
}

function table(pair, stopDist, tpDist, price, fx, caps) {
  const lossUsd = stopDist * units(pair) * usdPerQuote(pair, price, fx); // con 0.01 lote
  const lossMxn = lossUsd * fx.MXN;
  const gainMxn = tpDist ? lossMxn * (tpDist / stopDist) : null;
  const rows = ["Capital    Lote  Pierdes   Ganas   Riesgo"];
  for (const cap of caps) {
    const steps = Math.max(1, Math.floor((cap * RISK_PCT) / 100 / lossMxn));
    const lots = steps / 100;
    const loss = lossMxn * steps;
    const pct = (100 * loss) / cap;
    const tag = pct <= 2 ? "✅" : pct <= 5 ? "⚠️" : "❌";
    rows.push(
      `${fmt(cap).padEnd(9)}  ${lots.toFixed(2)}  ${fmt(loss).padEnd(7)}  ${gainMxn ? fmt(gainMxn * steps).padEnd(6) : "  –   "}  ${pct.toFixed(1)}% ${tag}`
    );
  }
  return rows.join("\n");
}

async function recentAlerts() {
  const out = [];
  const now = Date.now();
  try {
    const sw = await (await fetch(REPO + "alerts.json", { cf: { cacheTtl: 60 } })).json();
    for (const a of sw) {
      if (a.bloqueada || !a.entry || !a.sl) continue;
      out.push({ pair: a.pair, kind: "Swing 4h", side: a.signal, entry: a.entry, sl: a.sl, tp: a.tp, t: Date.parse(a.time) });
    }
  } catch {}
  try {
    const st = await (await fetch(REPO + "setups_log.json", { cf: { cacheTtl: 60 } })).json();
    for (const a of st) {
      out.push({ pair: a.pair, kind: "🎯 Intradía", side: a.side, entry: a.entry, sl: a.sl, tp: a.tp,
                 t: Date.parse(a.entrada_t) + 5 * 3600e3 });
    }
  } catch {}
  out.sort((a, b) => b.t - a.t);
  const fresh = out.filter((a) => now - a.t < 24 * 3600e3).slice(0, 3);
  return fresh.length ? fresh : out.slice(0, 1);
}

const HELP =
  "🧮 Calculadora de lotaje\n\n" +
  "/calc → lote para las alertas recientes con $500, $1,000, $5,000 y $10,000\n" +
  "/calc 3000 → con el monto que quieras\n" +
  "/calc EURUSD 20 → par y stop en pips\n" +
  "/calc EURUSD 20 3000 → par, stop en pips y monto\n\n" +
  `El lote busca arriesgar ~${RISK_PCT}% de tu cuenta; el mínimo es 0.01.\n` +
  "✅ riesgo ≤ 2% · ⚠️ ≤ 5% · ❌ más de 5% (no conviene)";

async function answer(text) {
  const parts = text.trim().split(/\s+/);
  const cmd = parts[0].toLowerCase().split("@")[0];
  if (["/start", "/ayuda", "/help"].includes(cmd)) return HELP;
  if (cmd === "/id") return "__ID__";
  if (cmd !== "/calc" && cmd !== "/calculadora") return null;
  const fx = await rates();
  const args = parts.slice(1);
  const pair = args.length >= 2 ? normPair(args[0]) : null;
  if (pair) {
    const pips = parseFloat(args[1]);
    const cap = args[2] ? [parseFloat(args[2].replace(/[,$]/g, ""))] : TIERS;
    if (!(pips > 0) || cap.some((c) => !(c > 0))) return "No entendí. Ejemplo: /calc EURUSD 20 3000";
    const price = pair.startsWith("USD/") ? fx[pair.slice(4)] || 1 : 1;
    return `🧮 ${pair} · stop ${pips} pips\n<pre>${table(pair, pips * pipSize(pair), null, price, fx, cap)}</pre>`;
  }
  const cap = args[0] ? [parseFloat(args[0].replace(/[,$]/g, ""))] : TIERS;
  if (cap.some((c) => !(c > 0))) return "No entendí. Ejemplo: /calc 3000";
  const alerts = await recentAlerts();
  if (!alerts.length) return "No hay alertas guardadas todavía. Usa: /calc EURUSD 20 3000";
  const blocks = alerts.map((a) => {
    const d = decimals(a.pair);
    const stop = Math.abs(a.entry - a.sl);
    const tp = a.tp ? Math.abs(a.tp - a.entry) : null;
    const when = new Date(a.t).toLocaleString("es-MX", { timeZone: "America/Mexico_City", dateStyle: "short", timeStyle: "short" });
    return (
      `${a.kind} · ${a.pair} · ${a.side > 0 ? "COMPRA" : "VENTA"} (${when})\n` +
      `Entrada ${a.entry.toFixed(d)} · SL ${a.sl.toFixed(d)} (${(stop / pipSize(a.pair)).toFixed(0)} pips)` +
      (tp ? ` · TP ${a.tp.toFixed(d)} (${(tp / pipSize(a.pair)).toFixed(0)} pips)` : "") +
      `\n<pre>${table(a.pair, stop, tp, a.entry, fx, cap)}</pre>`
    );
  });
  return "🧮 Calculadora de lotaje\n\n" + blocks.join("\n\n") + `\n\nUSD/MXN ${fx.MXN.toFixed(2)}`;
}

async function tg(env, method, body) {
  return fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/setup") {
      if (url.searchParams.get("key") !== env.WEBHOOK_SECRET) return new Response("clave incorrecta", { status: 403 });
      const r = await tg(env, "setWebhook", {
        url: `${url.origin}/telegram`,
        secret_token: env.WEBHOOK_SECRET,
        allowed_updates: ["message"],
      });
      await tg(env, "setMyCommands", {
        commands: [
          { command: "calc", description: "Lote para las alertas recientes (o /calc 3000)" },
          { command: "ayuda", description: "Cómo usar la calculadora" },
        ],
      });
      return new Response("Listo: " + (await r.text()));
    }
    if (url.pathname !== "/telegram" || request.method !== "POST") return new Response("ok");
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) return new Response("no", { status: 403 });
    const upd = await request.json();
    const msg = upd.message;
    if (!msg || !msg.text) return new Response("ok");
    if (env.CHAT_ID && String(msg.chat.id) !== String(env.CHAT_ID)) return new Response("ok");
    let reply;
    try {
      reply = await answer(msg.text);
    } catch (e) {
      reply = "Hubo un error al calcular. Intenta de nuevo en un minuto.";
    }
    if (reply === "__ID__") reply = `Tu chat id es: ${msg.chat.id}`;
    if (!reply && /^\d/.test(msg.text.trim())) reply = await answer("/calc " + msg.text);
    if (!reply) reply = HELP;
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text: reply, parse_mode: "HTML" });
    return new Response("ok");
  },
};
