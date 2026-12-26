// RELAIS YouTube → Facebook + Instagram (chaîne FR « Le Journal du NON »)
// YouTube prévient ce petit service gratuit (Cloudflare) à CHAQUE vidéo publique de la chaîne : direct, Short, Première,
// podcast, commentaire, upload à la main… Il ne publie rien lui-même : il lance le workflow « Réseaux sociaux » du dépôt
// liveYOUTUBE-AUTO, qui vérifie la vidéo et publie sur Facebook + Instagram. Aucune donnée personnelle n'est stockée.
//
//   GET  /websub   → YouTube vérifie l'abonnement (hub.challenge)
//   POST /websub   → nouvelle vidéo / vidéo mise à jour (signature HMAC vérifiée) → repository_dispatch « reseaux-sociaux »
//   tâche quotidienne (Cloudflare, pas GitHub) → renouvelle l'abonnement YouTube (il expire tout seul après ~9 jours)
const HUB = "https://pubsubhubbub.appspot.com/subscribe";

const topic = (env) => `https://www.youtube.com/xml/feeds/videos.xml?channel_id=${env.CHANNEL_ID}`;

async function abonner(env, origin) {
  const body = new URLSearchParams({
    "hub.callback": `${origin}/websub`, "hub.topic": topic(env), "hub.mode": "subscribe",
    "hub.verify": "async", "hub.secret": env.WEBSUB_SECRET, "hub.lease_seconds": "828000",
  });
  const r = await fetch(HUB, { method: "POST", body });
  return r.status;
}

async function signatureOk(env, req, raw) {
  const sig = (req.headers.get("X-Hub-Signature") || "").replace(/^sha1=/, "");
  if (!sig) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(env.WEBSUB_SECRET), { name: "HMAC", hash: "SHA-1" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, raw));
  const hex = [...mac].map((b) => b.toString(16).padStart(2, "0")).join("");
  return hex.length === sig.length && hex === sig.toLowerCase();
}

async function lancer(env, ids) {
  for (const id of ids) {
    await fetch(`https://api.github.com/repos/${env.REPO}/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "relais-reseaux",
                 "Content-Type": "application/json" },
      body: JSON.stringify({ event_type: "reseaux-sociaux", client_payload: { video_id: id } }),
    });
  }
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (url.pathname !== "/websub") return new Response("Relais Le Journal du NON : OK\n");
    if (req.method === "GET") {
      const ch = url.searchParams.get("hub.challenge");
      const t = url.searchParams.get("hub.topic") || "";
      if (ch && t.includes(env.CHANNEL_ID)) return new Response(ch);
      return new Response("non", { status: 404 });
    }
    if (req.method === "POST") {
      const raw = await req.arrayBuffer();
      if (!(await signatureOk(env, req, raw))) return new Response("signature", { status: 202 });   // 2xx : YouTube ne réessaie pas
      const xml = new TextDecoder().decode(raw);
      if (!xml.includes(env.CHANNEL_ID)) return new Response("autre chaîne", { status: 202 });
      const ids = [...new Set([...xml.matchAll(/<yt:videoId>([\w-]{11})<\/yt:videoId>/g)].map((m) => m[1]))].slice(0, 5);
      ctx.waitUntil(lancer(env, ids));
      ctx.waitUntil(abonner(env, url.origin));     // chaque vidéo renouvelle aussi l'abonnement
      return new Response("ok");
    }
    return new Response("", { status: 405 });
  },
  async scheduled(_e, env, ctx) {
    if (env.ORIGIN) ctx.waitUntil(abonner(env, env.ORIGIN));
  },
};
