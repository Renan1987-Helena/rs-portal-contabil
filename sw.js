/* RS Portal Contábil: service worker do app.
   Sempre tenta a internet primeiro, para o site e as notícias nunca ficarem desatualizados.
   Sem conexão, abre a última versão guardada. */
const VERSAO = "rs-portal-v2";
const BASICO = ["./", "./index.html", "./manifest.webmanifest", "./icons/icon-192.png", "./icons/icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(VERSAO).then(c => c.addAll(BASICO)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k !== VERSAO).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return; // APIs de CNPJ, fontes e WhatsApp seguem direto
  e.respondWith(
    // "no-cache" obriga o navegador a confirmar com o servidor se há versão nova (sem esperar os 10 min do GitHub Pages)
    (req.mode === "navigate" || url.pathname.endsWith(".json") || url.pathname.endsWith(".html") || url.pathname === "/" ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req)).then(resp => {
      if (resp.ok) {
        const copia = resp.clone();
        caches.open(VERSAO).then(c => c.put(req.mode === "navigate" ? "./index.html" : req, copia));
      }
      return resp;
    }).catch(() =>
      caches.match(req.mode === "navigate" ? "./index.html" : req, { ignoreSearch: true })
    )
  );
});
