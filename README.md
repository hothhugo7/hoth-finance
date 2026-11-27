# Hoth Finance

**Fechamento financeiro e fluxo de caixa para supermercados, com classificação que aprende e conciliação automática.**

App desktop feito para o dia a dia do financeiro de um supermercado. Ele importa extratos bancários, classifica cada
lançamento no plano de contas, confere as contas a pagar com os pagamentos e entrega a **DRE e a DFC gerenciais** e o
fluxo de caixa sempre atualizados, sem digitação manual. Os dados ficam num **banco SQLite auditável** — a planilha de
Excel que existia antes foi migrada com conferência campo a campo e cenários comparados.

**[▶ Ver a apresentação e testar no navegador](https://hothhugo7.github.io/hoth-finance/)**

> Os nomes de empresa, fornecedores, pessoas e caminhos de rede deste repositório são fictícios.

![Painel](docs/prints/painel.png)

---

## Telas

| DRE Gerencial | DFC (fluxo de caixa realizado) |
|---|---|
| ![DRE](docs/prints/dre.png) | ![DFC](docs/prints/dfc.png) |
| **Histórico de alterações (antes → depois)** | **Entrada com perfis** |
| ![Histórico](docs/prints/historico.png) | ![Entrada](docs/prints/entrada.png) |
| **Contas a pagar conciliadas** | **Lançamentos** |
| ![Contas a Pagar](docs/prints/pagar.png) | ![Lançamentos](docs/prints/lancamentos.png) |
| **Importar extrato** | **Usuários** |
| ![Importar](docs/prints/importar.png) | ![Usuários](docs/prints/usuarios.png) |

## O problema

O fechamento mensal era feito à mão. Era preciso copiar extratos de vários bancos para uma planilha, classificar
centenas de linhas uma a uma, conferir boleto por boleto se cada conta tinha sido paga e remontar o fluxo de caixa.
Isso tomava dias por mês e gerava erros: o mesmo fornecedor caía em contas diferentes, pagamentos ficavam sem
conferência e o fluxo saía desatualizado.

## A solução

| Antes | Com o Hoth Finance |
|---|---|
| Copiar e colar extratos | Arrastar o arquivo (Santander .xlsx, Cora .ofx, relatório da lotérica) |
| Classificar linha a linha | O app propõe a conta e **aprende** com cada correção |
| Conferir pagamento de cada boleto | Conciliação automática com banco, caixa, comprovantes e malote |
| Montar DFC/DRE à mão | Planilha refeita por fórmulas a partir de uma única tabela de lançamentos |
| Fluxo de caixa defasado | Fluxo projetado regenerado a cada importação |

## Principais funções

- **Importação de extratos**: leitores para vários formatos bancários, com detecção de duplicidade e cópia do
  arquivo original.
- **Classificador que aprende**: regras fixas, histórico por fornecedor/contraparte e similaridade de texto. Cada
  proposta mostra a confiança (verde = aplicar, amarelo = revisar).
- **Contas a pagar e conciliação**: cada título é procurado em todos os bancos, em uma sequência de provas, da mais
  forte para a mais fraca: marcas → código + documento → código + valor → comprovante → malote → nome do fornecedor
  → só valor. O resultado é um status claro: pago e conferido, provável, no malote, vencido ou a vencer.
- **Fatura do cartão**: lê o PDF protegido da fatura e troca o débito único do extrato pelas compras, cada uma na
  sua conta.
- **Fluxo de caixa**: entradas e saídas por categoria e por dia (pago na data do pagamento, em aberto no vencimento).
- **Plano de contas editável**: criar, mesclar e reordenar contas e grupos. A DFC e a DRE se refazem sozinhas.
- **DRE e DFC gerenciais**: mês a mês ou acumulado, analítico ou sintético, com detalhe de onde vem cada valor,
  marca de conta zerada fora do padrão, fechamento/reabertura do mês e PDF para reunião. Lançamentos manuais e
  comentários direto no app.
- **Banco de dados auditável (SQLite)**: cada gravação numa transação exclusiva, `integrity_check`, espelho atualizado
  pela API de backup do SQLite e uma cópia por mês fechado. Trava de gravador atômica para uso em pasta de rede.
- **Histórico que não se apaga**: gatilhos do SQLite recusam UPDATE/DELETE no histórico; cada alteração registra
  quem, quando, tela, registro e **antes → depois** só dos campos que mudaram, na mesma transação do dado.
- **Usuários e perfis**: Administrador e Consulta, senha com scrypt + sal, sessão só em memória, bloqueio após
  tentativas erradas. O perfil Consulta recebe 403 em toda rota que não é leitura (bloqueio por método no servidor).
- **Migração planilha → banco com prova**: conferência estrita (tipo + valor, posição a posição) de todas as tabelas,
  regras e indicadores dos 12 meses; 20 cenários (importar, reclassificar, editar dado antigo, fatura, fechar e
  reabrir o mês…) feitos na planilha-cópia e no banco-cópia e comparados; relatório de validação arquivado; troca
  com confirmação, gerada da cópia congelada validada, e caminho de volta.

## Tecnologias

- **Backend**: Python 3.12, FastAPI, Uvicorn
- **Frontend**: React 18 + TypeScript, Vite
- **Desktop**: pywebview (janela nativa) e PyInstaller (instalador)
- **Planilhas e documentos**: openpyxl, xlrd, Excel COM (pywin32), pypdf, msoffcrypto-tool
- **Dados**: SQLite (stdlib), com histórico append-only por gatilhos
- **Testes**: pytest (215 testes)

## Arquitetura

```
frontend/ (React + TS)  ──HTTP──▶  hoth/web/api.py (FastAPI)  ──▶  núcleo em hoth/
                                                                  ├─ leitores.py      extratos de cada banco
                                                                  ├─ classificador.py regras + aprendizado
                                                                  ├─ conciliacao.py   contas a pagar × pagamentos
                                                                  ├─ fatura.py        PDF da fatura do cartão
                                                                  ├─ fluxo.py         fluxo de caixa projetado
                                                                  ├─ dre.py           DRE gerencial
                                                                  ├─ banco/           SQLite: esquema, gravação, histórico,
                                                                  │                   conferência, cenários, troca
                                                                  ├─ acesso.py        usuários, senhas (scrypt), sessões
                                                                  └─ fonte.py         planilha ou banco, mesma interface
```

O app roda só na máquina local (127.0.0.1), dentro de uma janela própria.

## Como rodar

Requisitos: Windows, Python 3.12, Node 20 e Excel (usado para a gravação via COM).

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
.venv\Scripts\python scripts\gerar_demo.py
copy hoth.exemplo.json hoth.json
"Abrir Hoth.bat"
```

Testes:

```bash
.venv\Scripts\python -m pytest tests
```

O `gerar_demo.py` cria em `Demo/` uma planilha com 1.512 lançamentos fictícios e um contas a pagar de exemplo.
O `gerar_demo_banco.py <senha>` gera dela o banco de demonstração (`Demo/Hoth.db`) com usuários fictícios e algumas
alterações no histórico; abra com `python -m hoth.web.servidor --config Demo\hoth_demo_banco.json`.

O guia completo de uso de cada tela está em [docs/GUIA-DE-USO.md](docs/GUIA-DE-USO.md).

## Autor

Desenvolvido por **Hugo Hoth** (Hoth Solutions).
