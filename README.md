# Hoth Finance

**Controladoria financeira para supermercados — do extrato ao resultado do mês.**

**[Apresentação do produto, com as telas principais → hothhugo7.github.io/hoth-finance](https://hothhugo7.github.io/hoth-finance/)**

**[Demonstração: o próprio app no navegador, só leitura e com dados fictícios → hothhugo7.github.io/hoth-finance/app](https://hothhugo7.github.io/hoth-finance/app/)**

![Python 3.12](https://img.shields.io/badge/Python-3.12-1f2227?style=flat-square&logo=python&logoColor=d6d9de)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-1f2227?style=flat-square&logo=fastapi&logoColor=d6d9de)
![React 18](https://img.shields.io/badge/React-18-1f2227?style=flat-square&logo=react&logoColor=d6d9de)
![TypeScript](https://img.shields.io/badge/TypeScript-5-1f2227?style=flat-square&logo=typescript&logoColor=d6d9de)
![SQLite](https://img.shields.io/badge/SQLite-hist%C3%B3rico%20append--only-1f2227?style=flat-square&logo=sqlite&logoColor=d6d9de)
![Testes](https://img.shields.io/badge/pytest-330%20testes-1f2227?style=flat-square&logo=pytest&logoColor=d6d9de)

[![Visão Executiva do Hoth Finance](docs/prints/visao-executiva-1920.webp)](https://hothhugo7.github.io/hoth-finance/)

Aplicativo de desktop em uso diário no financeiro de um supermercado. Reúne extratos bancários, caixa da loja e
relatórios do ERP num **banco de dados SQLite auditável**, aplica o plano de contas da empresa e entrega **DRE e DFC
gerenciais**, indicadores com orçado × realizado e a rotina do dia (boletos, relatórios do mês, malote) — com a regra
oficial de cada número e um histórico de alterações que não pode ser editado nem apagado.

> Todas as telas e dados deste repositório são fictícios: empresa, fornecedores, pessoas, valores e caminhos de rede.
> O site e a demonstração se adaptam ao computador e ao celular: no celular o menu vira gaveta e as tabelas largas
> rolam dentro do próprio quadro, sem empurrar a página.

---

## O produto, por área

| 01 · Visão Executiva e KPIs | 02 · Controladoria |
|---|---|
| ![Orçado × Realizado](docs/prints/orcado-960.webp) | ![DRE Gerencial](docs/prints/dre-960.webp) |
| Faturamento, CMV, EBITDA e maiores despesas com o orçamento ao lado. Orçado × Realizado mostra o desvio do EBITDA mês a mês e projeta o ano; nenhum indicador usa fórmula própria — todos saem da DRE oficial. | DRE e DFC gerenciais mês a mês ou acumuladas, em R$ ou % do faturamento. Um clique na conta abre os lançamentos, os valores digitados e os ajustes que formam o número. Orçamento previsto por conta e mês. |
| **03 · Rotina do dia** | **04 · Dados que se explicam** |
| ![Contas a Pagar do dia](docs/prints/pagar-960.webp) | ![Histórico de alterações](docs/prints/historico-960.webp) |
| Contas a Pagar alimentado só pelo relatório do ERP: em aberto é o que falta pagar, o que saiu do relatório foi pago. Relatórios do mês viram propostas para a DRE; o malote da lotérica reconhece o retorno sozinho. | Cada gravação guarda quem, quando, o antes, o depois e o motivo. Perfil Consulta vê tudo e não altera nada — bloqueado no servidor, não só na tela. |

<details>
<summary><b>Mais telas</b> — todos os KPIs, setores, relatórios do mês, malote, orçamento, DFC e tema claro</summary>

| Evolução Financeira | Contas e Despesas |
|---|---|
| ![Evolução Financeira](docs/prints/evolucao-960.webp) | ![Contas e Despesas](docs/prints/despesas-960.webp) |
| **Caixa** | **Cash Flow Forecasting** |
| ![Caixa](docs/prints/caixa-960.webp) | ![Cash Flow Forecasting](docs/prints/forecast-960.webp) |
| **Desempenho por setor** | **Relatórios do mês** |
| ![Desempenho por setor](docs/prints/setores-960.webp) | ![Relatórios do mês](docs/prints/central-960.webp) |
| **Malote da lotérica** | **Orçamento** |
| ![Malote](docs/prints/malote-960.webp) | ![Orçamento](docs/prints/orcamento-960.webp) |
| **DFC** | **Tema claro** |
| ![DFC](docs/prints/dfc-960.webp) | ![Visão Executiva no tema claro](docs/prints/visao-executiva-claro-960.webp) |

</details>

## Arquitetura

```mermaid
flowchart LR
  subgraph E[Entradas]
    E1["Extratos<br/>Santander .xlsx · Cora .ofx"]
    E2["Caixa da loja"]
    E3["Relatórios do ERP<br/>contas a pagar · Curvas ABC · CFOP"]
    E4["Fatura do cartão e<br/>comprovantes .pdf"]
  end
  subgraph H["Hoth Finance — desktop, só em 127.0.0.1"]
    UI["Interface<br/>React 18 · TypeScript · Vite"]
    API["API local<br/>FastAPI · Uvicorn · pywebview"]
    N["Núcleo<br/>leitores · classificação · conciliação<br/>DRE · DFC · fluxo · setores · fechamento"]
    DB[("SQLite<br/>histórico append-only<br/>espelho · cópia por mês fechado")]
    UI <--> API
    API --> N
    N <--> DB
  end
  subgraph S[Saídas]
    S1["DRE e DFC gerenciais"]
    S2["KPIs · Orçado × Realizado"]
    S3["Contas a pagar do dia · malote"]
    S4["PDF e Excel para a reunião"]
  end
  E --> N
  N --> S
```

| Pasta | O que tem |
|---|---|
| `hoth/leitores.py` | um leitor por formato de extrato, com detecção de duplicidade |
| `hoth/classificador.py` | regras fixas, histórico por fornecedor e similaridade de texto; aprende com cada correção |
| `hoth/conciliacao.py` | contas a pagar × pagamentos, da prova mais forte à mais fraca |
| `hoth/dre.py`, `resultados.py`, `caixa.py` | DRE, DFC, geração de caixa e indicadores pela regra oficial |
| `hoth/central.py`, `setores.py` | relatórios do mês e desempenho por setor a partir das Curvas ABC |
| `hoth/cp_dia.py` | contas a pagar do dia, só pelo relatório do ERP |
| `hoth/banco/` | SQLite: esquema, gravação, histórico, conferência, cenários e troca |
| `hoth/acesso.py` | usuários, senhas (scrypt), sessões e bloqueio após tentativas erradas |
| `frontend/` | as 37 telas e abas em React + TypeScript (`frontend/src/pages`) |

## Decisões de engenharia

- **Histórico que não se apaga.** Cada alteração registra quem, quando, tela, registro e **antes → depois** só dos
  campos que mudaram, na mesma transação do dado. Gatilhos do SQLite recusam `UPDATE` e `DELETE` na tabela de
  histórico ([`hoth/banco/esquema.py`](hoth/banco/esquema.py)).
- **Gravação segura em pasta de rede.** Trava de gravador → `BEGIN EXCLUSIVE` → alteração → linha de auditoria →
  `COMMIT` → `integrity_check` → espelho pela API de backup do SQLite; uma cópia por mês fechado
  ([`hoth/banco/gravar.py`](hoth/banco/gravar.py)).
- **Conciliação em camadas.** Cada boleto é procurado em todos os bancos, no caixa, nos comprovantes, nas faturas e
  nos malotes — da prova mais forte à mais fraca, parando na primeira que decide. Cada lançamento é usado uma vez
  só — um título, ou vários do mesmo fornecedor quando a soma bate — e o resultado guarda a prova ([`hoth/conciliacao.py`](hoth/conciliacao.py)).
- **Migração planilha → banco com prova.** Conferência estrita (tipo + valor) de todas as tabelas, e DRE, DFC e
  geração de caixa recalculadas dos dois lados pelas mesmas funções do app. Cada operação de gravação (importar,
  reclassificar, alterar mês fechado, orçamento, DRE Manual, fatura, fechar e reabrir o mês…) é feita na
  planilha-cópia e no banco-cópia e comparada ([`hoth/banco/conferir.py`](hoth/banco/conferir.py),
  [`cenarios.py`](hoth/banco/cenarios.py)).
- **Contas a pagar sem manutenção.** A tela do dia lê só o relatório do ERP: em aberto é o que falta pagar; o que saiu
  do relatório foi pago. Não há marcação para manter à mão ([`hoth/cp_dia.py`](hoth/cp_dia.py)).
- **Perfis no servidor.** Administrador grava; Consulta recebe 403 em todo método que não é leitura. Senha com scrypt
  e sal, sessão só em memória, bloqueio após tentativas erradas ([`hoth/acesso.py`](hoth/acesso.py)).
- **Abre pronto para trabalhar.** Tela de abertura enquanto o servidor local sobe; a interface pede estado e plano de
  contas em paralelo ([`frontend/src/App.tsx`](frontend/src/App.tsx)).

## Como rodar a demonstração

Sem instalar nada: [a demonstração no navegador](https://hothhugo7.github.io/hoth-finance/app/) é o mesmo frontend,
compilado em modo demonstração (`npm run build:vitrine`), com as respostas do servidor gravadas sobre o banco fictício
por [`scripts/gravar_demo_app.py`](scripts/gravar_demo_app.py). Para rodar o app inteiro na sua máquina:

Requisitos: Windows, Python 3.12 e Node 20 (o Excel só é usado quando a fonte de dados é a planilha).

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..

# dados fictícios: planilha (janeiro a novembro) e o banco de demonstração com usuários, orçamento,
# Curvas ABC por setor, relatórios do mês, contas a pagar do dia e malotes
.venv\Scripts\python scripts\gerar_demo_banco.py <senha-para-o-usuário-de-demonstração>

# abrir no navegador em http://127.0.0.1:8799
.venv\Scripts\python -m hoth.web.servidor --config Demo\hoth_demo_banco.json --sem-navegador --porta 8799
```

Os prints de `docs/prints/` saem da própria demonstração, com o Edge em modo headless controlado pelo protocolo de
depuração (sem dependências extras); a captura para se alguma tela mostrar erro ou um caminho do computador:

```bash
.venv\Scripts\python scripts\capturar_prints.py --url http://127.0.0.1:8799 --senha <a mesma senha>
```

O guia de uso de cada tela está em [docs/GUIA-DE-USO.md](docs/GUIA-DE-USO.md).

## Testes

```bash
.venv\Scripts\python -m pytest tests
```

330 testes: leitores, classificação, conciliação, DRE/DFC, fechamento, banco e histórico, perfis de acesso, a
demonstração (dado em cada tela nova e números coerentes entre as telas), a captura dos prints e o próprio site.

## Autor

Desenvolvido por **Hugo Hoth** (Hoth Solutions).
