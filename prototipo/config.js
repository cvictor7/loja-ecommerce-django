/* Loja Demo · protótipo v2 · dados editáveis da loja
   Tudo que está com "EXEMPLO" ou null precisa ser confirmado com a dona. */
window.CONFIG = {
  versao: "lojademo-prototipo-v2",
  nome: "Loja Demo",
  whatsapp: "5592900000000",          // do link da bio (wa.me/5592900000000). DDD 69: confirmar
  instagram: "lojademo",
  bio: "loja on-line | manaus, am",   // texto da bio do Instagram
  atendimento: { dias: [1, 2, 3, 4, 5], abre: 10, fecha: 18, texto: "seg. a sex., 10h às 18h" },
  fuso: "America/Manaus",

  parcelas: 3,                         // EXEMPLO: número de parcelas sem juros a confirmar
  parcelasExemplo: true,               // true = mostra o aviso "exemplo" ao lado
  embalagemPresente: null,             // valor em reais; null = "valor a definir"
  arosExemplo: [12, 14, 16, 18, 20],   // EXEMPLO: aros disponíveis a confirmar
  tamanhosRoupa: null                  // ex.: ["P","M","G"]; null = "a confirmar"
};
