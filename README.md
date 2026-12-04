# Loja on-line em Django · e-commerce completo para pequena loja

E-commerce sob medida para uma loja de semijoias e roupas que vendia só pelo Instagram e pelo WhatsApp: vitrine, sacola, frete por CEP, pagamento on-line (Pix, cartão e boleto), controle de estoque e painel para a dona administrar tudo sozinha.

Projeto feito por **Carlos Victor** ([@cvictor7](https://github.com/cvictor7)) para uma cliente real de Manaus. Esta é a versão de portfólio: a marca, as fotos e os contatos da cliente foram trocados por **"Loja Demo"** e por imagens ilustrativas.

**Stack:** Python · Django 5.2 · PostgreSQL · Django Admin com tema Unfold · JavaScript puro na vitrine · Mercado Pago / Asaas · Melhor Envio · Resend · Cloudflare R2 · Render

<p align="center">
  <img src="docs/prints/vitrine.png" alt="Vitrine" width="780">
</p>

| Produto | Painel da dona | Celular |
|---|---|---|
| <img src="docs/prints/produto.png" width="320"> | <img src="docs/prints/painel-produtos.png" width="320"> | <img src="docs/prints/celular.png" width="150"> |

---

## O que a loja faz

**Para a cliente**
- Vitrine rápida, com categorias, filtros (por acabamento, por exemplo), página de produto com variação de tamanho/aro e sugestão de "combina com"
- Frete calculado pelo CEP: entrega própria (motoboy, retirada) por faixa de CEP + Correios e transportadoras pelo **Melhor Envio**
- Sacola, cupom de desconto e fechamento do pedido
- Pagamento on-line com **Mercado Pago** (Checkout Pro) ou **Asaas** (Pix, cartão e boleto), e página do pedido para acompanhar o status
- Aviso de cookies (LGPD): Pixel do Meta e Google Analytics só carregam depois do aceite

**Para a dona (painel)**
- Produtos com variações, fotos e coluna **"falta"** (preço, nome, foto, estoque) para saber o que ainda não pode ir ao ar
- Estoque com histórico: toda entrada e saída é um movimento, nada se edita na mão
- Pedidos com status colorido, ações em massa e botão que abre o WhatsApp da cliente com a mensagem pronta
- Cupons (% ou R$, frete grátis, pedido mínimo, validade, limite de usos), "avise-me quando chegar" e relatórios de vendas
- Catálogo automático para o **Instagram Shopping** e o **Google Merchant Center** (`/catalogo/meta.csv`)
- E-mails de pedido pelo **Resend**

---

## Decisões técnicas que eu destaco

- **Estoque à prova de corrida:** `movimentar_estoque` trava a linha no banco (`select_for_update`). Se duas pessoas compram a última peça ao mesmo tempo, só uma compra passa.
- **Preço e frete sempre recalculados no servidor:** o navegador nunca decide o valor do pedido. O preço fica congelado no pedido, então mudar o preço depois não altera pedidos antigos.
- **Reserva de peças:** ao criar o pedido, as peças ficam reservadas por 24 h. Se não for pago, um comando libera o estoque sozinho.
- **Webhooks de pagamento validados:** o status do pagamento é sempre confirmado de novo na API do gateway antes de marcar o pedido como pago.
- **Gateway trocável:** Mercado Pago e Asaas implementam a mesma interface (`pagamentos/gateways/`), escolhida por variável de ambiente.
- **Segurança:** limite de tentativas no login do painel e na criação de pedidos, cabeçalhos de segurança, segredos só em variáveis de ambiente.
- **SEO:** páginas geradas no servidor com título, descrição, prévia de link, dados de produto em JSON-LD e `sitemap.xml`.
- **100 testes automatizados** cobrindo estoque, pedidos, cupons, frete, pagamentos, segurança e vitrine.

---

## Estrutura

```
loja/
  catalogo/     produtos, variações, fotos, estoque, painel e API
  frete/        entrega própria + Melhor Envio
  pedidos/      pedidos, cupons, reservas, e-mails, relatórios e pós-venda
  pagamentos/   Mercado Pago e Asaas (mesma interface) + webhooks
  vitrine/      páginas da loja geradas no servidor (SEO)
  static/       CSS/JS da vitrine e marca do painel
prototipo/      protótipo navegável em HTML/CSS/JS usado na aprovação com a cliente
render.yaml     deploy da demonstração no Render (Blueprint)
```

## Rodar localmente

```bash
cd loja
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # ajuste se quiser; sem DATABASE_URL usa SQLite

python manage.py migrate
python manage.py importar_prototipo --estoque-demo 3 --visiveis
python manage.py createsuperuser
python manage.py runserver
```

Loja em `http://127.0.0.1:8000/` e painel em `http://127.0.0.1:8000/painel/`.

Testes:

```bash
python manage.py test
```

Mais detalhes (frete, pagamentos, fotos no R2, catálogo do Instagram, medição de anúncios e cupons) em [`loja/README.md`](loja/README.md).

---

*As imagens de produto são ilustrações geradas para esta versão de portfólio.*
