/* Loja Demo · protótipo v2 · catálogo lido dos prints do Instagram (13/11/2026)
   preco: valor que aparece no print. null = não aparece em nenhum print.
   prov: true = nome provisório (descrição do que se vê na foto; o print não traz o nome).
   combina: sugestão do protótipo para o "combine com"; a dona define as duplas no painel. */
window.PRODUTOS = [
  // ---------- ANÉIS (fotos da própria Loja Demo, preço no print) ----------
  { id: "anel-no",        cat: "aneis", nome: "Anel nó cravejado",   prov: true, preco: 183.90, acab: "dourado", imgs: ["anel-no"],        combina: "brinco-raios" },
  { id: "anel-elos",      cat: "aneis", nome: "Anel elos",           prov: true, preco: 183.90, acab: "dourado", imgs: ["anel-elos"],      combina: "brinco-corrente-perola" },
  { id: "anel-laco",      cat: "aneis", nome: "Anel laço cravejado", prov: true, preco: 208.90, acab: "dourado", imgs: ["anel-laco"],      combina: "brinco-ondas" },
  { id: "anel-perola",    cat: "aneis", nome: "Anel pérola",         prov: true, preco: 208.90, acab: "dourado", imgs: ["anel-perola"],    combina: "brinco-flor-perola" },
  { id: "anel-solitario", cat: "aneis", nome: "Anel solitário",      prov: true, preco: 130.90, acab: "dourado", imgs: ["anel-solitario"], combina: "brinco-flor-folhas" },
  { id: "anel-coracao",   cat: "aneis", nome: "Anel coração",        prov: true, preco: 95.90,  acab: "dourado", imgs: ["anel-coracao"],   combina: "brinco-coracao-liso" },

  // ---------- BRINCOS · dourados ----------
  { id: "brinco-ondas",               cat: "brincos", nome: "Brinco ondas",               prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-ondas"],               combina: "anel-laco" },
  { id: "brinco-leque",               cat: "brincos", nome: "Brinco leque vazado",        prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-leque"] },
  { id: "brinco-relevo",              cat: "brincos", nome: "Brinco relevo",              prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-relevo"] },
  { id: "brinco-gota-texturizada",    cat: "brincos", nome: "Brinco gota texturizada",    prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-gota-texturizada", "brinco-gota-texturizada-2"] },
  { id: "brinco-flor-folhas",         cat: "brincos", nome: "Brinco flor com ponto de luz", prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-flor-folhas"],       combina: "anel-solitario" },
  { id: "brinco-coracao-texturizado", cat: "brincos", nome: "Brinco coração texturizado", prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-coracao-texturizado"] },
  { id: "brinco-flor-perola",         cat: "brincos", nome: "Brinco flor com pérola",     prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-flor-perola"],         combina: "anel-perola" },
  { id: "brinco-gota-fosca",          cat: "brincos", nome: "Brinco gota fosca",          prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-gota-fosca"] },
  { id: "brinco-raios",               cat: "brincos", nome: "Brinco raios cravejado",     prov: true, preco: 119.90, acab: "dourado", imgs: ["brinco-raios"],               combina: "anel-no" },
  { id: "brinco-gotas-duplas",        cat: "brincos", nome: "Brinco gotas duplas",        prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-gotas-duplas"] },
  { id: "brinco-coracao-liso",        cat: "brincos", nome: "Brinco coração liso",        prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-coracao-liso"],        combina: "anel-coracao" },
  { id: "brinco-corrente-perola",     cat: "brincos", nome: "Brinco correntes com pérola", prov: true, preco: 119.90, acab: "dourado", imgs: ["brinco-corrente-perola"],    combina: "anel-elos" },
  { id: "brinco-botao",               cat: "brincos", nome: "Brinco botão texturizado",   prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-botao"] },
  { id: "brinco-concha",              cat: "brincos", nome: "Brinco coração frisado",     prov: true, preco: 99.90,  acab: "dourado", imgs: ["brinco-concha"] },
  { id: "brinco-oval-vazado",         cat: "brincos", nome: "Brinco oval vazado",         prov: true, preco: 109.90, acab: "dourado", imgs: ["brinco-oval-vazado"] },

  // ---------- BRINCOS · prateados ----------
  { id: "brinco-virginia",      cat: "brincos", nome: "Brinco Virgínia",            prov: false, preco: 179.90, acab: "prateado", imgs: ["brinco-virginia"] },
  { id: "brinco-asa",           cat: "brincos", nome: "Brinco asa cravejado",       prov: true, preco: 109.90, acab: "prateado", imgs: ["brinco-asa"] },
  { id: "brinco-onda-vazada",   cat: "brincos", nome: "Brinco onda vazada",         prov: true, preco: 109.90, acab: "prateado", imgs: ["brinco-onda-vazada"] },
  { id: "brinco-martelado",     cat: "brincos", nome: "Brinco martelado",           prov: true, preco: 99.90,  acab: "prateado", imgs: ["brinco-martelado"] },
  { id: "brinco-perola-halo",   cat: "brincos", nome: "Brinco pérola com halo",     prov: true, preco: 109.90, acab: "prateado", imgs: ["brinco-perola-halo"] },
  { id: "brinco-gota-prata",    cat: "brincos", nome: "Brinco gota",                prov: true, preco: 149.90, acab: "prateado", imgs: ["brinco-gota-prata"] },
  { id: "brinco-cuff-quadrado", cat: "brincos", nome: "Ear cuff zircônias quadradas", prov: true, preco: 139.90, acab: "prateado", imgs: ["brinco-cuff-quadrado"] },
  { id: "brinco-arco-organico", cat: "brincos", nome: "Brinco arco orgânico",       prov: true, preco: 119.90, acab: "prateado", imgs: ["brinco-arco-organico"] },
  { id: "brinco-flor-zirconias", cat: "brincos", nome: "Brinco flor de zircônias",  prov: true, preco: 119.90, acab: "prateado", imgs: ["brinco-flor-zirconias"] },
  { id: "brinco-ponto-de-luz",  cat: "brincos", nome: "Brinco ponto de luz",        prov: true, preco: 69.90,  acab: "prateado", imgs: ["brinco-ponto-de-luz"] },
  { id: "brinco-kit-redondo",   cat: "brincos", nome: "Kit 5 pares ponto de luz redondo",  prov: true, preco: 119.90, acab: "prateado", imgs: ["brinco-kit-redondo"] },
  { id: "brinco-kit-quadrado",  cat: "brincos", nome: "Kit 5 pares ponto de luz quadrado", prov: true, preco: 119.90, acab: "prateado", imgs: ["brinco-kit-quadrado"] },

  // ---------- ROUPAS (só aparecem na grade do perfil: sem nome, sem preço, foto pequena) ----------
  { id: "top-tomara-que-caia", cat: "roupas", nome: "Top tomara que caia preto", prov: true, preco: null, imgs: ["editorial-pb"] },
  { id: "look-preto",          cat: "roupas", nome: "Conjunto preto",            prov: true, preco: null, imgs: ["look-preto-2", "look-preto-1", "look-preto-3"], baixa: true },
  { id: "blusa-renda",         cat: "roupas", nome: "Blusa de renda amarela",    prov: true, preco: null, imgs: ["blusa-renda"], baixa: true },
  { id: "blusa-preta",         cat: "roupas", nome: "Blusa preta decote V",      prov: true, preco: null, imgs: ["blusa-preta"], baixa: true }
];

/* Pontos do "compre o look" na foto editorial (posição em % da foto). */
window.LOOK = {
  img: "editorial-pb",
  pontos: [
    { x: 41.5, y: 21.5, rotulo: "Brinco da foto", id: null },           // peça ainda não identificada no catálogo
    { x: 52, y: 60, rotulo: "Top tomara que caia preto", id: "top-tomara-que-caia" }
  ]
};
