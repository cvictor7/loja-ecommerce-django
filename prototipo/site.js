/* Loja Demo · protótipo v2 · navegação e sacola (sem servidor: tudo roda no navegador) */
(function () {
  "use strict";
  var C = window.CONFIG, P = window.PRODUTOS, LOOK = window.LOOK;
  var IMG = window.IMG_EMBUTIDAS || null; // só existe no arquivo de prévia
  var app = document.getElementById("app");
  var CATS = { roupas: "roupas", aneis: "anéis", brincos: "brincos" };

  /* ---------- utilidades ---------- */
  function $(s, r) { return (r || document).querySelector(s); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function src(n) { return IMG ? IMG[n] : "assets/img/" + n + ".webp"; }
  function reais(v) { return "R$ " + v.toFixed(2).replace(".", ","); }
  function prod(id) { for (var i = 0; i < P.length; i++) if (P[i].id === id) return P[i]; return null; }
  function wa(texto) { return "https://wa.me/" + C.whatsapp + "?text=" + encodeURIComponent(texto); }
  function parcela(v) {
    if (!C.parcelas) return '<span class="ph">parcelamento a definir</span>';
    return "ou " + C.parcelas + "x de " + reais(v / C.parcelas) + " sem juros" + (C.parcelasExemplo ? ' <span class="ph" title="Número de parcelas a confirmar">exemplo</span>' : "");
  }
  function precoHtml(p, grande) {
    if (p.preco == null) return '<p class="preco"><span class="ph">preço a confirmar</span></p>';
    return '<p class="preco' + (grande ? " preco-g" : "") + '">' + reais(p.preco) + '</p><p class="parc">' + parcela(p.preco) + "</p>";
  }
  function msgProduto(p, aro) {
    return "Oi! Vi no site da Loja Demo: " + p.nome + (aro ? " (aro " + aro + ")" : "") + (p.preco != null ? ", " + reais(p.preco) : "") + ". Ainda tem disponível?";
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
    var a = aberto();
    var base = "Atendimento no WhatsApp: " + C.atendimento.texto + ".";
    if (a === null) return base;
    return base + (a ? " Estamos respondendo agora." : " Agora estamos fora do horário; respondemos no próximo dia útil.");
  }

  /* ---------- sacola ---------- */
  var sacola = { itens: [], presente: false, cartao: "", entrega: "" };
  try { var g = JSON.parse(localStorage.getItem("lojademo-sacola")); if (g && g.itens) sacola = g; } catch (e) {}
  function salvar() {
    try { localStorage.setItem("lojademo-sacola", JSON.stringify(sacola)); } catch (e) {}
    var n = sacola.itens.reduce(function (s, i) { return s + i.q; }, 0), c = $("#contaSacola");
    c.textContent = n; c.hidden = n === 0;
  }
  function adicionar(id, aro) {
    var k = id + (aro ? "|" + aro : "");
    var it = sacola.itens.filter(function (i) { return i.k === k; })[0];
    if (it) it.q++; else sacola.itens.push({ k: k, id: id, aro: aro || null, q: 1 });
    salvar();
  }
  function subtotal() { return sacola.itens.reduce(function (s, i) { return s + prod(i.id).preco * i.q; }, 0); }

  /* ---------- aviso e folha (painel que sobe) ---------- */
  var tAviso;
  function aviso(t) { var a = $("#aviso"); a.innerHTML = t; a.hidden = false; clearTimeout(tAviso); tAviso = setTimeout(function () { a.hidden = true; }, 3200); }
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
    return '<a class="item" href="#/p/' + p.id + '"><span class="item-foto' + (p.cat === "roupas" ? " alta" : "") + '"><img src="' + src(p.imgs[0]) + '" alt="' + esc(p.nome) + '" loading="lazy"></span>' +
      '<span class="item-nome">' + esc(p.nome) + "</span>" +
      (p.preco != null ? '<span class="item-preco">' + reais(p.preco) + "</span>" + (C.parcelas ? '<span class="item-parc">' + C.parcelas + "x de " + reais(p.preco / C.parcelas) + "</span>" : "")
        : '<span class="item-preco"><span class="ph">preço a confirmar</span></span>') + "</a>";
  }
  function blocoCombina(p) {
    var o = p.combina && prod(p.combina); if (!o) return "";
    var anel = p.cat === "aneis" ? p : o, brinco = p.cat === "aneis" ? o : p;
    return '<section class="combina"><h2 class="tit">combine com</h2>' +
      '<div class="par"><a href="#/p/' + anel.id + '"><img src="' + src(anel.imgs[0]) + '" alt="' + esc(anel.nome) + '" loading="lazy"></a><span class="mais" aria-hidden="true">+</span>' +
      '<a href="#/p/' + brinco.id + '"><img src="' + src(brinco.imgs[0]) + '" alt="' + esc(brinco.nome) + '" loading="lazy"></a></div>' +
      '<p class="par-nomes">' + esc(anel.nome) + " + " + esc(brinco.nome) + "</p>" +
      '<p class="par-preco">' + reais(anel.preco + brinco.preco) + ' <span class="parc">' + parcela(anel.preco + brinco.preco) + "</span></p>" +
      '<button class="bt bt-linha" data-par="' + anel.id + "," + brinco.id + '">Levar os dois</button>' +
      '<p class="nota"><span class="ph">dupla sugerida no protótipo</span>: no painel, você escolhe o que combina com o quê.</p></section>';
  }

  /* ---------- páginas ---------- */
  function paginaInicio() {
    var aneis = P.filter(function (p) { return p.cat === "aneis"; });
    var brincos = P.filter(function (p) { return p.cat === "brincos"; });
    var roupas = P.filter(function (p) { return p.cat === "roupas"; });
    var destaque = prod("anel-perola");
    var pontos = LOOK.pontos.map(function (pt, i) {
      return '<button class="ponto" style="left:' + pt.x + "%;top:" + pt.y + '%" data-ponto="' + i + '" aria-label="Ver peça: ' + esc(pt.rotulo) + '"><span></span></button>';
    }).join("");
    return '<section class="capa"><div class="capa-foto"><img src="' + src(LOOK.img) + '" alt="Modelo com top tomara que caia preto e brinco prateado" fetchpriority="high">' + pontos +
      '<p class="capa-dica">toque nos pontos para ver as peças</p></div>' +
      '<div class="capa-texto"><p class="capa-bio">' + esc(C.bio) + '</p><h1>roupas, anéis<br>e brincos</h1>' +
      '<nav class="capa-cats" aria-label="Categorias"><a href="#/c/roupas">roupas</a><a href="#/c/aneis">anéis</a><a href="#/c/brincos">brincos</a></nav></div></section>' +

      '<section class="faixa"><header class="faixa-topo"><h2 class="tit">anéis</h2><a class="ver" href="#/c/aneis">ver todos</a></header>' +
      '<div class="trilho">' + aneis.map(cartao).join("") + "</div></section>" +

      '<div class="bloco-combina">' + blocoCombina(destaque) + "</div>" +

      '<section class="faixa"><header class="faixa-topo"><h2 class="tit">brincos</h2><a class="ver" href="#/c/brincos">ver os ' + brincos.length + "</a></header>" +
      '<div class="duo"><a class="duo-lado" href="#/c/brincos?acab=dourado"><img src="' + src("brinco-raios") + '" alt="Brincos dourados" loading="lazy"><span>dourados</span></a>' +
      '<a class="duo-lado" href="#/c/brincos?acab=prateado"><img src="' + src("brinco-virginia") + '" alt="Brincos prateados" loading="lazy"><span>prateados</span></a></div></section>' +

      '<section class="faixa"><header class="faixa-topo"><h2 class="tit">roupas</h2><a class="ver" href="#/c/roupas">ver todas</a></header>' +
      '<div class="trilho trilho-alto">' + roupas.map(cartao).join("") + "</div></section>" +

      '<section class="servico"><h2 class="tit">como comprar</h2><ol>' +
      "<li><span><strong>Escolha</strong> a peça e o tamanho. Tem guia de aro para os anéis.</span></li>" +
      "<li><span><strong>Pague</strong> com Pix, cartão parcelado ou boleto.</span></li>" +
      "<li><span><strong>Receba</strong> em Manaus (entrega ou retirada) ou pelos Correios no resto do Brasil.</span></li></ol>" +
      '<p class="nota">Dúvida no meio do caminho? O WhatsApp fica no topo da página. ' + esc(statusTexto()) + "</p></section>";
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
    if (ordem === "menor") lista.sort(function (a, b) { return a.preco - b.preco; });
    if (ordem === "maior") lista.sort(function (a, b) { return b.preco - a.preco; });
    function chip(nome, chave, valor, atual) {
      var n = { acab: acab, faixa: faixa, ordem: ordem }; n[chave] = atual === valor ? "" : valor;
      var qs = Object.keys(n).filter(function (k) { return n[k]; }).map(function (k) { return k + "=" + n[k]; }).join("&");
      return '<a class="chip' + (atual === valor ? " on" : "") + '" href="#/c/' + cat + (qs ? "?" + qs : "") + '" aria-pressed="' + (atual === valor) + '">' + nome + "</a>";
    }
    var temPreco = todos.some(function (p) { return p.preco != null; });
    var filtros = "";
    if (cat === "brincos") filtros += chip("dourado", "acab", "dourado", acab) + chip("prateado", "acab", "prateado", acab) + '<span class="sep"></span>';
    if (temPreco) filtros += chip("até R$ 100", "faixa", "a", faixa) + chip("R$ 100 a 150", "faixa", "b", faixa) + chip("acima de R$ 150", "faixa", "c", faixa) +
      '<span class="sep"></span>' + chip("menor preço", "ordem", "menor", ordem) + chip("maior preço", "ordem", "maior", ordem);
    var extra = cat === "aneis" ? '<button class="link" data-guia="aro">guia de tamanho de anel</button>' :
      cat === "roupas" ? '<button class="link" data-guia="roupa">tabela de medidas</button>' : "";
    return '<section class="cat"><p class="trilha"><a href="#/">início</a> / ' + CATS[cat] + '</p><h1 class="cat-tit">' + CATS[cat] + "</h1>" +
      '<p class="cat-info">' + lista.length + (lista.length === 1 ? " peça" : " peças") + (extra ? " · " + extra : "") + "</p>" +
      (filtros ? '<div class="filtros" role="group" aria-label="Filtros">' + filtros + "</div>" : "") +
      (cat === "roupas" ? '<p class="nota">As roupas só aparecem na grade do perfil, sem nome e sem preço. <span class="ph">Fotos em baixa resolução</span>: trocar pelas originais.</p>' : "") +
      (lista.length ? '<div class="grade">' + lista.map(cartao).join("") + "</div>" : '<p class="vazio">Nenhuma peça com esse filtro. <a href="#/c/' + cat + '">Limpar filtros</a></p>') + "</section>";
  }

  function paginaProduto(id) {
    var p = prod(id); if (!p) return paginaInicio();
    var fotos = p.imgs.map(function (n, i) { return '<img src="' + src(n) + '" alt="' + esc(p.nome) + (i ? ", foto " + (i + 1) : "") + '"' + (i ? ' loading="lazy"' : "") + ">"; }).join("");
    var variacao = "";
    if (p.cat === "aneis") {
      variacao = '<fieldset class="var"><legend>Aro <span class="ph">tamanhos de exemplo</span> <button type="button" class="link" data-guia="aro">guia de tamanho</button></legend><div class="opcoes">' +
        C.arosExemplo.map(function (a) { return '<label><input type="radio" name="aro" value="' + a + '"><span>' + a + "</span></label>"; }).join("") + "</div></fieldset>";
    } else if (p.cat === "roupas") {
      variacao = '<fieldset class="var"><legend>Tamanho <button type="button" class="link" data-guia="roupa">tabela de medidas</button></legend><p><span class="ph">tamanhos a confirmar</span></p></fieldset>';
    }
    var comprar = p.preco != null
      ? '<button class="bt bt-cheio" id="btAdd">Adicionar à sacola</button><a class="bt bt-linha" id="btWa" target="_blank" rel="noopener" href="' + wa(msgProduto(p)) + '">Perguntar no WhatsApp</a>'
      : '<a class="bt bt-cheio" id="btWa" target="_blank" rel="noopener" href="' + wa(msgProduto(p)) + '">Consultar no WhatsApp</a>';
    var outros = P.filter(function (o) { return o.cat === p.cat && o.id !== p.id && o.id !== p.combina; }).slice(0, 6);
    return '<article class="prod"><div class="prod-fotos' + (p.imgs.length > 1 ? " varias" : "") + (p.cat === "roupas" ? " alta" : "") + '">' + fotos + "</div>" +
      '<div class="prod-info"><p class="trilha"><a href="#/">início</a> / <a href="#/c/' + p.cat + '">' + CATS[p.cat] + "</a></p>" +
      "<h1>" + esc(p.nome) + "</h1>" + (p.prov ? '<p class="prov"><span class="ph">nome provisório</span></p>' : "") +
      precoHtml(p, true) + variacao + '<div class="prod-acoes">' + comprar + "</div>" +
      '<p class="nota">' + esc(statusTexto()) + "</p>" +
      (p.baixa ? '<p class="nota"><span class="ph">foto em baixa resolução</span> (recorte da grade do perfil)</p>' : "") +
      '<details><summary>Material e cuidados</summary><p><span class="ph">a confirmar</span>: banho, pedras, se é antialérgico e como conservar.</p></details>' +
      '<details><summary>Entrega</summary><p>Entrega e retirada em Manaus; Correios para o resto do Brasil. <span class="ph">prazos e valores a definir</span></p></details>' +
      '<details><summary>Trocas e devoluções</summary><p><span class="ph">política a confirmar</span></p></details>' +
      "</div></article>" + blocoCombina(p) +
      (outros.length ? '<section class="faixa"><header class="faixa-topo"><h2 class="tit">mais ' + CATS[p.cat] + '</h2><a class="ver" href="#/c/' + p.cat + '">ver tudo</a></header><div class="trilho' + (p.cat === "roupas" ? " trilho-alto" : "") + '">' + outros.map(cartao).join("") + "</div></section>" : "") +
      (p.preco != null ? '<div class="barra-compra" id="barraCompra" hidden><span>' + reais(p.preco) + '</span><button class="bt bt-cheio" id="btAdd2">Adicionar</button></div>' : "");
  }

  function paginaSacola() {
    if (!sacola.itens.length) return '<section class="sac"><h1 class="cat-tit">sacola</h1><p class="vazio">Sua sacola está vazia.</p><p><a class="bt bt-linha" href="#/c/aneis">Ver anéis</a> <a class="bt bt-linha" href="#/c/brincos">Ver brincos</a></p></section>';
    var linhas = sacola.itens.map(function (i) {
      var p = prod(i.id);
      return '<li class="linha"><a href="#/p/' + p.id + '"><img src="' + src(p.imgs[0]) + '" alt=""></a><div><p class="linha-nome">' + esc(p.nome) + "</p>" +
        (i.aro ? '<p class="linha-var">aro ' + i.aro + "</p>" : "") + '<p class="linha-preco">' + reais(p.preco * i.q) + "</p>" +
        '<div class="qtd"><button data-q="-1" data-k="' + i.k + '" aria-label="Diminuir quantidade de ' + esc(p.nome) + '">−</button><span aria-live="polite">' + i.q + '</span><button data-q="1" data-k="' + i.k + '" aria-label="Aumentar quantidade de ' + esc(p.nome) + '">+</button>' +
        '<button class="link" data-rm="' + i.k + '">remover</button></div></div></li>';
    }).join("");
    var sub = subtotal(), emb = sacola.presente ? (C.embalagemPresente || 0) : 0;
    function ent(v, t, d) { return '<label class="escolha"><input type="radio" name="entrega" value="' + v + '"' + (sacola.entrega === v ? " checked" : "") + "><span><strong>" + t + "</strong><br>" + d + "</span></label>"; }
    return '<section class="sac"><h1 class="cat-tit">sacola</h1><ul class="linhas">' + linhas + "</ul>" +
      '<div class="sac-bloco"><label class="escolha"><input type="checkbox" id="presente"' + (sacola.presente ? " checked" : "") + '><span><strong>Embalagem de presente</strong><br>' +
      (C.embalagemPresente != null ? "+ " + reais(C.embalagemPresente) : '<span class="ph">valor a definir</span>') + "</span></label>" +
      '<div id="cartaoBox"' + (sacola.presente ? "" : " hidden") + '><label for="cartaoMsg">Mensagem do cartão (opcional)</label><textarea id="cartaoMsg" rows="2" maxlength="160">' + esc(sacola.cartao) + "</textarea></div></div>" +
      '<div class="sac-bloco"><h2 class="sub">Entrega</h2>' +
      ent("manaus", "Entrega em Manaus", '<span class="ph">valor e prazo a definir</span>') + ent("retirada", "Retirada em Manaus", '<span class="ph">local a definir</span>') +
      ent("correios", "Correios / Melhor Envio", "calculado pelo CEP na loja completa") + "</div>" +
      '<div class="sac-bloco"><h2 class="sub">Cupom</h2><div class="cupom"><label class="so-leitor" for="cupom">Código do cupom</label><input id="cupom" placeholder="código" autocomplete="off"><button class="bt bt-linha" id="btCupom">Aplicar</button></div></div>' +
      '<div class="total"><p><span>Subtotal</span><span>' + reais(sub) + "</span></p>" +
      (sacola.presente ? "<p><span>Embalagem de presente</span><span>" + (C.embalagemPresente != null ? reais(emb) : '<span class="ph">a definir</span>') + "</span></p>" : "") +
      '<p><span>Entrega</span><span class="ph">a calcular</span></p><p class="total-g"><span>Total</span><span>' + reais(sub + emb) + '</span></p><p class="parc">' + parcela(sub + emb) + "</p>" +
      '<button class="bt bt-cheio" id="btFinalizar">Finalizar pedido</button><a class="ver" href="#/">continuar comprando</a></div></section>';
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
  function guiaRoupa() {
    abrirFolha("Tabela de medidas", '<table class="tab"><thead><tr><th>Tamanho</th><th>Busto</th><th>Cintura</th><th>Quadril</th></tr></thead><tbody>' +
      ["P", "M", "G"].map(function (t) { return "<tr><td>" + t + '</td><td class="ph">—</td><td class="ph">—</td><td class="ph">—</td></tr>'; }).join("") +
      '</tbody></table><p class="nota"><span class="ph">medidas a preencher</span> com a tabela de cada peça. Aqui também entra a altura da modelo e o tamanho que ela veste na foto.</p>');
  }
  function folhaPonto(i) {
    var pt = LOOK.pontos[i], p = pt.id && prod(pt.id);
    abrirFolha("Peça da foto", p
      ? '<div class="mini"><img src="' + src(p.imgs[0]) + '" alt=""><div><p class="linha-nome">' + esc(p.nome) + "</p>" + precoHtml(p) + '</div></div><a class="bt bt-cheio" href="#/p/' + p.id + '" data-fechar>Ver a peça</a>'
      : '<p class="linha-nome">' + esc(pt.rotulo) + '</p><p class="nota"><span class="ph">peça a identificar</span>: quando a dona disser qual brinco é, o ponto abre o produto com preço e botão de compra.</p><a class="bt bt-linha" href="#/c/brincos?acab=prateado" data-fechar>Ver brincos prateados</a>');
  }
  function folhaFinalizar() {
    var txt = "Oi! Quero fechar este pedido da Loja Demo:\n" + sacola.itens.map(function (i) { var p = prod(i.id); return "• " + i.q + "x " + p.nome + (i.aro ? " (aro " + i.aro + ")" : "") + ", " + reais(p.preco * i.q); }).join("\n") +
      "\nSubtotal: " + reais(subtotal()) + (sacola.presente ? "\nCom embalagem de presente" + (sacola.cartao ? ' e cartão: "' + sacola.cartao + '"' : "") : "") +
      (sacola.entrega ? "\nEntrega: " + { manaus: "em Manaus", retirada: "retirada em Manaus", correios: "Correios" }[sacola.entrega] : "");
    abrirFolha("Finalizar pedido", '<p>Na loja completa, o pagamento acontece aqui mesmo:</p><ul class="pag"><li>Pix com confirmação na hora</li><li>Cartão parcelado</li><li>Boleto</li></ul>' +
      '<p class="nota">No protótipo ainda não há cobrança. O pedido segue pronto para o WhatsApp:</p><a class="bt bt-cheio" target="_blank" rel="noopener" href="' + wa(txt) + '">Enviar pedido pelo WhatsApp</a>');
  }

  /* ---------- rota ----------
     O endereço (#/...) é só um espelho: a página atual fica em rotaAtual.
     Assim a navegação funciona também onde o endereço não pode mudar (prévia embutida). */
  var rotaAtual = location.hash && location.hash.indexOf("#/") === 0 ? location.hash : "#/";
  function ir(destino) {
    rotaAtual = destino;
    try { if (location.hash !== destino) history.replaceState(null, "", destino); } catch (e) {}
    rota();
  }
  function idProduto() { return rotaAtual.split("/")[2].split("?")[0]; }
  function rota() {
    var h = rotaAtual.replace(/^#\/?/, ""), partes = h.split("?"), cam = partes[0].split("/"), q = {};
    (partes[1] || "").split("&").forEach(function (kv) { if (kv) { var a = kv.split("="); q[a[0]] = decodeURIComponent(a[1] || ""); } });
    var mantem = cam[0] === "c" && app.getAttribute("data-rota") === "c/" + cam[1];
    var html = cam[0] === "c" ? paginaCategoria(cam[1], q) : cam[0] === "p" ? paginaProduto(cam[1]) : cam[0] === "sacola" ? paginaSacola() : paginaInicio();
    app.innerHTML = html; app.setAttribute("data-rota", cam.slice(0, 2).join("/"));
    document.title = (cam[0] === "p" && prod(cam[1]) ? prod(cam[1]).nome + " · " : cam[0] === "c" && CATS[cam[1]] ? CATS[cam[1]] + " · " : cam[0] === "sacola" ? "sacola · " : "") + "Loja Demo";
    if (!mantem) window.scrollTo(0, 0);
    observarBarra();
    if (!folha.hidden) fecharFolha();
  }

  var obs;
  function observarBarra() {
    if (obs) { obs.disconnect(); obs = null; }
    var barra = $("#barraCompra"), bt = $("#btAdd");
    if (!barra || !bt) return;
    if (!("IntersectionObserver" in window)) { barra.hidden = false; return; }
    obs = new IntersectionObserver(function (es) { barra.hidden = es[0].isIntersecting; });
    obs.observe(bt);
  }

  /* ---------- links internos (#/...) ---------- */
  document.addEventListener("click", function (e) {
    var a = e.target.closest('a[href^="#/"]');
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    ir(a.getAttribute("href"));
  });

  /* ---------- cliques ---------- */
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-guia],[data-ponto],[data-par],[data-q],[data-rm],[data-fechar],#btAdd,#btAdd2,#btCupom,#btFinalizar,#abrirMenu");
    if (!t) return;
    if (t.hasAttribute("data-fechar")) { fecharFolha(); return; }
    if (t.dataset.guia === "aro") return guiaAro();
    if (t.dataset.guia === "roupa") return guiaRoupa();
    if (t.dataset.ponto) return folhaPonto(+t.dataset.ponto);
    if (t.dataset.par) { t.dataset.par.split(",").forEach(function (id) { adicionar(id, null); }); aviso('As duas peças estão na sacola. <a href="#/sacola">Ver sacola</a>'); return; }
    if (t.id === "btAdd" || t.id === "btAdd2") {
      var id = idProduto(), p = prod(id), aro = null;
      if (p.cat === "aneis") { var m = $('input[name="aro"]:checked'); if (!m) { aviso("Escolha o aro antes de adicionar."); $(".var").scrollIntoView({ block: "center" }); return; } aro = m.value; }
      adicionar(id, aro); aviso(esc(p.nome) + ' está na sacola. <a href="#/sacola">Ver sacola</a>'); return;
    }
    if (t.dataset.q) { var it = sacola.itens.filter(function (i) { return i.k === t.dataset.k; })[0]; it.q += +t.dataset.q; if (it.q < 1) sacola.itens.splice(sacola.itens.indexOf(it), 1); salvar(); rotaSemRolar(); return; }
    if (t.dataset.rm) { sacola.itens = sacola.itens.filter(function (i) { return i.k !== t.dataset.rm; }); salvar(); rotaSemRolar(); return; }
    if (t.id === "btCupom") return aviso("Cupons entram na loja completa.");
    if (t.id === "btFinalizar") return folhaFinalizar();
    if (t.id === "abrirMenu") return abrirFolha("Menu", '<nav class="menu"><a href="#/" data-fechar>início</a><a href="#/c/roupas" data-fechar>roupas</a><a href="#/c/aneis" data-fechar>anéis</a><a href="#/c/brincos" data-fechar>brincos</a><a href="#/sacola" data-fechar>sacola</a></nav><p class="nota">' + esc(statusTexto()) + "</p>");
  });
  function rotaSemRolar() { var y = window.scrollY; rota(); window.scrollTo(0, y); }
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.name === "aro") { var p = prod(idProduto()), b = $("#btWa"); if (b) b.href = wa(msgProduto(p, t.value)); }
    if (t.id === "presente") { sacola.presente = t.checked; salvar(); rotaSemRolar(); }
    if (t.name === "entrega") { sacola.entrega = t.value; salvar(); }
  });
  document.addEventListener("input", function (e) { if (e.target.id === "cartaoMsg") { sacola.cartao = e.target.value; salvar(); } });

  /* ---------- início ---------- */
  var ig = "https://www.instagram.com/" + C.instagram + "/", w = wa("Oi! Vim pelo site da Loja Demo.");
  $("#topoIg").href = ig; $("#rodapeIg").href = ig; $("#topoWa").href = w; $("#rodapeWa").href = w;
  $("#rodapeBio").textContent = C.bio; $("#statusAtend").textContent = statusTexto();
  window.addEventListener("hashchange", function () { if (location.hash.indexOf("#/") === 0 && location.hash !== rotaAtual) { rotaAtual = location.hash; rota(); } });
  salvar(); rota();
})();
