# Loja Demo · loja (sistema)

Base da loja de verdade: catálogo, variações (aro/tamanho), fotos, estoque com histórico e painel da dona.
Feito em **Django 5.2 + PostgreSQL**, com painel no Django Admin usando o tema **Unfold**.

> Etapa atual: vitrine, catálogo, estoque, frete, pedidos, pagamento on-line (modo teste) e painel com a marca. Ainda não tem bot. Esses entram nas próximas fases.

## Rodar no seu PC (Windows / PowerShell)

```powershell
cd loja
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# cria o .env a partir do exemplo (UTF-8 sem BOM)
$conteudo = Get-Content .env.example -Raw
[System.IO.File]::WriteAllText("$PWD\.env", $conteudo, (New-Object System.Text.UTF8Encoding $false))

python manage.py migrate
python manage.py importar_prototipo --estoque-demo 3 --visiveis
python manage.py createsuperuser
python manage.py runserver
```

Abra `http://127.0.0.1:8000/` para ver a loja e `http://127.0.0.1:8000/painel/` para o painel.

`--estoque-demo` e `--visiveis` são só para testar. Na loja real, o estoque entra pelo painel e cada produto
fica visível quando tiver preço, nome e foto confirmados.

## O que tem

| Parte | Onde | O que faz |
|---|---|---|
| Produtos | `catalogo/models.py` | Categoria, Produto, Variação, Foto e Movimento de estoque |
| Estoque | `catalogo/servicos.py` | Toda entrada/saída passa por `movimentar_estoque`, que trava a linha (duas compras da última peça: só uma passa) e grava histórico |
| Painel | `catalogo/admin.py` | Lista com foto, preço, estoque e coluna **falta** (preço, nome, foto, estoque). Ações em massa de mostrar/ocultar |
| API | `catalogo/views.py` | `GET /api/produtos/` (filtros `?categoria=` e `?acabamento=`) e `GET /api/produtos/<slug>/`. Só produtos visíveis e com preço |
| Saúde | `/saude/` | Para o monitor avisar se o sistema cair |
| Frete | `frete/` | Junta entrega própria (motoboy, retirada) por faixa de CEP + Correios/transportadoras do Melhor Envio. `GET /api/frete/?cep=69050000&itens=ANEL-NO-ARO16:1` |
| Pedidos | `pedidos/` | `POST /api/pedidos/` cria o pedido: recalcula preço e frete no servidor, separa as peças no estoque e devolve o link do WhatsApp com o pedido escrito. `GET /api/pedidos/<chave>/` para a cliente acompanhar |
| Vitrine | `vitrine/` + `static/vitrine/` | A loja que a cliente vê: mesmo visual do protótipo, com peças, tamanhos e estoque do banco, frete pelo CEP e fechamento do pedido. Escondida do Google até `LOJA_INDEXAVEL=True` |
| Pagamento | `pagamentos/` | Mercado Pago (Checkout Pro) ou Asaas (fatura com Pix, cartão e boleto), escolhido em `PAGAMENTO_GATEWAY`. Página do pedido em `/pedido/<chave>` com "Pagar agora" e andamento. Webhooks validados; o status é sempre confirmado na API do gateway |
| Páginas e SEO | `vitrine/views.py` | Endereços próprios (`/p/<peça>`, `/c/<categoria>`, `/sacola`) gerados no servidor com título, descrição, foto da peça na prévia do link, dados de produto para o Google (JSON-LD) e `sitemap.xml` |
| Marca | `static/marca/` | Logo, ícones, fonte Jost e o CSS do painel |
| Importação | `importar_prototipo` | Carrega os 37 itens do protótipo com fotos, aros e "combina com". Pode rodar de novo sem duplicar |

Regras que o sistema garante:

- produto sem preço não fica visível;
- o estoque não fica negativo, e o número só muda por movimento (nada de editar na mão);
- movimento não se apaga nem se edita: corrige com outro movimento (ajuste).

## Frete

- **Entrega própria** (painel → Frete e entrega): já vêm "Motoboy em Manaus" e "Retirada combinada",
  **desligadas**. A dona coloca valor, prazo, "grátis acima de" e liga. Preço vazio = "valor a combinar".
- **Melhor Envio**: crie conta em `sandbox.melhorenvio.com.br` (testes) ou `melhorenvio.com.br`,
  gere um token com a permissão `shipping-calculate` e preencha `MELHOR_ENVIO_TOKEN` e `CEP_ORIGEM` no `.env`.
  Sem isso, o site oferece só a entrega própria e avisa para chamar no WhatsApp.
- Medidas do pacote: padrão por categoria (semijoia 100 g, 4×12×16 cm; roupa 400 g, 6×22×28 cm),
  com ajuste por produto. Conferir com a caixinha real da loja.
- Se o Melhor Envio cair, a cotação continua com a entrega própria e mostra um aviso. Cotações ficam 30 min em cache.

## Pedidos

- Status: aguardando pagamento → pago → enviado → entregue (sem pular etapa). Cancelar devolve as peças ao estoque.
- Ao criar, as peças ficam **reservadas** por 24 h (painel → Configuração da loja). Pedido não pago depois disso
  é cancelado por `python manage.py liberar_reservas`, que no servidor roda a cada 15 min.
- O preço fica congelado no pedido: mudar o preço do produto depois não altera pedidos antigos.
- Painel: lista com status colorido, ações em massa (pago, enviado, entregue, cancelar) e link "conversar" que
  abre o WhatsApp da cliente com a mensagem iniciada.
- Configuração da loja: WhatsApp oficial, embalagem de presente (vazio = a combinar) e horas de reserva.

## Publicar a demonstração (Render, grátis)

1. Em render.com, entre com o GitHub.
2. **New → Blueprint**, escolha o repositório `loja-ecommerce-django`. O Render lê o `render.yaml` da raiz.
3. Ele pede `DJANGO_SUPERUSER_PASSWORD`: é a senha do painel (usuário `admin`). Use 10+ caracteres.
4. **Apply**. Em uns 5 minutos sai o endereço `https://lojademo-loja.onrender.com` (ou parecido).

Loja em `/`, painel em `/painel/`. Cada `git push` no `main` publica de novo sozinho.

Como a demonstração se comporta:

- `DEMO=True`: ao subir, `preparar_demo` importa o catálogo se o banco estiver vazio, liga as entregas
  de teste e recoloca as fotos do protótipo (o plano grátis apaga arquivos quando o site dorme).
- Foto enviada pelo painel na demonstração **some** quando o site dorme. Na loja real, as fotos vão
  para o Cloudflare R2 (variáveis `R2_*` no `.env.example`).
- Reservas vencidas são liberadas ao abrir a loja ou o painel (no máximo a cada 5 min), porque o
  plano grátis não tem agendador.

## Fotos no Cloudflare R2 (loja real)

Preencha `R2_BUCKET`, `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` e, se tiver,
`R2_DOMINIO_PUBLICO`. Sem `R2_BUCKET`, as fotos ficam na pasta `media/`.

## Catálogo do Instagram / Facebook

- Endereço do catálogo: `https://SEU-DOMINIO/catalogo/meta.csv` (só peças visíveis, com preço e foto).
- No Meta: **Commerce Manager → Catálogo → Fontes de dados → Feed programado**, cole o endereço e escolha
  atualizar a cada hora. Depois, no Instagram, ative as **marcações de produto** nos posts.
- Cada foto ganha uma cópia **JPG** de no mínimo 600 px (o Meta pede JPG/PNG com 500 px ou mais).
  As fotos de brinco atuais têm 486 px e foram ampliadas: com fotos novas e maiores, a qualidade melhora.
- O mesmo arquivo serve para o **Google Merchant Center**.

## Medição de anúncios (Pixel do Meta e Google Analytics 4)

- Painel → Configuração da loja → **Medição de anúncios**: ID do Pixel (Gerenciador de Eventos do Meta) e ID do GA4 (`G-…`).
- Nada carrega antes de a visitante **aceitar o aviso de cookies** (LGPD). Recusou: só cookies necessários.
- Eventos: visita, peça vista, sacola, início do checkout e compra (com gateway: na página do pedido quando
  pago; sem gateway: ao fechar o pedido). Os ids das peças são os mesmos do catálogo do Instagram.
- **Origem da venda:** links com `?utm_source=instagram&utm_medium=story&utm_campaign=natal` (ou clique em
  anúncio do Meta/Google, ou vindo do Instagram) ficam gravados no pedido por 30 dias. Use UTM no link da bio,
  nos stories e nos anúncios para saber o que vende.

## Cupons

Painel → **Cupons**: % ou R$ de desconto nas peças, ou frete grátis; pedido mínimo, período de validade,
limite de usos e "um por cliente" (pelo WhatsApp). A cliente aplica na sacola; o servidor confere de novo ao
fechar o pedido (trava contra estourar o limite). Pedido cancelado devolve o uso do cupom.

## Relatórios

Painel → **Relatórios** (30 dias, 90 dias ou 12 meses): faturamento, ticket médio, quantos pedidos fechados
foram pagos, descontos dados, faturamento por mês, de onde vieram as vendas (UTM), peças mais vendidas e
cupons usados. **Baixar planilha** gera um CSV que abre no Excel (tem dados pessoais: só para a equipe).
Conta como venda o pedido pago, enviado ou entregue.

## Pós-venda automático

`python manage.py lembretes` (a cada 15 min no cron; sem cron, roda sozinho ao abrir a loja/painel):

- **Lembrete de pagamento:** 3 h antes da reserva vencer, um e-mail com o link para pagar.
- **E-mail de pós-venda:** X dias depois de entregue (Configuração da loja), pede foto marcando o Instagram
  e oferece o cupom do pós-venda, se houver.
- **Avise-me:** na peça esgotada, a cliente deixa o e-mail; quando o estoque volta, ela recebe um aviso único.
  Lista em Catálogo → Avise-me.

Só vai para quem deixou e-mail. Cada e-mail sai uma vez só por pedido.

## Avisos por e-mail

- Dona (campo **e-mail para avisos** em Configuração da loja): pedido novo e pagamento confirmado, com link para o painel.
- Cliente (se deixou e-mail): pedido recebido (com link para pagar), pagamento confirmado e pedido enviado (com rastreio).
- Envio pelo **Resend** (API HTTP; o Render grátis bloqueia SMTP): crie conta em resend.com, gere a chave e
  coloque em `RESEND_API_KEY`. Sem domínio verificado, o Resend só entrega para o e-mail da própria conta;
  para mandar para clientes, verifique o domínio da loja e ajuste `DEFAULT_FROM_EMAIL`.
- Falha no envio nunca derruba a venda: fica registrada no log.

## Pagamento on-line

Sem `PAGAMENTO_GATEWAY`, tudo continua como antes: a cliente fecha o pedido e combina o pagamento no WhatsApp.

**Mercado Pago (teste):**
1. mercadopago.com.br/developers → Suas integrações → criar aplicação (Checkout Pro).
2. Em "Credenciais de teste", copie o Access Token para `MP_ACCESS_TOKEN` e use `PAGAMENTO_GATEWAY=mercadopago`.
3. Em Webhooks, cadastre `https://SEU-DOMINIO/api/pagamentos/webhook/mercadopago/` (evento Pagamentos)
   e copie a assinatura secreta para `MP_WEBHOOK_SECRET`.
4. Pague com os cartões de teste do Mercado Pago, usando um comprador de teste.

**Asaas (teste):**
1. Crie conta em sandbox.asaas.com → Integrações → gerar chave (`$aact_hmlg_...`) em `ASAAS_API_KEY`.
2. Use `PAGAMENTO_GATEWAY=asaas`. O checkout passa a pedir CPF (exigência do Asaas).
3. Em Integrações → Webhooks, cadastre `https://SEU-DOMINIO/api/pagamentos/webhook/asaas/`
   com um token de 32+ caracteres e copie o mesmo para `ASAAS_WEBHOOK_TOKEN`.

Segurança: a notificação só diz "olhe o pagamento X"; o sistema consulta o gateway para saber se foi
aprovado e confere o valor. Pagamento que chega depois do pedido cancelado aparece no início do painel
em "pagamentos para conferir".

## Produção: backup e monitoramento

- **Backup diário:** `python manage.py backup_banco` gera um JSON compactado do banco e mantém os últimos
  `BACKUPS_MANTER` (padrão 30). Destino: bucket **privado** `R2_BUCKET_BACKUP` (nunca o bucket público das fotos);
  sem ele, a pasta `backups/`. Restaurar: `migrate` num banco vazio e `python manage.py loaddata ARQUIVO`.
- **Tarefas agendadas (Railway → Cron):**
  - `python manage.py backup_banco` → todo dia às 03:00 (`0 7 * * *` em UTC).
  - `python manage.py liberar_reservas` e `python manage.py lembretes` → a cada 15 min (`*/15 * * * *`). Sem agendador, a loja libera
    sozinha ao ser aberta, no máximo a cada 5 min.
- **Site fora do ar:** UptimeRobot (grátis) monitorando `https://SEU-DOMINIO/saude/` a cada 5 min, com aviso
  por e-mail/WhatsApp. A rota testa também o banco.
- **Erros:** com `SENTRY_DSN`, cada erro do site chega por e-mail com o detalhe técnico. Dados pessoais
  da cliente não são enviados ao Sentry.
- Logs de aviso e erro aparecem no painel do Render/Railway.

## Testes

```powershell
python manage.py test catalogo
```

## Variáveis de ambiente

Veja `.env.example`. Em produção: `DEBUG=False`, `SECRET_KEY` nova, `ALLOWED_HOSTS` com o domínio
e `DATABASE_URL` do PostgreSQL.
