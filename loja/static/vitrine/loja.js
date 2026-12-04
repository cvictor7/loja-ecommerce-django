/* Loja Demo · vitrine
   Mesmo visual do protótipo v2, agora com dados do banco:
   peças, tamanhos e estoque vêm do servidor; frete e pedido vão para a API. */
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("dados-loja").textContent);
  var C = D.config, P = D.produtos, LOOK = D.look;
  var M = window.LOJA_MEDIR || { iniciar: function () {}, evento: function () {}, origem: function () { return null; } };
  M.iniciar({ metaPixel: C.metaPixel, ga4: C.ga4, privacidade: C.temPrivacidade });
  var app = document.getElementById("app");
  var CATS = {};
  D.categorias.forEach(function (c) { CATS[c.slug] = c.nome; });

  /* ---------- utilidades ---------- */
  function $(s, r) { return (r || document).querySelector(s); }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function reais(v) { return "R$ " + Number(v).toFixed(2).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, "."); }
  function prod(id) { for (var i = 0; i < P.length; i++) if (P[i].id === id) return P[i]; return null; }
  function porSku(sku) {
    for (var i = 0; i < P.length; i++) for (var j = 0; j < P[i].vars.length; j++) if (P[i].vars[j].sku === sku) return { p: P[i], v: P[i].vars[j] };
    return null;
  }
  function wa(texto) { return "https://wa.me/" + C.whatsapp + "?text=" + encodeURIComponent(texto); }
  function parcela(v) { return C.parcelas ? "ou " + C.parcelas + "x de " + reais(v / C.parcelas) + " sem juros" : ""; }
  function consulta(p) { return p.preco == null; }
  function precoHtml(p, grande) {
    if (consulta(p)) return '<p class="preco' + (grande ? " preco-g" : "") + ' consulta">sob consulta</p>';
    return '<p class="preco' + (grande ? " preco-g" : "") + '">' + (p.de ? '<s class="de">' + reais(p.de) + "</s> " : "") + reais(p.preco) + "</p>" +
      (C.parcelas ? '<p class="parc">' + parcela(p.preco) + "</p>" : "");
  }
  function unica(p) { return p.vars.length === 1; }
  function nomeVar(v) { return v.nome === "Único" ? "" : v.nome.toLowerCase(); }
  function rotuloVar(p) { return p.cat === "aneis" ? "Aro" : "Tamanho"; }
  function msgProduto(p, v) {
    if (consulta(p)) return "Oi! Vi no site da Loja Demo: " + p.nome + (v && nomeVar(v) ? " (" + nomeVar(v) + ")" : "") + ". Qual o valor e quais tamanhos têm?";
    return "Oi! Vi no site da Loja Demo: " + p.nome + (v && nomeVar(v) ? " (" + nomeVar(v) + ")" : "") + ", " + reais(v ? v.preco : p.preco) + ". " +
      (p.disp ? "Ainda tem disponível?" : "Vai chegar de novo?");
  }
  function aberto() {
    try {
      var f = new Intl.DateTimeFormat("en-US", { timeZone: C.fuso, weekday: "short", hour: "numeric", hour12: false }).formatToParts(new Date());
      var d = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 }[f.filter(function (x) { return x.type === "weekday"; })[0].value];
      var h = parseInt(f.filter(function (x) { return x.type === "hour"; })[0].value, 10) % 24;
      return C.atendimento.dias.indexOf(d) > -1 && h >= C.atendimento.abre && h < C.atendimento.fecha;
    } catch (e) { return null; }
  }
  function statusTexto() {
    var a = aberto(), base = "Atendimento no WhatsApp: " + C.atendimento.texto + ".";
    if (a === null) return base;
    return base + (a ? " Estamos respondendo agora." : " Agora estamos fora do horário; respondemos no próximo dia útil.");
  }
  function cookie(nome) {
    var m = document.cookie.match("(?:^|; )" + nome + "=([^;]*)");
    return m ? decodeURIComponent(m[1]) : "";
  }
  function soDigitos(t) { return String(t || "").replace(/\D/g, ""); }
  function cepFmt(c) { c = soDigitos(c); return c.length > 5 ? c.slice(0, 5) + "-" + c.slice(5, 8) : c; }

  /* ---------- sacola ----------
     Cada item é um SKU (peça + tamanho). Frete guarda a última cotação. */
  var CHAVE = "lojademo-sacola-v1";
  var sacola = { itens: [], presente: false, cartao: "", cep: "", frete: null, entrega: "", endereco: {}, cliente: {} };
  try { var g = JSON.parse(localStorage.getItem(CHAVE)); if (g && g.itens) sacola = Object.assign(sacola, g); } catch (e) {}
  // O que vem do navegador não é confiável: só SKU que existe e quantidade inteira de 1 a 10.
  sacola.itens = (Array.isArray(sacola.itens) ? sacola.itens : []).filter(function (i) {
    if (!i || typeof i.sku !== "string") return false;
    var r = porSku(i.sku); if (!r || consulta(r.p)) return false;
    i.q = Math.min(r.v.max != null ? Math.max(1, r.v.max) : 10, Math.max(1, parseInt(i.q, 10) || 1));
    return true;
  });
  function salvar() {
    try { localStorage.setItem(CHAVE, JSON.stringify(sacola)); } catch (e) {}
    var n = sacola.itens.reduce(function (s, i) { return s + i.q; }, 0), c = $("#contaSacola");
    c.textContent = n; c.hidden = n === 0;
  }
  function mudouSacola() { sacola.frete = null; sacola.entrega = ""; if (sacola.cupom) sacola.cupom.conferir = true; salvar(); }
  function maximo(sku) { var r = porSku(sku); return r && r.v.max != null ? r.v.max : 10; }
  // Devolve false quando já está no limite do estoque, para a tela avisar.
  function adicionar(sku) {
    var it = sacola.itens.filter(function (i) { return i.sku === sku; })[0];
    if (it && it.q >= maximo(sku)) return false;
    if (it) it.q++; else sacola.itens.push({ sku: sku, q: 1 });
    mudouSacola();
    return true;
  }
  function subtotal() { return sacola.itens.reduce(function (s, i) { return s + porSku(i.sku).v.preco * i.q; }, 0); }
  function opcaoEntrega() {
    if (!sacola.frete || !sacola.entrega) return null;
    return sacola.frete.opcoes.filter(function (o) { return o.codigo === sacola.entrega; })[0] || null;
  }
  function valorPresente() { return sacola.presente && C.presente && C.presentePreco != null ? C.presentePreco : 0; }
  function valorFrete() { var o = opcaoEntrega(); return o && o.preco != null ? Number(o.preco) : 0; }
  function desconto() {
    var c = sacola.cupom; if (!c) return 0;
    if (c.tipo === "frete") return valorFrete();
    if (c.tipo === "percentual") return Math.round(subtotal() * Number(c.valor)) / 100;
    return Math.min(Number(c.valor), subtotal());
  }
  function total() { return subtotal() + valorPresente() + valorFrete() - desconto(); }

  /* ---------- aviso e folha (painel que sobe) ---------- */
  var tAviso;
  function aviso(t) { var a = $("#aviso"); a.innerHTML = t; a.hidden = false; clearTimeout(tAviso); tAviso = setTimeout(function () { a.hidden = true; }, 3600); }
  var folha = $("#folha"), fundo = $("#folhaFundo"), focoAntes;
  function abrirFolha(titulo, html) {
    focoAntes = document.activeElement;
    $("#folhaTitulo").textContent = titulo; $("#folhaCorpo").innerHTML = html;
    folha.hidden = false; fundo.hidden = false; document.body.classList.add("travado");
    $("#fecharFolha").focus();
  }
  function fecharFolha() {
    folha.hidden = true; fundo.hidden = true; document.body.classList.remove("travado");
    if (focoAntes && focoAntes.focus) focoAntes.focus();
  }
  $("#fecharFolha").onclick = fecharFolha; fundo.onclick = fecharFolha;
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !folha.hidden) fecharFolha(); });

  /* ---------- blocos reutilizados ---------- */
  function cartao(p) {
    return '<a class="item' + (p.disp || consulta(p) ? "" : " sem-estoque") + '" href="/p/' + esc(p.id) + '"><span class="item-foto' + (p.cat === "roupas" ? " alta" : "") + '"><img src="' + p.imgs[0] + '" alt="' + esc(p.nome) + '" loading="lazy"></span>' +
      '<span class="item-nome">' + esc(p.nome) + "</span>" +
      (p.disp || consulta(p) ? "" : '<span class="esgotado">esgotado</span>') +
      '<span class="item-preco">' + (consulta(p) ? "sob consulta" : reais(p.preco)) + "</span>" +
      (C.parcelas && !consulta(p) ? '<span class="item-parc">' + C.parcelas + "x de " + reais(p.preco / C.parcelas) + "</span>" : "") + "</a>";
  }
  function blocoCombina(p) {
    var o = p && p.combina && prod(p.combina); if (!o || consulta(p) || consulta(o)) return "";
    var a = p.cat <= o.cat ? p : o, b = a === p ? o : p;
    var dupla = unica(a) && unica(b) && a.disp && b.disp;
    return '<section class="combina"><h2 class="tit">combine com</h2>' +
      '<div class="par"><a href="/p/' + a.id + '"><img src="' + a.imgs[0] + '" alt="' + esc(a.nome) + '" loading="lazy"></a><span class="mais" aria-hidden="true">+</span>' +
      '<a href="/p/' + b.id + '"><img src="' + b.imgs[0] + '" alt="' + esc(b.nome) + '" loading="lazy"></a></div>' +
      '<p class="par-nomes">' + esc(a.nome) + " + " + esc(b.nome) + "</p>" +
      '<p class="par-preco">' + reais(a.preco + b.preco) + (C.parcelas ? ' <span class="parc">' + parcela(a.preco + b.preco) + "</span>" : "") + "</p>" +
      (dupla ? '<button class="bt bt-linha" data-par="' + a.vars[0].sku + "," + b.vars[0].sku + '">Levar os dois</button>'
        : '<a class="bt bt-linha" href="/p/' + (unica(a) ? b.id : a.id) + '">Escolher o tamanho</a>') + "</section>";
  }
  function trilho(lista, alto) { return '<div class="trilho' + (alto ? " trilho-alto" : "") + '">' + lista.map(cartao).join("") + "</div>"; }
  function linksCategorias() {
    return D.categorias.map(function (c) { return '<a href="/c/' + c.slug + '">' + esc(c.nome) + "</a>"; }).join("");
  }

  /* ---------- botão voltar ----------
     Volta para a página anterior da loja; se a cliente chegou direto (link do Instagram),
     vai para a categoria da peça ou para o início. */
  var passos = 0;
  function botaoVoltar(destino, texto) {
    return '<div class="voltar-barra"><button type="button" class="voltar" data-voltar="' + destino + '" aria-label="Voltar">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg><span>' + texto + "</span></button></div>";
  }

  /* ---------- páginas ---------- */
  function paginaInicio() {
    var aneis = P.filter(function (p) { return p.cat === "aneis"; });
    var brincos = P.filter(function (p) { return p.cat === "brincos"; });
    var roupas = P.filter(function (p) { return p.cat === "roupas"; });
    var destaque = P.filter(function (p) { return p.destaque && p.combina && prod(p.combina); })[0] ||
      aneis.filter(function (p) { return p.combina && prod(p.combina); })[0];
    var dour = brincos.filter(function (p) { return p.acab === "dourado"; })[0];
    var prat = brincos.filter(function (p) { return p.acab === "prateado"; })[0];
    var pontos = LOOK.pontos.map(function (pt, i) {
      var p = prod(pt.id);
      return '<button class="ponto" style="left:' + pt.x + "%;top:" + pt.y + '%" data-ponto="' + i + '" aria-label="Ver peça: ' + esc(p.nome) + '"><span></span></button>';
    }).join("");
    var html = '<section class="capa"><div class="capa-foto"><img src="' + LOOK.img + '" alt="' + esc(LOOK.alt) + '" fetchpriority="high">' + pontos +
      (pontos ? '<p class="capa-dica">toque nos pontos para ver as peças</p>' : "") + "</div>" +
      '<div class="capa-texto"><p class="capa-bio">' + esc(C.bio) + "</p><h1>" + D.categorias.map(function (c) { return esc(c.nome); }).join(", ").replace(/, ([^,]*)$/, "<br>e $1") + "</h1>" +
      '<nav class="capa-cats" aria-label="Categorias">' + linksCategorias() + "</nav></div></section>";

    if (aneis.length) html += '<section class="faixa"><header class="faixa-topo"><h2 class="tit">anéis</h2><a class="ver" href="/c/aneis">ver todos</a></header>' + trilho(aneis) + "</section>";
    if (destaque) html += '<div class="bloco-combina">' + blocoCombina(destaque) + "</div>";
    if (brincos.length) {
      html += '<section class="faixa"><header class="faixa-topo"><h2 class="tit">brincos</h2><a class="ver" href="/c/brincos">ver os ' + brincos.length + "</a></header>";
      html += dour && prat
        ? '<div class="duo"><a class="duo-lado" href="/c/brincos?acab=dourado"><img src="' + dour.imgs[0] + '" alt="Brincos dourados" loading="lazy"><span>dourados</span></a>' +
          '<a class="duo-lado" href="/c/brincos?acab=prateado"><img src="' + prat.imgs[0] + '" alt="Brincos prateados" loading="lazy"><span>prateados</span></a></div>'
        : trilho(brincos);
      html += "</section>";
    }
    if (roupas.length) html += '<section class="faixa"><header class="faixa-topo"><h2 class="tit">roupas</h2><a class="ver" href="/c/roupas">ver todas</a></header>' + trilho(roupas, true) + "</section>";
    return html + '<section class="servico"><h2 class="tit">como comprar</h2><ol>' +
      "<li><span><strong>Escolha</strong> a peça e o tamanho. Tem guia de aro para os anéis.</span></li>" +
      "<li><span><strong>Feche o pedido</strong> aqui no site: as peças ficam separadas para você por " + C.reservaHoras + " horas.</span></li>" +
      "<li><span><strong>Pague e receba</strong>: " + (C.pagamentoOnline ? "Pix, cartão ou boleto, aqui mesmo." : "a gente confirma pelo WhatsApp.") + " Entrega em Manaus ou envio para todo o Brasil.</span></li></ol>" +
      '<p class="nota">' + esc(statusTexto()) + "</p></section>";
  }

  function paginaCategoria(cat, q) {
    if (!CATS[cat]) return paginaInicio();
    var todos = P.filter(function (p) { return p.cat === cat; });
    var acab = q.acab || "", faixa = q.faixa || "", ordem = q.ordem || "";
    var lista = todos.filter(function (p) {
      if (acab && p.acab !== acab) return false;
      if (faixa === "a" && !(p.preco < 100)) return false;
      if (faixa === "b" && !(p.preco >= 100 && p.preco <= 150)) return false;
      if (faixa === "c" && !(p.preco > 150)) return false;
      return true;
    });
    var semPreco = function (x) { return x.preco == null ? 1 : 0; };
    if (ordem === "menor") lista.sort(function (a, b) { return semPreco(a) - semPreco(b) || a.preco - b.preco; });
    if (ordem === "maior") lista.sort(function (a, b) { return semPreco(a) - semPreco(b) || b.preco - a.preco; });
    lista.sort(function (a, b) { return (b.disp || consulta(b) ? 1 : 0) - (a.disp || consulta(a) ? 1 : 0); });
    function chip(nome, chave, valor, atual) {
      var n = { acab: acab, faixa: faixa, ordem: ordem }; n[chave] = atual === valor ? "" : valor;
      var qs = Object.keys(n).filter(function (k) { return n[k]; }).map(function (k) { return k + "=" + n[k]; }).join("&");
      return '<a class="chip' + (atual === valor ? " on" : "") + '" href="/c/' + cat + (qs ? "?" + qs : "") + '" aria-pressed="' + (atual === valor) + '">' + nome + "</a>";
    }
    var acabs = todos.map(function (p) { return p.acab; }).filter(function (a, i, arr) { return a && arr.indexOf(a) === i; });
    var filtros = "";
    if (acabs.length > 1) filtros += acabs.map(function (a) { return chip(a, "acab", a, acab); }).join("") + '<span class="sep"></span>';
    if (todos.length > 3) filtros += chip("até R$ 100", "faixa", "a", faixa) + chip("R$ 100 a 150", "faixa", "b", faixa) + chip("acima de R$ 150", "faixa", "c", faixa) +
      '<span class="sep"></span>' + chip("menor preço", "ordem", "menor", ordem) + chip("maior preço", "ordem", "maior", ordem);
    var extra = cat === "aneis" ? '<button class="link" data-guia="aro">guia de tamanho de anel</button>' : "";
    return botaoVoltar("#/", "voltar") + '<section class="cat"><p class="trilha"><a href="/">início</a> / ' + esc(CATS[cat]) + '</p><h1 class="cat-tit">' + esc(CATS[cat]) + "</h1>" +
      '<p class="cat-info">' + lista.length + (lista.length === 1 ? " peça" : " peças") + (extra ? " · " + extra : "") + "</p>" +
      (filtros ? '<div class="filtros" role="group" aria-label="Filtros">' + filtros + "</div>" : "") +
      (lista.length ? '<div class="grade">' + lista.map(cartao).join("") + "</div>" : '<p class="vazio">Nenhuma peça com esse filtro. <a href="/c/' + cat + '">Limpar filtros</a></p>') + "</section>";
  }

  function paginaProduto(id) {
    var p = prod(id); if (!p) return paginaInicio();
    var fotos = p.imgs.map(function (src, i) { return '<img src="' + src + '" alt="' + esc(p.nome) + (i ? ", foto " + (i + 1) : "") + '"' + (i ? ' loading="lazy"' : "") + ">"; }).join("");
    var variacao = "";
    if (!unica(p) && !consulta(p)) {
      var largas = p.vars.some(function (v) { return v.nome.length > 3 && v.nome.indexOf("Aro") !== 0; });
      variacao = '<fieldset class="var"><legend>' + rotuloVar(p) + (p.cat === "aneis" ? ' <button type="button" class="link" data-guia="aro">guia de tamanho</button>' : "") + "</legend>" +
        '<div class="opcoes' + (largas ? " largas" : "") + '">' + p.vars.map(function (v) {
          return '<label title="' + (v.disp ? "" : "esgotado") + '"><input type="radio" name="var" value="' + esc(v.sku) + '"' + (v.disp ? "" : " disabled") + "><span>" + esc(v.nome.replace(/^Aro /, "")) + "</span></label>";
        }).join("") + "</div></fieldset>";
    }
    var comprar = consulta(p)
      ? '<a class="bt bt-cheio" id="btWa" target="_blank" rel="noopener" href="' + wa(msgProduto(p)) + '">Consultar valor no WhatsApp</a>' +
        '<p class="nota">Esta peça é vendida pelo WhatsApp: a gente confirma valor, tamanho e entrega.</p>'
      : p.disp
      ? '<button class="bt bt-cheio" id="btAdd">Adicionar à sacola</button><a class="bt bt-linha" id="btWa" target="_blank" rel="noopener" href="' + wa(msgProduto(p)) + '">Perguntar no WhatsApp</a>'
      : '<p class="esgotado">esgotado no momento</p><form class="avise" id="formAvise"><label for="aviseEmail">Quer saber quando chegar? Deixe seu e-mail.</label>' +
        '<div class="cep"><input id="aviseEmail" type="email" autocomplete="email" placeholder="seu e-mail" required><button class="bt bt-cheio" type="submit">Avise-me</button></div></form>' +
        '<a class="bt bt-linha" id="btWa" target="_blank" rel="noopener" href="' + wa(msgProduto(p)) + '">Perguntar no WhatsApp</a>';
    var outros = P.filter(function (o) { return o.cat === p.cat && o.id !== p.id && o.id !== p.combina && o.disp; }).slice(0, 6);
    var detalhes = "";
    if (p.desc || p.material) detalhes += "<details><summary>Material e cuidados</summary>" + (p.material ? "<p>" + esc(p.material) + "</p>" : "") + (p.desc ? "<p>" + esc(p.desc).replace(/\n/g, "<br>") + "</p>" : "") + "</details>";
    detalhes += "<details><summary>Entrega</summary><p>Em Manaus: entrega ou retirada. Para o resto do Brasil: Correios e transportadoras. Calcule pelo CEP na sacola.</p></details>";
    if (C.trocas) detalhes += "<details><summary>Trocas e devoluções</summary><p>Você pode desistir em até 7 dias depois de receber, e peças com defeito têm garantia. " +
      '<a href="/trocas" target="_blank" rel="noopener">Ler a política completa</a></p></details>';
    return botaoVoltar("#/c/" + p.cat, "voltar") + '<article class="prod"><div class="prod-fotos' + (p.imgs.length > 1 ? " varias" : "") + (p.cat === "roupas" ? " alta" : "") + '">' + fotos + "</div>" +
      '<div class="prod-info"><p class="trilha"><a href="/">início</a> / <a href="/c/' + p.cat + '">' + esc(CATS[p.cat]) + "</a></p>" +
      "<h1>" + esc(p.nome) + "</h1>" + precoHtml(p, true) + variacao + '<div class="prod-acoes">' + comprar + "</div>" +
      '<p class="nota">' + esc(statusTexto()) + "</p>" + detalhes + "</div></article>" + blocoCombina(p) +
      (outros.length ? '<section class="faixa"><header class="faixa-topo"><h2 class="tit">mais ' + esc(CATS[p.cat]) + '</h2><a class="ver" href="/c/' + p.cat + '">ver tudo</a></header>' + trilho(outros, p.cat === "roupas") + "</section>" : "") +
      (p.disp && !consulta(p) ? '<div class="barra-compra" id="barraCompra" hidden><span>' + reais(p.preco) + '</span><button class="bt bt-cheio" id="btAdd2">Adicionar</button></div>' : "");
  }

  function blocoEntrega() {
    var html = '<div class="sac-bloco" id="blocoEntrega"><h2 class="sub">Entrega</h2>' +
      '<form class="cep" id="formCep"><label class="so-leitor" for="cep">CEP</label><input id="cep" inputmode="numeric" autocomplete="postal-code" placeholder="seu CEP" maxlength="9" value="' + esc(cepFmt(sacola.cep)) + '">' +
      '<button class="bt bt-linha" type="submit">Calcular</button></form>';
    var f = sacola.frete;
    if (f) {
      html += '<div class="fretes" role="radiogroup" aria-label="Formas de entrega">' + f.opcoes.map(function (o) {
        var preco = o.preco == null ? "a combinar" : Number(o.preco) === 0 ? "grátis" : reais(Number(o.preco));
        return '<label class="escolha"><input type="radio" name="entrega" value="' + esc(o.codigo) + '"' + (sacola.entrega === o.codigo ? " checked" : "") + "><span><strong>" + esc(o.nome) + '</strong><span class="preco-frete">' + preco + "</span><br>" +
          esc([o.prazo, o.descricao].filter(Boolean).join(" · ")) + "</span></label>";
      }).join("") + "</div>" + f.avisos.map(function (a) { return '<p class="nota">' + esc(a) + "</p>"; }).join("");
    }
    return html + "</div>";
  }

  function paginaSacola() {
    if (!sacola.itens.length) return botaoVoltar("#/", "continuar comprando") + '<section class="sac"><h1 class="cat-tit">sacola</h1><p class="vazio">Sua sacola está vazia.</p><p>' +
      D.categorias.map(function (c) { return '<a class="bt bt-linha" href="/c/' + c.slug + '">Ver ' + esc(c.nome) + "</a>"; }).join(" ") + "</p></section>";
    var linhas = sacola.itens.map(function (i) {
      var r = porSku(i.sku), p = r.p, v = r.v;
      return '<li class="linha"><a href="/p/' + esc(p.id) + '"><img src="' + p.imgs[0] + '" alt=""></a><div><p class="linha-nome">' + esc(p.nome) + "</p>" +
        (nomeVar(v) ? '<p class="linha-var">' + esc(nomeVar(v)) + "</p>" : "") + (v.disp ? "" : '<p class="esgotado">esgotou: remova para continuar</p>') +
        '<p class="linha-preco">' + reais(v.preco * i.q) + "</p>" +
        '<div class="qtd"><button data-q="-1" data-k="' + esc(i.sku) + '" aria-label="Diminuir quantidade de ' + esc(p.nome) + '">−</button><span aria-live="polite">' + i.q + '</span><button data-q="1" data-k="' + esc(i.sku) + '" aria-label="Aumentar quantidade de ' + esc(p.nome) + '">+</button>' +
        '<button class="link" data-rm="' + esc(i.sku) + '">remover</button></div></div></li>';
    }).join("");
    var o = opcaoEntrega(), presente = "";
    if (C.presente) {
      presente = '<div class="sac-bloco"><label class="escolha"><input type="checkbox" id="presente"' + (sacola.presente ? " checked" : "") + "><span><strong>Embalagem de presente</strong><br>" +
        (C.presentePreco != null ? "+ " + reais(C.presentePreco) : "valor combinado no WhatsApp") + "</span></label>" +
        '<div id="cartaoBox"' + (sacola.presente ? "" : " hidden") + '><label for="cartaoMsg">Mensagem do cartão (opcional)</label><textarea id="cartaoMsg" rows="2" maxlength="300">' + esc(sacola.cartao) + "</textarea></div></div>";
    }
    var freteTxt = !o ? '<span class="nota">calcule pelo CEP</span>' : o.preco == null ? "a combinar" : Number(o.preco) === 0 ? "grátis" : reais(Number(o.preco));
    var cupomHtml = '<div class="sac-bloco"><h2 class="sub">Cupom</h2>' + (sacola.cupom
      ? '<p><strong>' + esc(sacola.cupom.codigo) + "</strong> aplicado" + (sacola.cupom.tipo === "frete" ? " (frete grátis)" : "") +
        ' <button class="link" id="tiraCupom">remover</button></p>'
      : '<form class="cupom" id="formCupom"><label class="so-leitor" for="cupom">Código do cupom</label><input id="cupom" placeholder="código" autocomplete="off" autocapitalize="characters"><button class="bt bt-linha" type="submit">Aplicar</button></form>') + "</div>";
    return botaoVoltar("#/", "continuar comprando") + '<section class="sac"><h1 class="cat-tit">sacola</h1><ul class="linhas">' + linhas + "</ul>" + presente + blocoEntrega() + cupomHtml +
      '<div class="total"><p><span>Subtotal</span><span>' + reais(subtotal()) + "</span></p>" +
      (sacola.presente && C.presente ? "<p><span>Embalagem de presente</span><span>" + (C.presentePreco != null ? reais(C.presentePreco) : "a combinar") + "</span></p>" : "") +
      "<p><span>Entrega</span><span>" + freteTxt + "</span></p>" +
      (desconto() ? "<p><span>Cupom " + esc(sacola.cupom.codigo) + "</span><span>− " + reais(desconto()) + "</span></p>" : "") +
      '<p class="total-g"><span>Total</span><span>' + reais(total()) + "</span></p>" +
      (C.parcelas ? '<p class="parc">' + parcela(total()) + "</p>" : "") +
      '<button class="bt bt-cheio" id="btFinalizar">Fechar pedido</button><a class="ver" href="/">continuar comprando</a></div></section>';
  }

  /* ---------- frete ---------- */
  function itensParam() { return sacola.itens.map(function (i) { return i.sku + ":" + i.q; }).join(","); }
  function calcularFrete(cep) {
    cep = soDigitos(cep);
    if (cep.length !== 8) { aviso("Digite o CEP com 8 números."); return; }
    var bloco = $("#blocoEntrega"); if (bloco) bloco.classList.add("carregando");
    sacola.cep = cep;
    fetch("/api/frete/?cep=" + cep + "&itens=" + encodeURIComponent(itensParam()), { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (r) {
        if (!r.ok) { aviso(esc(r.j.erro || "Não foi possível calcular agora.")); sacola.frete = null; }
        else {
          sacola.frete = { cep: r.j.cep, opcoes: r.j.opcoes, avisos: r.j.avisos };
          if (r.j.opcoes.length === 1) sacola.entrega = r.j.opcoes[0].codigo;
          else if (!r.j.opcoes.some(function (o) { return o.codigo === sacola.entrega; })) sacola.entrega = "";
        }
        salvar(); rotaSemRolar();
      })
      .catch(function () { aviso("Sem conexão. Tente de novo."); if (bloco) bloco.classList.remove("carregando"); });
    if (!sacola.endereco.rua || sacola.endereco.cep !== cep) {
      fetch("https://viacep.com.br/ws/" + cep + "/json/").then(function (r) { return r.json(); }).then(function (e) {
        if (e && !e.erro) { sacola.endereco = { cep: cep, rua: e.logradouro || "", bairro: e.bairro || "", cidade: e.localidade || "", uf: e.uf || "", numero: "", complemento: "" }; salvar(); }
      }).catch(function () {});
    }
  }

  /* ---------- cupom ---------- */
  function aplicarCupom(codigo, silencioso) {
    codigo = String(codigo || "").replace(/\s+/g, "").toUpperCase();
    if (!codigo) { if (!silencioso) aviso("Digite o código do cupom."); return; }
    fetch("/api/cupom/?codigo=" + encodeURIComponent(codigo) + "&itens=" + encodeURIComponent(itensParam()))
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (r) {
        if (r.ok) { sacola.cupom = { codigo: r.j.codigo, tipo: r.j.tipo, valor: r.j.valor }; if (!silencioso) aviso("Cupom " + esc(r.j.codigo) + " aplicado."); }
        else { sacola.cupom = null; aviso(esc(r.j.erro || "Cupom inválido.")); }
        salvar(); rotaSemRolar();
      })
      .catch(function () { if (!silencioso) aviso("Sem conexão. Tente de novo."); });
  }

  /* ---------- fechar pedido ---------- */
  function campo(id, rotulo, valor, extra) {
    return '<div class="campo"><label for="' + id + '">' + rotulo + '</label><input id="' + id + '" name="' + id + '" value="' + esc(valor || "") + '" ' + (extra || "") + '><span class="erro" id="erro-' + id + '" hidden></span></div>';
  }
  function folhaFinalizar() {
    if (sacola.itens.some(function (i) { return !porSku(i.sku).v.disp; })) { aviso("Tem peça esgotada na sacola. Remova para continuar."); return; }
    var o = opcaoEntrega();
    if (!o) { aviso("Calcule a entrega pelo CEP e escolha uma opção."); var c = $("#cep"); if (c) { c.focus(); c.scrollIntoView({ block: "center" }); } return; }
    var e = sacola.endereco || {}, cl = sacola.cliente || {};
    var html = '<form class="form" id="formPedido" novalidate><div class="erro-geral" id="erroGeral" hidden></div>' +
      campo("nome", "Nome completo", cl.nome, 'autocomplete="name" required maxlength="120"') +
      campo("whatsapp", "WhatsApp com DDD", cl.whatsapp, 'autocomplete="tel" inputmode="tel" required placeholder="(92) 99999-9999"') +
      (C.pedeCpf ? campo("cpf", "CPF (exigido para o pagamento)", cl.cpf, 'inputmode="numeric" required maxlength="14" placeholder="000.000.000-00"') : "") +
      campo("email", "E-mail (opcional)", cl.email, 'type="email" autocomplete="email"');
    if (o.pede_endereco) {
      html += '<h3 class="sub">Endereço de entrega · CEP ' + cepFmt(sacola.cep) + "</h3>" +
        '<div class="tres">' + campo("rua", "Rua", e.rua, 'autocomplete="address-line1" required') + campo("numero", "Número", e.numero, 'required inputmode="numeric"') + "</div>" +
        campo("complemento", "Complemento (opcional)", e.complemento, 'autocomplete="address-line2"') +
        campo("bairro", "Bairro", e.bairro, "required") +
        '<div class="tres">' + campo("cidade", "Cidade", e.cidade, 'autocomplete="address-level2" required') + campo("uf", "UF", e.uf, 'autocomplete="address-level1" required maxlength="2"') + "</div>";
    }
    html += '<div class="campo"><label for="observacao">Observação (opcional)</label><textarea id="observacao" rows="2" maxlength="300"></textarea></div>' +
      '<div class="resumo"><p><span>' + sacola.itens.reduce(function (s, i) { return s + i.q; }, 0) + " peça(s)</span><span>" + reais(subtotal()) + "</span></p>" +
      "<p><span>" + esc(o.nome) + "</span><span>" + (o.preco == null ? "a combinar" : Number(o.preco) === 0 ? "grátis" : reais(Number(o.preco))) + "</span></p>" +
      (sacola.presente && C.presente ? "<p><span>Embalagem de presente</span><span>" + (C.presentePreco != null ? reais(C.presentePreco) : "a combinar") + "</span></p>" : "") +
      (desconto() ? "<p><span>Cupom " + esc(sacola.cupom.codigo) + "</span><span>− " + reais(desconto()) + "</span></p>" : "") +
      '<p class="total-g"><span>Total</span><span>' + reais(total()) + "</span></p></div>" +
      '<button class="bt bt-cheio" type="submit" id="btEnviar">Fechar pedido</button>' +
      (C.temPrivacidade ? '<p class="nota">Seus dados são usados só para este pedido. <a href="/privacidade" target="_blank" rel="noopener">Política de privacidade</a>' +
        (C.trocas ? ' · <a href="/trocas" target="_blank" rel="noopener">Trocas</a>' : "") + "</p>" : "") +
      '<p class="nota">As peças ficam separadas por ' + C.reservaHoras + " horas. " +
      (C.pagamentoOnline ? "Depois de fechar, você paga com Pix, cartão ou boleto." : "Depois de fechar, você manda o pedido no WhatsApp para combinar o pagamento.") + "</p></form>";
    abrirFolha("Seus dados", html);
    M.evento("InitiateCheckout", { ids: idsSacola(), valor: total(), qtd: sacola.itens.reduce(function (s, i) { return s + i.q; }, 0) });
  }
  function idsSacola() { return sacola.itens.map(function (i) { return porSku(i.sku).p.id; }); }
  function enviarPedido(form) {
    var v = function (id) { var el = form.querySelector("#" + id); return el ? el.value.trim() : ""; };
    sacola.cliente = { nome: v("nome"), whatsapp: v("whatsapp"), email: v("email"), cpf: v("cpf") };
    if (form.querySelector("#rua")) sacola.endereco = { cep: sacola.cep, rua: v("rua"), numero: v("numero"), complemento: v("complemento"), bairro: v("bairro"), cidade: v("cidade"), uf: v("uf").toUpperCase() };
    salvar();
    var corpo = {
      cliente: sacola.cliente,
      endereco: Object.assign({}, sacola.endereco, { cep: sacola.cep }),
      entrega: sacola.entrega,
      itens: sacola.itens.map(function (i) { return { sku: i.sku, quantidade: i.q }; }),
      presente: { embalagem: !!(sacola.presente && C.presente), mensagem: sacola.cartao },
      observacao: v("observacao"),
      cupom: sacola.cupom ? sacola.cupom.codigo : "",
      origem: M.origem() || {}
    };
    form.querySelectorAll(".erro").forEach(function (el) { el.hidden = true; });
    form.querySelectorAll("[aria-invalid]").forEach(function (el) { el.removeAttribute("aria-invalid"); });
    $("#erroGeral").hidden = true;
    var bt = $("#btEnviar"); bt.disabled = true; bt.textContent = "Enviando…";
    fetch("/api/pedidos/", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRFToken": cookie("csrftoken") }, body: JSON.stringify(corpo), credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (r) {
        if (r.ok) return pedidoFeito(r.j);
        bt.disabled = false; bt.textContent = "Fechar pedido";
        var erros = (r.j && r.j.erros) || { geral: ["Não deu certo. Tente de novo."] }, gerais = [];
        Object.keys(erros).forEach(function (k) {
          var campoK = k === "numero_endereco" ? "numero" : k, el = form.querySelector("#" + campoK), msg = [].concat(erros[k]).join(" ");
          if (el && form.querySelector("#erro-" + campoK)) { el.setAttribute("aria-invalid", "true"); var s = form.querySelector("#erro-" + campoK); s.textContent = msg; s.hidden = false; }
          else gerais.push(msg);
        });
        if (gerais.length) { var g = $("#erroGeral"); g.textContent = gerais.join(" "); g.hidden = false; }
        var primeiro = form.querySelector('[aria-invalid="true"]') || $("#erroGeral"); if (primeiro) primeiro.scrollIntoView({ block: "center" });
        if (erros.itens || erros.entrega) recarregarDados();
        if (erros.cupom) { sacola.cupom = null; salvar(); }
      })
      .catch(function () { bt.disabled = false; bt.textContent = "Fechar pedido"; aviso("Sem conexão. Tente de novo."); });
  }
  function pedidoFeito(r) {
    if (!r.pagar_url) M.evento("Purchase", { ids: idsSacola(), valor: Number(r.total), qtd: sacola.itens.length, idEvento: r.codigo });
    else M.evento("Lead", { ids: idsSacola(), valor: Number(r.total), idEvento: r.codigo });
    try { localStorage.setItem("lojademo-ultimo-pedido", JSON.stringify({ codigo: r.codigo, chave: r.chave })); } catch (e) {}
    var ate = "";
    try { ate = new Date(r.reserva_ate).toLocaleString("pt-BR", { timeZone: C.fuso, weekday: "long", hour: "2-digit", minute: "2-digit" }); } catch (e) {}
    sacola.itens = []; sacola.frete = null; sacola.entrega = ""; sacola.presente = false; sacola.cartao = ""; sacola.cupom = null; salvar();
    var html = '<div class="feito"><p class="nota">seu pedido</p><p class="codigo">' + esc(r.codigo) + "</p>" +
      "<p>Total " + reais(Number(r.total)) + ".<br>As peças estão separadas" + (ate ? " até " + esc(ate) : "") + ".</p>";
    if (r.pagar_url) {
      html += "<p>Agora é só pagar: Pix, cartão ou boleto, em ambiente seguro.</p>" +
        '<a class="bt bt-cheio" href="' + esc(r.pagar_url) + '">Pagar agora</a>' +
        '<a class="bt bt-linha" target="_blank" rel="noopener" href="' + esc(r.whatsapp_url) + '">Prefiro combinar no WhatsApp</a>';
    } else {
      html += "<p>Agora é só mandar o pedido no WhatsApp para combinar o pagamento e a entrega.</p>" +
        '<a class="bt bt-cheio" target="_blank" rel="noopener" href="' + esc(r.whatsapp_url) + '">Enviar no WhatsApp</a>';
    }
    html += '<p><a class="ver" href="' + esc(r.pedido_url) + '">acompanhar o pedido</a></p></div>';
    abrirFolha("Pedido feito", html);
    rotaSemRolar();
  }
  function recarregarDados() {
    // Estoque mudou enquanto a cliente comprava: busca o catálogo de novo.
    fetch("/api/produtos/").then(function (r) { return r.json(); }).then(function (j) {
      j.produtos.forEach(function (np) {
        var p = prod(np.id); if (!p) return;
        p.disp = np.disponivel;
        np.variacoes.forEach(function (nv) { p.vars.forEach(function (v) { if (v.sku === nv.sku) v.disp = nv.disponivel; }); });
      });
    }).catch(function () {});
  }

  /* ---------- guias ---------- */
  function guiaAro() {
    var linhas = ""; for (var a = 10; a <= 24; a += 2) linhas += "<tr><td>" + a + "</td><td>" + ((a + 40) / Math.PI).toFixed(1).replace(".", ",") + " mm</td><td>" + (a + 40) + " mm</td></tr>";
    abrirFolha("Guia de tamanho de anel",
      '<ol class="passos"><li>Enrole uma tirinha de papel no dedo, sem apertar.</li><li>Marque onde as pontas se encontram e meça com régua, em milímetros.</li><li>Digite a medida aqui:</li></ol>' +
      '<div class="calc"><label for="circ">Volta do dedo (mm)</label><input id="circ" type="number" inputmode="numeric" min="45" max="70" placeholder="ex.: 56"><p id="calcRes" aria-live="polite"></p></div>' +
      '<p class="nota">Já tem um anel que serve? Meça por dentro, de um lado ao outro, e compare com o diâmetro.</p>' +
      '<table class="tab"><thead><tr><th>Aro</th><th>Diâmetro interno</th><th>Volta do dedo</th></tr></thead><tbody>' + linhas + "</tbody></table>" +
      '<p class="nota">Escala brasileira de aros. Entre dois tamanhos, fique com o maior.</p>');
    $("#circ").oninput = function () {
      var v = parseFloat(this.value), r = $("#calcRes");
      if (!v || v < 45 || v > 70) { r.textContent = ""; return; }
      var aro = Math.round(v - 40); r.innerHTML = "Seu aro é <strong>" + aro + "</strong>." + (aro % 2 ? " Se a peça vier só em aro par, escolha o " + (aro + 1) + "." : "");
    };
  }
  function folhaPonto(i) {
    var p = prod(LOOK.pontos[i].id); if (!p) return;
    abrirFolha("Peça da foto", '<div class="mini"><img src="' + p.imgs[0] + '" alt=""><div><p class="linha-nome">' + esc(p.nome) + "</p>" + precoHtml(p) + '</div></div><a class="bt bt-cheio" href="/p/' + esc(p.id) + '" data-fechar>Ver a peça</a>');
  }

  /* ---------- rota ---------- */
  /* A rota interna continua no formato "#/p/anel-no"; o endereço mostrado é "/p/anel-no".
     Endereços antigos com # (ex.: links do protótipo) são convertidos ao abrir. */
  var ROTA_LOJA = /^\/(?:$|c\/|p\/|sacola\/?$)/;
  function doEndereco() {
    if (location.hash.indexOf("#/") === 0) return location.hash;
    return "#" + location.pathname + location.search;
  }
  var rotaAtual = doEndereco();
  try { if (location.hash.indexOf("#/") === 0) history.replaceState(null, "", rotaAtual.slice(1)); } catch (e) {}
  function ir(destino) {
    if (destino !== rotaAtual) passos++;
    rotaAtual = destino;
    var caminho = destino.slice(1);
    try { if (location.pathname + location.search !== caminho) history.pushState(null, "", caminho); } catch (e) {}
    rota();
  }
  function idProduto() { return rotaAtual.split("/")[2].split("?")[0]; }
  function rota() {
    var h = rotaAtual.replace(/^#\/?/, ""), partes = h.split("?"), cam = partes[0].split("/"), q = {};
    (partes[1] || "").split("&").forEach(function (kv) { if (kv) { var a = kv.split("="); q[a[0]] = decodeURIComponent(a[1] || ""); } });
    var mantem = cam[0] === "c" && app.getAttribute("data-rota") === "c/" + cam[1];
    if (cam[0] === "sacola" && sacola.cupom && sacola.cupom.conferir && sacola.itens.length) { delete sacola.cupom.conferir; aplicarCupom(sacola.cupom.codigo, true); }
    var html = cam[0] === "c" ? paginaCategoria(cam[1], q) : cam[0] === "p" ? paginaProduto(cam[1]) : cam[0] === "sacola" ? paginaSacola() : paginaInicio();
    app.innerHTML = html; app.setAttribute("data-rota", cam.slice(0, 2).join("/"));
    var pt = cam[0] === "p" && prod(cam[1]);
    document.title = pt ? pt.nome + (consulta(pt) ? "" : " · " + reais(pt.preco)) + " · Loja Demo"
      : cam[0] === "c" && CATS[cam[1]] ? CATS[cam[1]].charAt(0).toUpperCase() + CATS[cam[1]].slice(1) + " · Loja Demo"
      : cam[0] === "sacola" ? "Sacola · Loja Demo" : "Loja Demo · roupas, anéis e brincos · Manaus";
    if (!mantem) window.scrollTo(0, 0);
    observarBarra();
    M.evento("PageView");
    if (pt) M.evento("ViewContent", { ids: [pt.id], valor: pt.preco || 0 });
  }
  function rotaSemRolar() { var y = window.scrollY; rota(); window.scrollTo(0, y); }

  var obs;
  function observarBarra() {
    if (obs) { obs.disconnect(); obs = null; }
    var barra = $("#barraCompra"), bt = $("#btAdd");
    if (!barra || !bt) return;
    if (!("IntersectionObserver" in window)) { barra.hidden = false; return; }
    obs = new IntersectionObserver(function (es) { barra.hidden = es[0].isIntersecting; });
    obs.observe(bt);
  }

  /* ---------- links internos (/, /c/..., /p/..., /sacola) ---------- */
  document.addEventListener("click", function (e) {
    var a = e.target.closest('a[href^="/"]');
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || a.target === "_blank" || !ROTA_LOJA.test(a.getAttribute("href"))) return;
    e.preventDefault();
    if (a.hasAttribute("data-fechar") || !folha.hidden) fecharFolha();
    ir("#" + a.getAttribute("href"));
  });

  /* ---------- cliques ---------- */
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-voltar],[data-guia],[data-ponto],[data-par],[data-q],[data-rm],[data-fechar],#btAdd,#btAdd2,#btFinalizar,#abrirMenu,#tiraCupom");
    if (!t) return;
    if (t.hasAttribute("data-voltar")) { if (passos > 0) history.back(); else ir(t.getAttribute("data-voltar")); return; }
    if (t.hasAttribute("data-fechar")) { fecharFolha(); return; }
    if (t.dataset.guia === "aro") return guiaAro();
    if (t.dataset.ponto) return folhaPonto(+t.dataset.ponto);
    if (t.dataset.par) { t.dataset.par.split(",").forEach(function (sku) { adicionar(sku); var r = porSku(sku); M.evento("AddToCart", { ids: [r.p.id], valor: r.v.preco, qtd: 1 }); }); aviso('As duas peças estão na sacola. <a href="/sacola">Ver sacola</a>'); return; }
    if (t.id === "btAdd" || t.id === "btAdd2") {
      var p = prod(idProduto()), sku;
      if (unica(p)) sku = p.vars[0].sku;
      else {
        var m = $('input[name="var"]:checked');
        if (!m) { aviso("Escolha o " + rotuloVar(p).toLowerCase() + " antes de adicionar."); $(".var").scrollIntoView({ block: "center" }); return; }
        sku = m.value;
      }
      if (!adicionar(sku)) { aviso("Você já colocou todas as unidades desta peça. <a href=\"/sacola\">Ver sacola</a>"); return; }
      M.evento("AddToCart", { ids: [p.id], valor: porSku(sku).v.preco, qtd: 1 });
      aviso(esc(p.nome) + ' está na sacola. <a href="/sacola">Ver sacola</a>'); return;
    }
    if (t.dataset.q) {
      var it = sacola.itens.filter(function (i) { return i.sku === t.dataset.k; })[0];
      if (+t.dataset.q > 0 && it.q >= maximo(it.sku)) { aviso("Só temos " + maximo(it.sku) + " desta peça agora."); return; }
      it.q += +t.dataset.q; if (it.q < 1) sacola.itens.splice(sacola.itens.indexOf(it), 1);
      mudouSacola(); rotaSemRolar(); return;
    }
    if (t.dataset.rm) { sacola.itens = sacola.itens.filter(function (i) { return i.sku !== t.dataset.rm; }); mudouSacola(); rotaSemRolar(); return; }
    if (t.id === "btFinalizar") return folhaFinalizar();
    if (t.id === "tiraCupom") { sacola.cupom = null; salvar(); rotaSemRolar(); return; }
    if (t.id === "abrirMenu") return abrirFolha("Menu", '<nav class="menu"><a href="/" data-fechar>início</a>' + D.categorias.map(function (c) { return '<a href="/c/' + c.slug + '" data-fechar>' + esc(c.nome) + "</a>"; }).join("") + '<a href="/sacola" data-fechar>sacola</a></nav><p class="nota">' + esc(statusTexto()) + "</p>");
  });
  document.addEventListener("submit", function (e) {
    if (e.target.id === "formCep") { e.preventDefault(); calcularFrete($("#cep").value); }
    if (e.target.id === "formPedido") { e.preventDefault(); enviarPedido(e.target); }
    if (e.target.id === "formCupom") { e.preventDefault(); aplicarCupom($("#cupom").value); }
    if (e.target.id === "formAvise") {
      e.preventDefault();
      var f = e.target, email = $("#aviseEmail").value.trim();
      fetch("/api/avise-me/", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ produto: idProduto(), email: email }), credentials: "same-origin" })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (r) {
          if (r.ok) { f.innerHTML = '<p class="nota">Pronto! A gente avisa em ' + esc(email) + " quando a peça voltar.</p>"; M.evento("Lead", { ids: [idProduto()] }); }
          else aviso(esc(r.j.erro || "Não deu certo. Tente de novo."));
        })
        .catch(function () { aviso("Sem conexão. Tente de novo."); });
    }
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.name === "var") { var p = prod(idProduto()), r = porSku(t.value), b = $("#btWa"); if (b && r) b.href = wa(msgProduto(p, r.v)); }
    if (t.id === "presente") { sacola.presente = t.checked; salvar(); rotaSemRolar(); }
    if (t.name === "entrega") { sacola.entrega = t.value; salvar(); rotaSemRolar(); }
  });
  document.addEventListener("input", function (e) {
    if (e.target.id === "cartaoMsg") { sacola.cartao = e.target.value; salvar(); }
    if (e.target.id === "cep") { var v = soDigitos(e.target.value); e.target.value = cepFmt(v); if (v.length === 8 && v !== sacola.cep) calcularFrete(v); }
  });

  /* ---------- início ---------- */
  var ig = "https://www.instagram.com/" + C.instagram + "/", w = wa("Oi! Vim pelo site da Loja Demo.");
  $("#topoIg").href = ig; $("#topoWa").href = w;
  $("#navDesk").innerHTML = linksCategorias();
  $("#rodapeLinks").innerHTML = linksCategorias() + '<a href="' + ig + '" target="_blank" rel="noopener">instagram</a><a href="' + w + '" target="_blank" rel="noopener">whatsapp</a>';
  $("#rodapeBio").textContent = C.bio; $("#statusAtend").textContent = statusTexto();
  window.addEventListener("popstate", function () { passos = Math.max(0, passos - 1); var h = doEndereco(); if (h !== rotaAtual) { rotaAtual = h; if (!folha.hidden) fecharFolha(); rota(); } });
  salvar(); rota();
})();
