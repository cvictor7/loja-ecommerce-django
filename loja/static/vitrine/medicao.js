/* Loja Demo · medição (Pixel do Meta + Google Analytics 4) com aviso de cookies.
   Nada de medição carrega antes de a visitante aceitar (LGPD).
   Uso: LOJA_MEDIR.iniciar({metaPixel, ga4, privacidade}); LOJA_MEDIR.evento("AddToCart", {...}). */
(function () {
  "use strict";
  var CHAVE = "lojademo-cookies", ORIGEM = "lojademo-origem", cfg = {}, ligado = false, fila = [];

  function guardar(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function ler(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }

  /* ---------- origem da visita (vai junto no pedido) ---------- */
  function lerOrigem() {
    var q = new URLSearchParams(location.search), o = null;
    if (q.get("utm_source")) o = { source: q.get("utm_source"), medium: q.get("utm_medium") || "", campaign: q.get("utm_campaign") || "" };
    else if (q.get("fbclid")) o = { source: "facebook", medium: "anuncio", campaign: "" };
    else if (q.get("gclid")) o = { source: "google", medium: "anuncio", campaign: "" };
    else if (/instagram\.com/.test(document.referrer)) o = { source: "instagram", medium: "link", campaign: "" };
    else if (/facebook\.com|fb\.com/.test(document.referrer)) o = { source: "facebook", medium: "link", campaign: "" };
    else if (/google\./.test(document.referrer)) o = { source: "google", medium: "busca", campaign: "" };
    else if (/whatsapp|wa\.me/.test(document.referrer)) o = { source: "whatsapp", medium: "link", campaign: "" };
    if (o) { o.em = Date.now(); guardar(ORIGEM, o); }
  }
  function origem() {
    var o = ler(ORIGEM);
    if (!o || Date.now() - o.em > 30 * 864e5) return null; // vale por 30 dias
    return { source: o.source, medium: o.medium, campaign: o.campaign };
  }

  /* ---------- scripts oficiais ---------- */
  function carregarPixel(id) {
    /* eslint-disable */
    !function (f, b, e, v, n, t, s) { if (f.fbq) return; n = f.fbq = function () { n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments); };
      if (!f._fbq) f._fbq = n; n.push = n; n.loaded = !0; n.version = "2.0"; n.queue = []; t = b.createElement(e); t.async = !0;
      t.src = v; s = b.getElementsByTagName(e)[0]; s.parentNode.insertBefore(t, s); }(window, document, "script", "https://connect.facebook.net/en_US/fbevents.js");
    /* eslint-enable */
    window.fbq("init", id);
  }
  function carregarGa4(id) {
    var s = document.createElement("script"); s.async = true; s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id);
    document.head.appendChild(s);
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", id, { send_page_view: false, anonymize_ip: true });
  }
  function ligar() {
    if (ligado) return; ligado = true;
    if (cfg.metaPixel) carregarPixel(cfg.metaPixel);
    if (cfg.ga4) carregarGa4(cfg.ga4);
    fila.splice(0).forEach(function (e) { enviar(e[0], e[1]); });
  }

  /* ---------- eventos: nomes do Meta, traduzidos para o GA4 ---------- */
  var GA = { PageView: "page_view", ViewContent: "view_item", AddToCart: "add_to_cart", InitiateCheckout: "begin_checkout", Purchase: "purchase", Lead: "generate_lead" };
  function enviar(nome, d) {
    d = d || {};
    if (window.fbq && cfg.metaPixel) {
      if (nome === "PageView") window.fbq("track", "PageView");
      else window.fbq("track", nome, { content_ids: d.ids || [], content_type: "product", value: d.valor || 0, currency: "BRL", num_items: d.qtd || undefined }, d.idEvento ? { eventID: d.idEvento } : undefined);
    }
    if (window.gtag && cfg.ga4) {
      if (nome === "PageView") window.gtag("event", "page_view", { page_location: location.href, page_title: document.title });
      else window.gtag("event", GA[nome] || nome, { currency: "BRL", value: d.valor || 0, transaction_id: d.idEvento,
        items: (d.ids || []).map(function (id) { return { item_id: id }; }) });
    }
  }
  function evento(nome, d) {
    if (!cfg.metaPixel && !cfg.ga4) return;
    if (!ligado) { if (fila.length < 20) fila.push([nome, d]); return; }
    enviar(nome, d);
  }

  /* ---------- aviso de cookies ---------- */
  function aviso() {
    var div = document.createElement("div");
    div.className = "cookies"; div.setAttribute("role", "dialog"); div.setAttribute("aria-label", "Aviso de cookies");
    div.innerHTML = "<p>Usamos cookies para medir visitas e melhorar nossos anúncios." +
      (cfg.privacidade ? ' <a href="/privacidade">Saiba mais</a>.' : "") + "</p>" +
      '<div><button class="bt bt-linha" data-c="nao">Só os necessários</button><button class="bt bt-cheio" data-c="sim">Aceitar</button></div>';
    div.addEventListener("click", function (e) {
      var b = e.target.closest("[data-c]"); if (!b) return;
      var sim = b.getAttribute("data-c") === "sim";
      guardar(CHAVE, { aceitou: sim, em: Date.now() });
      div.remove();
      if (sim) ligar(); else fila.length = 0;
    });
    document.body.appendChild(div);
  }

  function iniciar(c) {
    cfg = c || {};
    lerOrigem();
    if (!cfg.metaPixel && !cfg.ga4) return;
    var d = ler(CHAVE);
    if (d && d.aceitou) ligar();
    else if (!d || Date.now() - d.em > 180 * 864e5) aviso(); // pergunta de novo após 6 meses
  }

  window.LOJA_MEDIR = { iniciar: iniciar, evento: evento, origem: origem };
})();
