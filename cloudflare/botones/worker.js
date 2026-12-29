// Botones instantáneos del bot de alertas (Cloudflare Worker + D1, gratis).
// Contesta al momento /nueva y los botones g|e n s l a c; lo demás lo guarda en D1 y scan.py lo lee en GET /updates.
// Si algo falla (sin precio, alerta aún no publicada), también lo guarda y lo resuelve scan.py como antes.
// Única variable (Settings > Variables and Secrets): BOT_TOKEN. Binding D1: DB.
// La clave entre scan.py y el worker se deriva del token en ambos lados; el id del grupo lo manda scan.py.
// El webhook lo activa scan.py cuando existe el secret WORKER_URL en GitHub y el worker responde bien.

const RAW = "https://raw.githubusercontent.com/Oikodatia/-fx-swing/main/data/";
const LOTS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (n / 100).toFixed(2));
const PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "EURJPY", "XAUUSD", "EURGBP", "USDCHF", "AUDUSD", "GBPJPY"];
const UA = { "user-agent": "Mozilla/5.0" };

const from6 = (s) => `${s.slice(0, 3)}/${s.slice(3)}`;
const PRUEBA = { NASUSD: "Nasdaq 100", BRNUSD: "Brent", BTCUSD: "Bitcoin" }; // señales en prueba
const APROX = ["NASUSD", "BRNUSD"]; // solo hay precio del futuro, con retraso
const YF = { NASUSD: "NQ=F", BRNUSD: "BZ=F", BTCUSD: "BTC-USD", XAUUSD: "GC=F" };
const name = (p) => PRUEBA[p] || from6(p);
const gold = (p) => p.startsWith("XAU");
const dec = (p) => (p === "BRNUSD" ? 3 : PRUEBA[p] ? 1 : gold(p) ? 2 : p.includes("JPY") ? 3 : 5);
const steps = (p) => (p === "BRNUSD" ? [0.1, 0.01] : PRUEBA[p] ? [100, 10] : gold(p) ? [10, 1] : p.includes("JPY") ? [0.1, 0.01] : [0.001, 0.0001]);
const fmt = (p, x) => x.toLocaleString("en-US", { minimumFractionDigits: dec(p), maximumFractionDigits: dec(p) });
const side = (d) => (d === 1 ? "COMPRA" : "VENTA");

async function tg(env, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  const j = await r.json();
  if (!j.ok) console.log(method, j.description);
  return j;
}
const kb = (rows) => ({ inline_keyboard: rows.map((r) => r.map(([text, callback_data]) => ({ text, callback_data }))) });
const answer = (env, id, text = "") => tg(env, "answerCallbackQuery", { callback_query_id: id, text });
const edit = (env, mid, text, rows = []) =>
  tg(env, "editMessageText", { chat_id: env.CHAT_ID, message_id: mid, text, reply_markup: kb(rows) });
const send = (env, text, rows, reply) =>
  tg(env, "sendMessage", { chat_id: env.CHAT_ID, text, reply_markup: kb(rows),
    reply_parameters: { message_id: reply, allow_sending_without_reply: true } });

// ---------- precios ----------
async function get(url) {
  const r = await fetch(url, { headers: UA, signal: AbortSignal.timeout(4000) });
  if (!r.ok) throw new Error(`${r.status} ${new URL(url).host}`);
  return r;
}
// Precio de contado, como en FxPro: tres fuentes en orden.
async function spot(p) {
  if (APROX.includes(p)) return null;
  const sources = [
    ["swissquote", async () => {
      const q = (await (await get(`https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/${from6(p)}`)).json())[0].spreadProfilePrices.at(-1);
      return (q.bid + q.ask) / 2;
    }],
    ["gold-api", async () => (gold(p) ? (await (await get("https://api.gold-api.com/price/XAU")).json()).price : null)],
    ["stooq", async () => parseFloat((await (await get(`https://stooq.com/q/l/?s=${p.toLowerCase()}&f=sd2t2ohlc&h&e=csv`)).text()).trim().split("\n")[1].split(",")[6])],
  ];
  for (const [name, f] of sources) {
    try { const v = Number(await f()); if (v > 0) return v; } catch (e) { console.log(name, e.message); }
  }
  return null;
}
// Futuro − contado del oro: lo mide scan.py cada 5 minutos (data/oro.json); si falta, se calcula aquí.
async function goldOffset() {
  try {
    const d = await (await get(`${RAW}oro.json?x=${Date.now()}`)).json();
    if (Number.isFinite(d.off) && Date.now() - Date.parse(d.t) < 5 * 864e5) return d.off;
  } catch (e) { console.log("oro.json", e.message); }
  const [f, s] = await Promise.all([yahoo("XAUUSD", "1m", "1d"), spot("XAUUSD")]);
  return f?.last && s ? f.last - s : null;
}
async function yahoo(p, interval, range) {
  try {
    const sym = YF[p] || `${p}=X`;
    const j = await (await get(`https://query1.finance.yahoo.com/v8/finance/chart/${sym}?interval=${interval}&range=${range}`)).json();
    const res = j.chart.result[0];
    return { last: res.meta.regularMarketPrice || null, q: res.indicators.quote[0] };
  } catch (e) { console.log("yahoo", e.message); return null; }
}
async function priceNow(p) {
  const s = await spot(p);
  if (s) return s;
  const y = (await yahoo(p, "1m", "1d"))?.last || null;
  if (!y || !gold(p)) return y;
  const off = await goldOffset();
  return off === null ? null : y - off;
}
async function atr1h(p) {
  const y = await yahoo(p, "1h", "5d");
  if (!y) return null;
  const tr = y.q.high.map((h, i) => (h != null && y.q.low[i] != null ? h - y.q.low[i] : null)).filter((x) => x != null).slice(-14);
  const m = tr.reduce((a, b) => a + b, 0) / tr.length;
  return m > 0 ? m : null;
}

// ---------- datos de la operación ----------
const unb64 = (s) => Uint8Array.from(atob(s.trim()), (c) => c.charCodeAt(0));
// Señales completas: vienen cifradas en data/privado.enc (ver fx/privado.py)
async function signals(env, name) {
  await table(env);
  const llave = (await env.DB.prepare("SELECT v FROM conf WHERE k = 'llave'").all()).results[0]?.v;
  if (!llave) return (await get(`${RAW}${name}?x=${Date.now()}`)).json();
  const raw = unb64(await (await get(`${RAW}privado.enc?x=${Date.now()}`)).text());
  const k = await crypto.subtle.importKey("raw", unb64(llave), "AES-GCM", false, ["decrypt"]);
  const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: raw.slice(0, 12) }, k, raw.slice(12));
  return JSON.parse(new TextDecoder().decode(plain))[name] || [];
}
async function info(env, src, p, key) {
  if (src === "N") {
    const [d, dist] = key.split(":");
    return { dir: Number(d), dist: Number(dist) };
  }
  if (src === "P") { // en prueba: SL y TP son distancias desde la entrada del usuario
    const s = (await signals(env, "observacion.json")).find((x) => x.clave === key);
    return s ? { dir: Number(s.side), dist: s.dist, m: s.m } : null;
  }
  const list = await signals(env, src === "S" ? "alerts.json" : "setups_log.json");
  const a = list.reverse().find((x) => x.pair.replace("/", "") === p &&
    (src === "S" ? x.time.slice(0, 13) : String(x.vela).slice(0, 16)) === key);
  if (!a) return null;
  let off = 0;
  if (gold(p)) { // las alertas del oro salen del futuro; se pasan a contado
    off = await goldOffset();
    if (off === null) return null;
  }
  return { dir: Number(src === "S" ? a.signal : a.side), sl: a.sl - off, tp: a.tp - off };
}
const levels = (i, e) => (i.dist ? [e - i.dir * i.dist, e + i.dir * (i.m || 1.5) * i.dist] : [i.sl, i.tp]);
const head = (who, p, i, lot, e) => {
  const [sl, tp] = levels(i, e);
  return `👤 ${who} · ${name(p)} · ${side(i.dir)} · ${lot}\nEntrada ${fmt(p, e)} · SL ${fmt(p, sl)} · TP ${fmt(p, tp)}\n\n`;
};
const ASK = "¿Tu entrada o tu lote fueron distintos? Toca ✏️ y escríbelo exacto.\nCuando todo esté bien, toca ✅ Correcto.";
const askFor = (p, falta) => (falta ? "⚠️ Ese precio es aproximado. Toca ✏️ y escribe tu entrada exacta de FxPro para continuar." : ASK);
const LOTS_NAS = LOTS.map((l) => (Number(l) * 10).toFixed(2)); // Nasdaq: 0.01 lotes son centavos
const lotRows = (base, L = base.includes("|NASUSD|") ? LOTS_NAS : LOTS) => [...[L.slice(0, 5), L.slice(5)].map((r) => r.map((l) => [l, `${base}|${l}`])),
  [["✏️ Escribir otro lote", base.replace("g|l|", "g|k|")]]];
const LOT_STEP = { l1: -1, l2: 1, l3: 10 }; // en centésimas de lote
const newLot = (lot, k) => (Math.min(9999, Math.max(1, Math.round(Number(lot) * 100) + LOT_STEP[k])) / 100).toFixed(2);
function confirmRows(src, p, key, uid, lot, e, falta = false) {
  // con precio aproximado, la entrada ya escrita por el usuario se marca con un decimal extra (ver "falta" en typedPrice)
  const base = `${src}|${p}|${key}|${uid}|${lot}|${e.toFixed(dec(p) + (APROX.includes(p) && !falta ? 1 : 0))}`;
  return [
    [["✏️ Escribir mi entrada exacta", `g|w|${base}`]],
    [["✏️ Escribir mi lote exacto", `g|k|${base}`]],
    ...(falta ? [] : [[["✅ Correcto", `g|c|${base}`]]]),
  ];
}

// ---------- cola para scan.py ----------
async function table(env) {
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS cola (seq INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER UNIQUE, t INTEGER, body TEXT)").run();
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS pend (mid INTEGER PRIMARY KEY, uid TEXT, t INTEGER, card INTEGER, base TEXT)").run();
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS conf (k TEXT PRIMARY KEY, v TEXT)").run();
}
async function derive(token) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`botones-fx|${token}`));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function queue(env, upd) {
  await table(env);
  await env.DB.prepare("INSERT OR IGNORE INTO cola (uid, t, body) VALUES (?, ?, ?)")
    .bind(upd.update_id, Date.now(), JSON.stringify(upd)).run();
}

// Devuelve true si quedó resuelto aquí; false si debe ir a la cola.
async function button(env, cq) {
  const uid = String(cq.from.id), who = cq.from.first_name || "?", mid = cq.message.message_id;
  const parts = cq.data.split("|"), act = parts[1];
  const later = () => answer(env, cq.id, "Recibido ✅ Se aplica en unos 5 minutos.");
  if (parts[0] !== "g" || !["e", "n", "s", "l", "a", "c", "w", "k"].includes(act)) { await later(); return false; }

  if (act === "e") {
    const [, , src, p, key] = parts;
    await answer(env, cq.id, "Elige tu lote");
    await send(env, `👤 ${who} · ${name(p)}\n¿Con qué lote entraste?`,
      lotRows(`g|l|${src}|${p}|${key}|${uid}`), mid);
    return true;
  }
  const owner = act === "n" || act === "s" ? parts[2] : parts[5];
  if (owner !== uid) { await answer(env, cq.id, "Esta operación es de otra persona."); return true; }

  if (act === "n") {
    const p = parts[3];
    await answer(env, cq.id);
    await edit(env, mid, `👤 ${who} · ${name(p)}\n¿Compra o venta?`,
      [[["🟢 Compra", `g|s|${uid}|${p}|1`], ["🔴 Venta", `g|s|${uid}|${p}|-1`]]]);
    return true;
  }
  if (act === "s") {
    const [, , , p, d] = parts;
    const dist = await atr1h(p);
    if (!dist) { await later(); return false; }
    const key = `${d}:${dist.toFixed(dec(p))}`;
    await answer(env, cq.id);
    await edit(env, mid, `👤 ${who} · ${name(p)} · ${side(Number(d))}\n¿Con qué lote entraste?`,
      lotRows(`g|l|N|${p}|${key}|${uid}`));
    return true;
  }
  let [, , src, p, key, , lot] = parts;
  if (act === "w" || act === "k") { // pide el precio como respuesta a un mensaje: así llega aunque el bot tenga privacidad de grupo
    const esLote = act === "k";
    await answer(env, cq.id, esLote ? "Escribe tu lote" : "Escribe tu precio");
    const ej = esLote ? lot || "0.25" : fmt(p, Number(parts[7])).replace(/,/g, "");
    const r = await tg(env, "sendMessage", { chat_id: env.CHAT_ID, parse_mode: "HTML",
      text: `✏️ <a href="tg://user?id=${uid}">${who.replace(/[<>&]/g, "")}</a>, escribe ${esLote ? "tu lote" : "tu precio de entrada"} en ${name(p)}.\nEjemplo: ${ej}`,
      reply_parameters: { message_id: mid, allow_sending_without_reply: true },
      reply_markup: { force_reply: true, selective: true, input_field_placeholder: ej } });
    if (!r.ok) throw new Error("no se pudo pedir el precio");
    await env.DB.prepare("DELETE FROM pend WHERE card = ? OR t < ?").bind(mid, Date.now() - 864e5).run();
    await env.DB.prepare("INSERT OR REPLACE INTO pend (mid, uid, t, card, base) VALUES (?, ?, ?, ?, ?)")
      .bind(r.result.message_id, uid, Date.now(), mid, (esLote ? "LOTE~" : "") + parts.slice(2).join("|")).run();
    return true;
  }
  const i = await info(env, src, p, key);
  let e = act === "l" ? await priceNow(p) : Number(parts[7]);
  if (!i || !e) { await later(); return false; }
  if (act === "a") {
    const [big, small] = steps(p);
    if (parts[8] in LOT_STEP) lot = newLot(lot, parts[8]);
    else e += { m2: -big, m1: -small, p1: small, p2: big }[parts[8]];
  }
  if (act !== "c") {
    await answer(env, cq.id);
    const falta = act === "l" && APROX.includes(p); // no deja confirmar con el precio del futuro
    await edit(env, mid, head(who, p, i, lot, e) + askFor(p, falta),
      confirmRows(src, p, key, uid, lot, e, falta));
    return true;
  }
  const [sl, tp] = levels(i, e);
  if ((sl - e) * i.dir >= 0 || (tp - e) * i.dir <= 0) {
    await answer(env, cq.id, "El SL o el TP quedan del lado equivocado de tu entrada. Ajústala.");
    return true;
  }
  await queue(env, cq._upd); // primero se guarda; después se avisa
  await answer(env, cq.id, "Recibida ✅");
  await edit(env, mid, head(who, p, i, lot, e) + `✅ Recibida. Tu tarjeta de gestión aparece aquí en unos ${APROX.includes(p) ? 20 : 5} minutos.`);
  return true;
}

// Lee "1.10193", "1,10193", "173.351", "4,310.55"… y se queda con la lectura cercana al precio de referencia.
function readPrice(text, ref) {
  const s = text.replace(/[\s$]/g, "");
  if (!/^\d[\d.,]*$/.test(s)) return null;
  return [s.replace(/,/g, ""), s.replace(/\./g, "").replace(",", "."), s.replace(",", ".")]
    .map(Number).find((x) => x > 0 && Math.abs(x / ref - 1) < 0.05) || null;
}
// "1", "1.0", "0,25"… → "1.00", "0.25". De 0.01 a 99.99, en pasos de 0.01.
function readLot(text) {
  const s = text.replace(/\s|lotes?/gi, "").replace(",", ".");
  if (!/^\d{0,2}(\.\d{1,2}0*)?$/.test(s) || !s) return null;
  return Number(s) >= 0.01 ? Number(s).toFixed(2) : null;
}
// Precio de entrada o lote escrito por el usuario. true si era eso y ya quedó resuelto.
async function typedPrice(env, msg) {
  const uid = String(msg.from.id), re = msg.reply_to_message?.message_id;
  const q = re ? env.DB.prepare("SELECT * FROM pend WHERE mid = ?").bind(re)
    : env.DB.prepare("SELECT * FROM pend WHERE uid = ? AND t > ? ORDER BY t DESC LIMIT 1").bind(uid, Date.now() - 6e5);
  const w = (await q.all()).results[0];
  if (!w || (!re && !/^[\d.,\s$]+$/.test(msg.text))) return false;
  if (w.uid !== uid) return true; // es de otra persona
  const esLote = w.base.startsWith("LOTE~");
  let [src, p, key, , lot, old] = w.base.replace("LOTE~", "").split("|");
  let e;
  if (esLote) {
    lot = readLot(msg.text);
    if (!lot) {
      await send(env, "No entendí ese lote. Escríbelo solo con números, de 0.01 a 99.99, por ejemplo 1.00. Vuelve a tocar ✏️ para intentarlo.", [], msg.message_id);
      return true;
    }
    e = Number(old) || await priceNow(p); // sin precio aún: viene del primer menú de lotes
    if (!e) {
      await send(env, "No pude leer el precio en este momento. Intenta de nuevo en un minuto.", [], msg.message_id);
      return true;
    }
  } else {
    e = readPrice(msg.text, Number(old));
    if (!e) {
      await send(env, `No entendí ese precio para ${name(p)}. Escríbelo solo con números, por ejemplo ${old}. Vuelve a tocar ✏️ para intentarlo.`, [], msg.message_id);
      return true;
    }
  }
  const i = await info(env, src, p, key);
  if (!i) {
    await send(env, "No pude leer esa alerta. Intenta de nuevo en unos minutos.", [], msg.message_id);
    return true;
  }
  const [sl, tp] = levels(i, e);
  const falta = esLote && APROX.includes(p) && !((old || "").split(".")[1]?.length > dec(p));
  const mal = (sl - e) * i.dir >= 0 || (tp - e) * i.dir <= 0;
  const r = await edit(env, w.card, head(msg.from.first_name || "?", p, i, lot, e) +
    (mal ? "⚠️ Con esa entrada, el SL o el TP de la alerta quedan del lado equivocado. Revisa el precio." : askFor(p, falta)),
    confirmRows(src, p, key, uid, lot, e, falta));
  if (!r.ok && !/not modified/.test(r.description || "")) return true;
  await env.DB.prepare("DELETE FROM pend WHERE mid = ?").bind(w.mid).run();
  await tg(env, "deleteMessage", { chat_id: env.CHAT_ID, message_id: w.mid }); // limpia la pregunta
  await send(env, `✅ ${esLote ? `Lote ${lot}` : `Entrada ${fmt(p, e)}`}. ${falta ? "Ahora toca ✏️ Escribir mi entrada exacta" : "Ahora toca ✅ Correcto en tu tarjeta"}.`, [], w.card);
  return true;
}

// "/conectar" escrito en un canal: solo se acepta si su dueño es también el dueño del grupo.
async function connectChannel(env, post) {
  if (!/^\/conectar(@\w+)?$/i.test((post.text || "").trim())) return;
  const canal = post.chat.id;
  const admins = await tg(env, "getChatAdministrators", { chat_id: env.CHAT_ID });
  const owner = (admins.result || []).find((a) => a.status === "creator")?.user?.id;
  const m = owner ? await tg(env, "getChatMember", { chat_id: canal, user_id: owner }) : null;
  const ok = m?.result?.status === "creator";
  if (ok) await env.DB.prepare("INSERT INTO conf (k, v) VALUES ('canal', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(String(canal)).run();
  await tg(env, "sendMessage", { chat_id: canal, text: ok
    ? "✅ Canal conectado. Aquí llegarán las señales y sus resultados."
    : "No pude conectar este canal: su dueño debe ser el mismo del grupo de alertas." });
}

async function process(env, upd) {
  if (upd.channel_post) return connectChannel(env, upd.channel_post);
  const cq = upd.callback_query, msg = upd.message;
  if (cq) {
    if (String(cq.message?.chat?.id) !== String(env.CHAT_ID)) return;
    let done = false;
    try { done = await button(env, { ...cq, _upd: upd }); } catch (e) { console.log("botón", cq.data, e.message); }
    if (!done) await queue(env, upd);
    return;
  }
  if (!msg?.text || String(msg.chat.id) !== String(env.CHAT_ID)) return;
  if (/^(\/nueva(@\w+)?|nueva|➕.*)$/i.test(msg.text.trim())) {
    const uid = msg.from.id, rows = [];
    for (let k = 0; k < PAIRS.length; k += 3) rows.push(PAIRS.slice(k, k + 3).map((p) => [from6(p), `g|n|${uid}|${p}`]));
    const r = await send(env, `👤 ${msg.from.first_name || "?"}\n➕ Nueva operación: ¿qué par?`, rows, msg.message_id);
    if (r.ok) return;
  }
  try { if (await typedPrice(env, msg)) return; } catch (e) { console.log("precio", e.message); }
  await queue(env, upd);
}

export default {
  async fetch(request, bindings) {
    const url = new URL(request.url);
    const token = (bindings.BOT_TOKEN || "").trim();
    const env = { DB: bindings.DB, BOT_TOKEN: token, KEY: token ? await derive(token) : "" };
    if (url.pathname === "/telegram" && request.method === "POST") {
      if (!env.KEY || request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.KEY) return new Response("no", { status: 403 });
      await table(env);
      env.CHAT_ID = (await env.DB.prepare("SELECT v FROM conf WHERE k = 'chat'").all()).results[0]?.v;
      if (!env.CHAT_ID) return new Response("falta el grupo", { status: 503 }); // Telegram reintenta
      await process(env, await request.json()); // si falla la cola responde 500 y Telegram reintenta
      return new Response("ok");
    }
    if (url.pathname === "/llave" && request.method === "POST") {
      if (!env.KEY || request.headers.get("Authorization") !== `Bearer ${env.KEY}`) return new Response("no", { status: 403 });
      const { llave } = await request.json();
      if (!/^[A-Za-z0-9+/]{43}=$/.test(llave || "")) return new Response("llave inválida", { status: 400 });
      await table(env);
      await env.DB.prepare("INSERT OR IGNORE INTO conf (k, v) VALUES ('llave', ?)").bind(llave).run();
      const { results } = await env.DB.prepare("SELECT v FROM conf WHERE k = 'llave'").all();
      return Response.json({ llave: results[0].v });
    }
    if (url.pathname === "/canal") {
      if (!env.KEY || request.headers.get("Authorization") !== `Bearer ${env.KEY}`) return new Response("no", { status: 403 });
      await table(env);
      const { results } = await env.DB.prepare("SELECT v FROM conf WHERE k = 'canal'").all();
      return Response.json({ canal: results[0]?.v || null });
    }
    if (url.pathname === "/updates") {
      if (!env.KEY || request.headers.get("Authorization") !== `Bearer ${env.KEY}`) return new Response("no", { status: 403 });
      await table(env);
      const chat = request.headers.get("X-Chat-Id");
      if (chat) await env.DB.prepare("INSERT INTO conf (k, v) VALUES ('chat', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(chat).run();
      await env.DB.prepare("DELETE FROM cola WHERE t < ?").bind(Date.now() - 7 * 864e5).run();
      const { results } = await env.DB.prepare("SELECT seq, body FROM cola WHERE seq > ? ORDER BY seq LIMIT 100")
        .bind(Number(url.searchParams.get("after")) || 0).all();
      return Response.json({ ok: true, result: results.map((r) => ({ seq: r.seq, update: JSON.parse(r.body) })) });
    }
    return new Response("Bot de alertas: activo");
  },
};
