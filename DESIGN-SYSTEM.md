# Hoth Solutions — Design System

> O padrão visual e de interação do **Hoth Finance** e de tudo o que leva a marca Hoth Solutions.
> Toda tela nova, gráfico ou relatório segue este documento. Na dúvida entre "mais bonito" e "mais fácil de conferir",
> vence o mais fácil de conferir.
>
> Fonte da verdade no código: `frontend/src/styles.css` (tokens e componentes), `frontend/src/components/`
> (`ui.tsx`, `Grafico.tsx`, `GraficoBarras.tsx`, `GraficoCaixa.tsx`, `Demo.tsx`, `Periodo.tsx`).
> Se este texto e o código divergirem, corrija um dos dois na mesma entrega.

---

## 1. Essência

**Grafite e prata.** A Hoth é uma ferramenta de controladoria para quem fecha o mês, confere números e explica resultado
numa reunião. Ela deve parecer um instrumento de precisão: sóbria, corporativa, silenciosa. Não é um painel de
marketing nem um aplicativo de consumo.

Três palavras guiam cada decisão:

| | O que significa na prática |
|---|---|
| **Confiável** | Um indicador, uma regra oficial de cálculo. O número da tela é o da planilha. Estimativa sempre aparece com o nome "estimativa", "tendência" ou "a provisionar". Nada é inventado. |
| **Legível** | O valor é o protagonista. A cor só aparece quando carrega significado (melhorou, piorou, alerta). O resto é cinza. |
| **Discreto** | Movimento curto e suave, sem enfeite. Nada pisca, conta, gira ou chama atenção sem motivo. |

### Princípios

1. **Dado antes de decoração.** Se um elemento não ajuda a ler ou conferir um número, ele sai.
2. **Neutro por padrão, cor com intenção.** Verde e vermelho só para melhora e piora. Âmbar para alerta. Todo o resto em grafite, prata e na paleta neutra dos gráficos.
3. **Conferível.** Todo número agregado leva ao que o forma: um clique abre a conta, o mês ou os lançamentos.
4. **Ver × manusear.** Dashboards (**Ver KPI's**) só mostram. Telas de trabalho (DFC, Cash Flow Forecasting, Contas a Pagar, Lançamentos) são onde se edita. Uma tela não faz as duas coisas.
5. **Um período para tudo.** O filtro De/até é global (`Periodo.tsx`): trocar numa tela vale para as outras.
6. **Seguro ao gravar.** Toda gravação mostra o que vai mudar, pede confirmação quando é sensível (mês fechado, duplicado), exige motivo e deixa histórico.

---

## 2. Marca

- **Símbolo:** o "H" em degradê prata (`#eef0f3 → #a9afb7 → #6d737b`), com uma seta de gráfico discreta. Fica sempre sobre fundo escuro.
- **Logotipo:** `HOTH` em caixa alta, espaçamento largo (6 px) e degradê prata; abaixo, `SOLUTIONS` / `FINANCE` em 9 px, espaçamento de 5 px, cor `--mudo`.
- **O menu lateral é escuro nos dois temas**, porque o logo prateado só funciona no escuro.
- Em impressão, o logo aparece discreto, em cinza, no canto do cabeçalho (ver §10).
- Nunca: logo colorido, com sombra forte, esticado ou sobre fundo claro sem a faixa escura.

---

## 3. Cores

Todas as cores são **tokens CSS** definidos em `:root`. Nunca use hexadecimal solto num componente. O tema claro
redefine os mesmos nomes em `[data-tema="claro"]`.

### 3.1 Superfícies e texto

| Token | Escuro | Claro | Uso |
|---|---|---|---|
| `--fundo` | `#07080a` | `#d5d9df` | fundo da aplicação |
| `--superficie` | `#0e1013` | `#e2e5e9` | menu lateral, campos |
| `--cartao` | `#14161a` | `#e9ebee` | blocos, cards, células de tabela |
| `--cartao-2` | `#1f2227` | `#dcdfe4` | botão ativo, hover forte, barra de lote |
| `--borda` | branco 10% | `#c2c8d0` | divisórias |
| `--borda-forte` | branco 22% | `#868f9b` | contorno de foco, separação de resultado |
| `--grade` | branco 6,5% | grafite 9% | linhas de gráfico e de tabela |
| `--faixa` | branco 4% | grafite 5% | realce de período, hover leve |
| `--texto` | `#f6f7f9` | `#0b0d10` | valores, títulos |
| `--texto-2` | `#d0d4da` | `#2b313a` | texto corrente, contas |
| `--mudo` | `#9da4af` | `#4b5461` | rótulos, legendas, notas |
| `--prata` | `#d6d9de` | `#2b313a` | destaque neutro, foco |
| `--serie` | `#e6e9ed` | `#15181d` | linha e barra principal dos gráficos ("branco Hoth") |
| `--primario` | degradê branco → prata | degradê grafite | botão primário (uma ação por tela) |

### 3.2 Significado (o único lugar com cor "forte")

| Token | Escuro | Claro | Quando usar |
|---|---|---|---|
| `--ok` | `#4fd08c` | `#0a6638` | melhorou, favorável, conferido |
| `--erro` | `#ff7f71` | `#a02116` | piorou, desfavorável, vencido, saldo negativo |
| `--alerta` | `#f2bd4e` | `#744a00` | precisa de atenção, pendência (sem ser erro) |
| `--*-fundo` | 13% do tom | 11–14% | fundo de selo e etiqueta |

**Regra de leitura (inegociável):**

- **Receita e resultado:** subir é verde, cair é vermelho.
- **Despesa:** é lida pelo tamanho. Gastar mais é "+" em **vermelho**; gastar menos é "−" em **verde**. O sinal mostra o que aconteceu com o gasto, não o sinal contábil.
- **Desvio do orçado:** realizado − orçado, com sinal. Como a despesa entra negativa, **positivo é sempre favorável**.
- **Prejuízo que diminui é melhora** (variação calculada sobre o |anterior|).
- Sem % quando a base e o valor têm sinais opostos (ex.: EBITDA orçado negativo e realizado positivo). Mostre só R$.
- Valor negativo comum (uma despesa numa tabela) **não** fica vermelho. Vermelho só em resultado negativo, vencido ou piora.

### 3.3 Paleta dos gráficos (neutra e discreta)

Oito tons apagados, que convivem com o grafite. Use na ordem, um por categoria, e sempre o **mesmo tom para a mesma
categoria** em todas as telas (ex.: Fornecedores = `--cor-1` em Contas e Despesas e no mês a mês).

| Token | Escuro | Claro | Leitura |
|---|---|---|---|
| `--cor-1` | `#8aa3c2` | `#4b6a92` | azul aço |
| `--cor-2` | `#c39c8c` | `#9a6553` | argila |
| `--cor-3` | `#92b49c` | `#4f7a5c` | sálvia |
| `--cor-4` | `#c9b585` | `#8a7133` | areia |
| `--cor-5` | `#7fb0b4` | `#3f7a7e` | petróleo claro |
| `--cor-6` | `#a99cc4` | `#665a86` | lavanda |
| `--cor-7` | `#b9bb8a` | `#6c6e3a` | oliva |
| `--cor-8` | `#b3a69a` | `#6f6257` | taupe |

Setores fixos: Mercado `--cor-1`, Açougue `--cor-2`, Hortifrúti `--cor-3`, Padaria `--cor-4` (`CORES_SETOR`).
Na cascata e na variação: entrada/subida em sálvia (`--cor-3`), saída/descida em argila (`--cor-2`), totais em `--serie`.

---

## 4. Tipografia

- **Família:** Segoe UI (a do Windows), com `system-ui` de reserva. Código e IDs em Consolas / Cascadia Mono.
- **Números sempre tabulares** (`font-variant-numeric: tabular-nums lining-nums`): colunas de valores alinham pela vírgula.
- Escala (compacta, de ferramenta de trabalho):

| Uso | Tamanho | Peso |
|---|---|---|
| Título da página (`h1`) | 22 px | 600, `letter-spacing −0.015em` |
| Valor de card (`.metrica-valor`) | 20 px | 500 |
| Cabeçalho de bloco (`.bloco-cab`) | 13 px | 600 |
| Texto corrente | 13,5 px | 400 |
| Conta em tabela | 12,5 px | 400 |
| Rótulo, legenda, nota | 11–12 px | 400–500, cor `--mudo` |
| Cabeçalho de tabela | 10,5 px | 500, CAIXA ALTA, `letter-spacing 0.05em` |

- **Nomes em caixa normal.** O plano de contas vem em MAIÚSCULAS; na tela passa por `bonito()` ("FORNECEDOR EM GERAL"
  → "Fornecedor em geral"). Siglas continuam maiúsculas (CLT, INSS, FGTS, ICMS, DAS, ISS, EBITDA…). Só apresentação:
  o dado na planilha não muda.

---

## 5. Forma, espaço e grade

- **Raio:** `--raio: 8px` (blocos, cards, tabelas). Botões e campos com 6–7 px. Selos e etiquetas em pílula (999 px).
- **Sem sombra** nos blocos (`--sombra: none`): a separação é feita por borda de 1 px. Sombra só em sobreposições (gaveta, modal, menu suspenso, borda de coluna fixa).
- **Página:** `padding 22px 28px 40px`, largura máxima de 1480 px, `gap` de 14 px entre blocos.
- **Cards de métrica (`.grade-metricas`):** grade colada com divisória de 1 px (`gap: 1px` sobre `--borda`), formando um painel único. 4 ou 5 por linha (`.grade-quatro`, `.grade-cinco`). Abaixo de 1100 px, 2 por linha.
- **Blocos (`.bloco`):** cabeçalho (`.bloco-cab`) com título à esquerda e contexto/ação à direita em `--mudo`; corpo; nota de rodapé (`.form-nota`) explicando a regra do número.
- **Duas colunas:** `.grade-dash` (1 : 1) e `.grade-despesas` (1,45 : 1, gráfico largo + ranking).

---

## 6. Componentes

### 6.1 Métrica (card de KPI)
Rótulo curto · **valor** · detalhe de uma linha (variação, % ou contexto). Valores em forma curta (`R$ 8,62 mi`,
`R$ 646 mil`). Tom `erro` só para o valor que é problema (vencidas, geração negativa). O valor **não conta** ao aparecer:
só esmaece (`.numero-surge`, ver §8).

### 6.2 Botões
- `.botao` — padrão: fundo `--cartao`, borda; hover só clareia a borda.
- `.botao.primario` — degradê prata; **no máximo um por tela** (a ação principal: Gravar, Confirmar, Importar).
- `.botao.discreto` — sem borda, `--mudo`; ações secundárias e de ícone (Abrir tudo, Recolher, Excel).
- `.perigo` — texto ou fundo `--erro`, só para excluir.

### 6.3 Segmentos (`.segmentos`)
Grupo de opções mutuamente exclusivas (Mensal/Acumulado, R$/%, Entradas/Saídas, abas pequenas de ranking). O ativo fica
em fundo claro. Use no lugar de caixas de marcar quando há 2 a 6 estados.

### 6.4 Filtro de período (`FiltroPeriodo`)
De/até + atalhos (Último mês, trimestres, semestres, Ano) + o selo discreto "todas as telas". Atalhos que passam do
último mês fechado não aparecem. Mês aberto vem marcado "(em aberto)".

### 6.5 Demonstrativos (DRE, DFC) — `.demo` + `useDemoTabela`
O componente mais importante para conferência.

- **Toda célula tem fundo opaco.** Os realces (linha, coluna, resultado, seleção) são camadas por cima (`--tom-linha`,
  `--tom-col`, `--realce-*`). Assim a coluna fixa nunca deixa ver os números que passam por baixo.
- **Fixos:** nome da conta à esquerda (300 px, sem quebra, nome completo no título), cabeçalho no topo, **Total e %** à direita.
- **Hierarquia:** grupo (600, seta que gira ao abrir, selo com o número de contas) → conta (12,5 px, recuo de 40 px,
  código em `--mudo`) → **resultado** (faixa clara, marca de 2 px em `--serie` à esquerda, 650).
- **Régua:** a linha e o mês sob o mouse ou o cursor ficam realçados.
- **Teclado:** ↑ ↓ ← → movem; → / ← abrem e fecham o grupo; Enter = clique; Home/End = 1º mês / Total; Esc limpa.
- **Leitura no rodapé:** "conta · mês · valor · % no período".
- **Clique leva à origem:** na DRE, a conta abre o detalhe (e um mês da conta abre só aquele mês); na DFC, abre os Lançamentos filtrados.

### 6.6 Gaveta (painel lateral)
Para detalhar sem sair da tela: conta da DRE, produto do setor, lançamento. Entra pela direita (0,25 s), fundo escurecido
atrás, fecha com Esc ou clique fora. Largura `clamp(380px, 36vw, 580px)`. Cabeçalho com código e contexto em `--mudo`
e o nome; corpo com métricas, histórico e ações.

### 6.7 Ranking (`Ranking`)
Posição · nome (com detalhe em `--mudo`) · barra fina (fio de 4 px) · valor. Até 10 a 15 itens. Clicável (`aoAbrir`)
quando há detalhe.

### 6.8 Selos e etiquetas
- `.selo` (pílula âmbar) — contagem de pendências no menu.
- `.selo-alerta` — "Alerta" em produto ou setor. Não explica: o alerta só aparece e é explicado na reunião.
- `.selo-origem` — "manual", "ajuste", contorno fino.
- `.etiqueta` — ponto de 6 px + texto (situação de título, classificação).

### 6.9 Modal de confirmação
Para ações irreversíveis ou sensíveis: o que vai acontecer, em uma frase; a consequência (backup, histórico); Voltar /
Confirmar.

---

## 7. Dados e números

- **Formato brasileiro:** `R$ 1.234,56`; percentual com uma casa (`7,5%`); datas `dd/mm/aaaa` ou `Jan/26`.
- **Sinal de menos tipográfico** (`−`, U+2212) na tela; negativo como `−R$ 40,45` (o sinal antes do R$).
- **Forma curta nos cards e rótulos** (`R$ 8,62 mi`, `R$ 646 mil`); **valor cheio nas tabelas** e nas dicas.
- **"—" para vazio ou zero** em tabela, nunca `0,00` repetido.
- Toda tela diz a **base** do número: "pela data do pagamento", "mesma regra da aba DRE", "média de jul–set (estimativa)".
- Período anterior de comparação = mesmo tamanho, imediatamente antes (jul–set × abr–jun).

---

## 8. Movimento

Movimento serve para **orientar** (de onde veio, o que mudou), nunca para enfeitar.

| Aprovado | Duração | Classe |
|---|---|---|
| Barras crescendo da base ("prédio sendo construído") | 0,55 s, escalonado 55 ms | `.barra-anima` |
| Linha e área preenchendo da esquerda | 0,75 s | `.revela-anima` |
| Fios e barras finas crescendo | 0,6 s | `.fio i` |
| Arcos da rosca desenhando | 0,8 s | `.arco-anima` |
| Rótulos e pontos surgindo depois do gráfico | 0,3 s | `.rotulo-anima` |
| Página, cards, blocos, linhas surgindo (opacidade + 6 px) | 0,3–0,45 s | `surge`, `aparece` |
| Valor do card esmaecendo ao aparecer | 0,45 s | `.numero-surge` |
| Gaveta entrando pela direita | 0,25 s | `.gaveta` |
| Seta do grupo girando | 0,18 s | `.demo-seta` |
| Globo de partículas "respirando" (Setores) | contínuo, muito lento | `Globo` |

Curva padrão: `cubic-bezier(0.22, 0.9, 0.3, 1)` (sai rápido, assenta suave).

**Proibido:**
- **Números contando** (count-up). Cansam a vista e dão tontura. O valor aparece pronto.
- Piscar, pulsar, chacoalhar, confete, transições longas (> 0,8 s) em elementos de leitura.
- Animar tabelas grandes inteiras: só as primeiras linhas surgem em escalonamento.

**Sempre:** respeitar `prefers-reduced-motion` (tudo desliga) e desligar toda animação na impressão.

---

## 9. Gráficos

Todos são SVG próprios, sem biblioteca, no mesmo sistema (`Grafico`, `Colunas`, `ColunasEmpilhadas`, `ColunasLinha`,
`VariacaoLinha`, `Rosca`, `IndiceDuplo`, `Cascata`, `SaldoTendencia`, `CurvaAbc`, `Participacao`, `Ranking`).

| Pergunta | Gráfico |
|---|---|
| Como evoluiu mês a mês? | linha suave com área em degradê (`Grafico`, `area`) |
| Cresceu ou caiu contra o mês anterior? | `VariacaoLinha`: curva em torno do zero, área verde acima e vermelha abaixo |
| Quanto e com que margem? | `ColunasLinha`: colunas em branco Hoth com degradê + linha de margem arredondada flutuando |
| Do que é composto? | `Rosca`: anel externo = atual, anel interno em degradê = anterior, centro com o total |
| Composição ao longo do tempo | `ColunasEmpilhadas` (total sobre a barra, período em destaque) |
| Como o saldo chega ao fim? | `Cascata` (sobe/desce a partir do anterior, totais em `--serie`) |
| Real × previsto | real cheio, previsto/orçado **tracejado** em `--mudo` |
| Tendência e projeção | tracejado, numa faixa marcada "tendência" |

Regras:
- Eixo e grade em `--grade`/`--mudo`, 10–11 px; linha do zero em `--borda-forte`.
- Rótulo de valor curto (`semRS`: "646 mil") sobre a barra ou no último ponto; o valor cheio vai para a dica.
- **Dica (tooltip)** ao lado da barra, nunca cortada no topo do bloco; mostra o nome do mês por extenso e todas as séries.
- Período selecionado em destaque (`faixa`), meses fora ficam apagados (38%).
- Linhas suaves (`curva`), traço de 1,3–1,6 px, pontos de 2,3 px.
- Sem pizza "de padaria", 3D, gradientes coloridos ou sombras. Sem gráfico de dispersão quando ele não responde a uma pergunta.

---

## 10. Impressão e exportação

- **Relatório impresso (DRE):** preto e branco, A4 paisagem, logo discreto, cabeçalhos e totais em **negrito**,
  texto em preto profundo, sem cor de significado (sinais e negrito fazem o papel).
- **Excel exportado:** no estilo da planilha "Hoth – Fechamento Financeiro": faixa de título, grupos, logo
  horizontal, números com formato brasileiro.
- Na impressão somem menu, filtros, gaveta, avisos e toda animação.

---

## 11. Linguagem

- **Português do Brasil, direto, de quem fecha o caixa.** "O que saiu do caixa", "a pagar", "vencidas", "pago provável".
- Título curto + subtítulo que diz o período e a regra: *"Janeiro a setembro de 2026 · pela data do pagamento"*.
- **Notas de rodapé explicam o número** (regra, fonte, o que fica de fora), em uma ou duas frases.
- Estimativa sempre nomeada: "estimado", "tendência", "a provisionar", "média de jul–set".
- Botões no infinitivo ou substantivo curto: "Gravar correção", "Importar contas a pagar", "Ver KPI's".
- Erro diz o que fazer: *"09/2026 já está fechado. Confirme para alterar mesmo assim."*
- Termos em inglês só quando são o nome do módulo: **Cash Flow Forecasting**, **KPI's**.

---

## 12. Acessibilidade e conforto

- Contraste: texto principal ≥ 7:1, rótulos ≥ 4,5:1 nos dois temas (o tema claro usa tons fechados de propósito).
- Foco visível em prata (`:focus-visible`); tabelas navegáveis pelo teclado.
- Cor nunca é o único sinal: variação também tem "+" / "−"; alerta também tem o selo escrito.
- Alvos de clique ≥ 28 px de altura; linhas de tabela com 7–9 px de respiro.
- `prefers-reduced-motion` respeitado em tudo.

---

## 13. O que não fazer

- Cor fora dos tokens; vermelho/verde para algo que não é piora/melhora.
- Fórmula alternativa para um indicador que já tem regra oficial (EBITDA, geração de caixa, DFC…).
- Dado inventado ou estimativa sem rótulo.
- Números contando, animação longa, enfeite sem função.
- Texto sobreposto: célula fixa com fundo transparente, dica cortada, rótulo sobre rótulo.
- Nomes em MAIÚSCULAS do plano de contas direto na tela.
- Dashboard que também edita, ou tela de trabalho cheia de gráfico.
- Tela principal poluída com histórico/log (eles moram em Configurações).

---

## 14. Checklist de uma tela nova

- [ ] Usa só tokens (`var(--…)`) e funciona nos temas escuro e claro.
- [ ] Período vem do filtro global (se for tela de análise).
- [ ] Cada número tem a regra dita (subtítulo ou nota) e bate com a fonte oficial.
- [ ] Verde/vermelho seguem a regra de leitura (despesa pelo tamanho).
- [ ] Todo agregado leva ao detalhe (gaveta, mês, lançamentos).
- [ ] Nada sobreposto ao rolar; células fixas com fundo opaco.
- [ ] Movimento só dos aprovados; números sem contagem; `reduced-motion` ok.
- [ ] Nomes em caixa normal; valores no formato brasileiro com "−".
- [ ] Gravação com prévia, confirmação quando sensível, motivo e histórico.
- [ ] Conferida em 1366×768 (a tela do escritório) e na impressão, se imprime.
