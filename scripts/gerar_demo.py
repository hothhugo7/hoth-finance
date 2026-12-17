"""Gera a planilha de demonstração com dados fictícios (Demo/Fechamento Financeiro Exemplo 2026.xlsx).

    .venv\\Scripts\\python.exe scripts\\gerar_demo.py

Usa o plano de contas de Demo/estrutura.json e inventa lançamentos de janeiro a novembro: vendas diárias,
fornecedores, folha, impostos e despesas fixas. Os lançamentos saem sempre iguais (semente fixa); os boletos do
contas a pagar ficam em volta do dia em que o script roda, para a tela do dia ter o que mostrar.

Também monta os relatórios fictícios do ERP usados pela demonstração (Curva ABC por setor e entrada por CFOP).
"""
import datetime as dt
import io
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from hoth.estrutura import Banco, Conta, Estrutura, Grupo  # noqa: E402
from hoth.modelo import GeradorPlanilha  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from hoth.titulos import NOME_ARQUIVO, ArquivoTitulos, Carteira  # noqa: E402

DEMO = RAIZ / "Demo"
ANO, MESES = 2026, 11

FORNECEDORES = [  # (código, nome, conta, valor médio por compra, compras por mês): ~75% das vendas, perto do CMV
    ("00101", "DISTRIBUIDORA ALFA LTDA", "FORNECEDOR EM GERAL", 4200, 24),
    ("00102", "PANIFICADORA BOM GRAO", "FORNECEDOR DA PADARIA", 1300, 18),
    ("00103", "LATICINIOS SERRA AZUL", "FORNECEDOR DE LATICINIOS", 2600, 18),
    ("00104", "FRIGORIFICO VALE VERDE", "FORNECEDOR DE AÇOUGUE", 5100, 18),
    ("00105", "BEBIDAS RIO CLARO", "FORNECEDOR DE BEBIDAS", 3800, 15),
    ("00106", "HORTIFRUTI DO CAMPO", "FORNECEDOR DE HORTIFRUTI", 1700, 30),
    ("00107", "ATACADO CENTRAL", "FORNECEDOR EM GERAL", 6900, 12),
]
SALDO_INICIAL = {"Santander": 148000, "Cora": 21000, "Caixa Loja": 6500, "Santander CDB": 120000}  # em 1º de janeiro
FIXAS = [  # (descrição, conta, valor, dia)
    ("ALUGUEL - IMOBILIARIA EXEMPLO", "ALUGUEL IMÓVEL", 9500, 5),
    ("ENERGIA ELETRICA - CONCESSIONARIA", "ENERGIA ELÉTRICA", 7200, 12),
    ("AGUA E ESGOTO - SANEAMENTO", "ÁGUA E ESGOTO", 980, 15),
    ("CONTABILIDADE EXEMPLO", "CONTABILIDADE", 1800, 10),
    ("SISTEMA DE GESTAO", "SISTEMA (SISTEMA E GESTÃO)", 650, 10),
    ("INTERNET FIBRA", "INTERNET E DADOS", 320, 20),
    ("FOLHA DE PAGAMENTO", "SALÁRIOS (CLT)", 48000, 5),
    ("FGTS", "FGTS (CLT)", 3900, 7),
    ("INSS - GPS", "INSS (CLT)", 10600, 20),
    ("DAS - SIMPLES NACIONAL", "DAS - SIMPLES NACIONAL", 21000, 20),
    ("PROLABORE SOCIO A", "PROLABORE SÓCIO A", 6000, 5),
    ("PROLABORE SOCIO B", "PROLABORE SÓCIO B", 6000, 5),
    ("TARIFA PACOTE DE SERVICOS", "DESPESAS BANCÁRIAS", 189, 1),
]
PESO_DIA = [0.92, 0.85, 0.88, 0.95, 1.12, 1.38, 0.90]  # seg..dom


def estrutura() -> Estrutura:
    d = json.loads((DEMO / "estrutura.json").read_text(encoding="utf-8"))
    bancos = [Banco(**{**b, "saldo_inicial": SALDO_INICIAL.get(b["nome"], b["saldo_inicial"])}) for b in d["bancos"]]
    return Estrutura([Grupo(**g) for g in d["grupos"]], [Conta(**c) for c in d["contas"]], bancos,
                     empresa="SUPERMERCADO EXEMPLO LTDA", ano=ANO)


def documento(sorteio: int, mes: int) -> str:
    """Número do documento fictício: mês + 0 + sequência de 3 dígitos tirada do sorteio. Curto, não forma por acaso
    trechos de números reais que a varredura do repositório procura; o sorteio é o mesmo de antes (os outros dados
    da demonstração não mudam)."""
    return f"{mes:02d}0{sorteio % 1000:03d}"


def lancamentos(rnd: random.Random) -> list[dict]:
    lancs = []

    def add(banco, data, desc, valor, conta, doc=""):
        lancs.append({"id": f"DEMO-{len(lancs) + 1:05d}", "banco": banco, "data": data, "descricao": desc,
                      "documento": doc, "valor": round(valor, 2), "conta": conta, "origem": "Demonstração",
                      "referencia": "", "observacao": "", "importado_em": None})

    for mes in range(1, MESES + 1):
        dia = dt.date(ANO, mes, 1)
        sazonal = 1 + 0.04 * (mes in (3, 5, 10)) - 0.03 * (mes == 2)
        while dia.month == mes:
            venda = 19500 * PESO_DIA[dia.weekday()] * sazonal * rnd.uniform(0.9, 1.1)
            add("Santander", dia, "RECEBIMENTO CARTOES - ADQUIRENTE", venda * 0.68, "RECEITA DE VENDAS DE MERCADORIA")
            add("Caixa Loja", dia, "VENDAS EM DINHEIRO", venda * 0.22, "RECEITA DE VENDAS DE MERCADORIA")
            add("Cora", dia, "PIX RECEBIDOS", venda * 0.10, "RECEITA DE VENDAS DE MERCADORIA")
            dia += dt.timedelta(days=1)
        for cod, nome, conta, media, vezes in FORNECEDORES:
            for _ in range(vezes):
                d = dt.date(ANO, mes, rnd.randint(1, 28))
                banco = rnd.choice(["Santander", "Santander", "Cora", "Caixa Loja"])
                add(banco, d, f"PAGTO BOLETO {cod} - {nome}", -media * rnd.uniform(0.7, 1.3), conta,
                    documento(rnd.randint(100000, 999999), mes))
        for desc, conta, valor, d in FIXAS:
            add("Santander", dt.date(ANO, mes, d), desc, -valor * rnd.uniform(0.97, 1.03), conta)
        add("Santander", dt.date(ANO, mes, 25), "APLICACAO CDB", -15000, "APLICAÇÃO")
        add("Santander CDB", dt.date(ANO, mes, 25), "APLICACAO CDB", 15000, "APLICAÇÃO")
    return sorted(lancs, key=lambda l: (l["data"], l["banco"]))


def carteira(lancs: list[dict], rnd: random.Random, hoje: dt.date) -> Carteira:
    """Títulos do RET: os boletos já pagos saíram do RET (no_ret "Não"); os do dia, os atrasados e os próximos estão em
    aberto. O main grava como "Importação RET", como se tivesse sido importado hoje de manhã."""
    c = Carteira()

    def titulo(cod, nome, conta, venc, valor, doc, pago=False):
        c.titulos.append({"id": f"T{len(c.titulos) + 1:04d}", "codigo": cod, "fornecedor": f"{cod} - {nome}",
                          "documento": doc, "parcela": "1", "duplicata": doc, "compra": venc - dt.timedelta(days=21),
                          "vencimento": venc, "valor": round(valor, 2), "banco_ret": "SANTANDER" if pago else "",
                          "cobranca": "BOLETO", "conta": conta, "no_ret": "Não" if pago else "Sim",
                          "baixa_ret": venc if pago else None, "primeira_importacao": venc - dt.timedelta(days=20),
                          "ultima_vez_ret": venc if pago else hoje})

    nomes = {f[0]: f for f in FORNECEDORES}
    for l in lancs:
        if l["documento"] and l["data"].month >= 9:
            cod = l["descricao"].split()[2]
            titulo(cod, nomes[cod][1], nomes[cod][2], l["data"], -l["valor"], l["documento"], pago=True)

    def boleto(venc, pago=False):
        cod, nome, conta, media, _ = rnd.choice(FORNECEDORES)
        titulo(cod, nome, conta, venc, media * rnd.uniform(0.6, 1.3), documento(rnd.randint(100000, 999999), venc.month),
               pago)

    for _ in range(4):
        boleto(hoje)
    for _ in range(2):
        boleto(hoje, pago=True)
    for atraso in (2, 5, 9):
        boleto(hoje - dt.timedelta(days=atraso))
    for dias in (3, 4, 6):                   # pagos na última semana (saíram do RET): voltaram do malote
        boleto(hoje - dt.timedelta(days=dias), pago=True)
    for i in range(1, 31):
        d = hoje + dt.timedelta(days=i)
        if d.weekday() < 5:
            for _ in range(rnd.randint(1, 3) if i <= 7 else rnd.randint(0, 2)):
                boleto(d)
    c.categorias = [{"codigo": cod, "fornecedor": nome, "categoria": "MERCADORIA", "atualizado_em": hoje}
                    for cod, nome, *_ in FORNECEDORES]
    c.entradas = [{"id": f"E{i:03d}", "data": hoje + dt.timedelta(days=i),
                   "descricao": "Recebimento previsto de vendas",
                   "valor": round(19500 * PESO_DIA[(hoje + dt.timedelta(days=i)).weekday()], 2), "forma": "Vendas"}
                  for i in range(1, 32)]
    return c


# Curva ABC fictícia: (código, produto, un., setor, venda média no mês, margem)
PRODUTOS = [
    ("1001", "ALCATRA BOVINA", "KG", "acougue", 21400, 0.27), ("1002", "PICANHA BOVINA", "KG", "acougue", 18900, 0.24),
    ("1003", "FRANGO INTEIRO CONGELADO", "KG", "acougue", 16200, 0.19), ("1004", "COSTELA BOVINA", "KG", "acougue", 12800, 0.29),
    ("1005", "LINGUICA TOSCANA", "KG", "acougue", 9600, 0.31), ("1006", "CARNE MOIDA PATINHO", "KG", "acougue", 11300, 0.26),
    ("2001", "BANANA NANICA", "KG", "hortifruti", 7400, 0.34), ("2002", "TOMATE ITALIANO", "KG", "hortifruti", 8100, 0.12),
    ("2003", "BATATA LAVADA", "KG", "hortifruti", 6200, 0.28), ("2004", "CEBOLA", "KG", "hortifruti", 4300, 0.30),
    ("2005", "ALFACE CRESPA", "UN", "hortifruti", 2900, 0.41), ("2006", "MACA GALA", "KG", "hortifruti", 5600, 0.33),
    ("3001", "PAO FRANCES", "KG", "padaria", 19800, 0.46), ("3002", "PAO DE QUEIJO", "KG", "padaria", 6100, 0.44),
    ("3003", "BOLO DE FUBA", "UN", "padaria", 3200, 0.48), ("3004", "ROSCA DOCE", "UN", "padaria", 2700, 0.45),
    ("4001", "ARROZ TIPO 1 5KG", "UN", "mercado", 38500, 0.14), ("4002", "FEIJAO CARIOCA 1KG", "UN", "mercado", 21700, 0.16),
    ("4003", "OLEO DE SOJA 900ML", "UN", "mercado", 15400, 0.11), ("4004", "CAFE TORRADO 500G", "UN", "mercado", 24900, 0.15),
    ("4005", "ACUCAR CRISTAL 5KG", "UN", "mercado", 14200, 0.13), ("4006", "LEITE INTEGRAL 1L", "UN", "mercado", 27300, 0.10),
    ("4007", "REFRIGERANTE COLA 2L", "UN", "mercado", 22600, 0.22), ("4008", "CERVEJA LATA 350ML", "UN", "mercado", 31800, 0.18),
    ("4009", "SABAO EM PO 1KG", "UN", "mercado", 11900, 0.21), ("4010", "PAPEL HIGIENICO 12 ROLOS", "UN", "mercado", 13600, 0.19),
    ("4011", "MACARRAO ESPAGUETE 500G", "UN", "mercado", 8700, 0.24), ("4012", "MOLHO DE TOMATE 340G", "UN", "mercado", 6400, 0.26),
    ("4013", "DETERGENTE 500ML", "UN", "mercado", 5200, 0.23), ("4014", "BISCOITO RECHEADO 140G", "UN", "mercado", 7900, 0.28),
    ("4015", "IOGURTE NATURAL 170G", "UN", "mercado", 6800, 0.25), ("4016", "QUEIJO MUSSARELA", "KG", "mercado", 17200, 0.20),
]
ESCALA_CURVA = 1.37  # a soma da curva geral fica perto do faturamento do mês
TIPOS_CURVA = {"geral": "curva_geral", "acougue": "curva_acougue", "hortifruti": "curva_hortifruti", "padaria": "curva_padaria"}


def _xlsx(titulo: str, linhas: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = titulo[:31]
    for l in linhas:
        ws.append(l)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _itens_curva(mes: int) -> list[tuple]:
    """(código, produto, un., setor, quantidade, venda, CMV) do mês, da maior venda para a menor."""
    rnd = random.Random(ANO * 100 + mes)
    itens = []
    for cod, nome, un, setor, venda, margem in PRODUTOS:
        alvo = venda * ESCALA_CURVA * rnd.uniform(0.88, 1.12) * (1 + 0.04 * (mes == 10))
        m = margem * rnd.uniform(0.9, 1.1)
        if cod == "2002" and mes == 11:
            m = -0.06          # tomate vendido abaixo do custo em novembro: aparece como alerta para a reunião
        preco = round({"KG": rnd.uniform(9, 62), "UN": rnd.uniform(3, 28)}[un], 2)
        qtde = round(alvo / preco) if un == "UN" else round(alvo / preco, 3)   # unidade inteira; quilo com 3 casas
        v = round(qtde * preco, 2)
        itens.append((cod, nome, un, setor, qtde, v, round(v * (1 - m), 2)))
    return sorted(itens, key=lambda i: -i[5])


def curva_abc(mes: int) -> dict[str, tuple[str, bytes]]:
    """As 4 Curvas ABC do mês no formato do RET ({tipo da central: (nome do arquivo, conteúdo)}). A geral tem todos os
    produtos; açougue, hortifrúti e padaria, só os seus — com os mesmos números, como o ERP exporta."""
    itens = _itens_curva(mes)
    nomes = {"geral": "Geral", "acougue": "Açougue", "hortifruti": "Hortifruti", "padaria": "Padaria"}
    saida = {}
    for papel, tipo in TIPOS_CURVA.items():
        sel = [i for i in itens if papel == "geral" or i[3] == papel]
        total, acum = sum(i[5] for i in sel), 0.0
        linhas = [["Curva ABC"], ["Pos.", "Código", "Produto", "Un.", "Qtde", "Venda R$", "%", "Acumulada", "*", "CMV R$",
                                  "Lucro R$", "%", "Margem", "Venda", "", ""]]
        for pos, (cod, nome, un, _, qtde, v, cmv) in enumerate(sel, 1):
            acum += v
            classe = "A" if acum / total <= 0.8 else "B" if acum / total <= 0.95 else "C"
            lucro = round(v - cmv, 2)
            linhas.append([pos, cod, nome, un, qtde, v, f"{v / total:.2%}", f"{acum / total:.2%}", classe, cmv, lucro,
                           f"{lucro / total:.2%}", f"{lucro / v:.2%}", v, None, None])
        linhas.append([None, None, None, None, None, round(total, 2)] + [None] * 10)
        saida[tipo] = (f"Curva ABC {nomes[papel]}.xlsx", _xlsx(f"Curva Abc - {nomes[papel]}", linhas))
    return saida


def cfop_entradas(mes: int) -> tuple[str, bytes]:
    """Entrada de notas por CFOP (revenda 1102/1403/2102 e uso e consumo 1407), no formato do RET. As compras de
    revenda ficam perto de 79% da venda da Curva ABC do mês, como o CMV da DRE."""
    rnd = random.Random(ANO * 1000 + mes)
    alvo = 0.79 * sum(i[5] for i in _itens_curva(mes)) * rnd.uniform(0.98, 1.02)
    linhas = [["Entrada de notas por CFOP"], ["Emissão", "Nota", "Fornecedor", "Total Nota"]]
    for cfop, peso in ((1102, 0.72), (1403, 0.22), (2102, 0.06), (1407, 0.01)):
        linhas.append(["C.F.O.P.:", None, cfop])
        notas = [(rnd.choice(FORNECEDORES), rnd.uniform(0.6, 1.4)) for _ in range(max(3, round(25 * peso)))]
        k = alvo * peso / sum(f[3] * u for f, u in notas)
        for (cod, nome, _conta, media, _vezes), u in notas:
            d = dt.date(ANO, mes, rnd.randint(1, 28))
            linhas.append([d.strftime("%d/%m/%Y"), str(rnd.randint(10000, 99999)), f"{cod} - {nome}",
                           round(media * u * k, 2)])
    linhas.append(["Centro de custo"])
    return "Entrada por CFOP.xlsx", _xlsx("CFOP", linhas)


def planilha_simples(titulo: str, mes: int) -> bytes:
    """Relatório que a central só arquiva (balancete, contas pagas): basta ser uma planilha."""
    return _xlsx(titulo, [[titulo], ["Mês", f"{mes:02d}/{ANO}"], ["Dados fictícios de demonstração"]])


ORCAMENTO = {  # conta: valor orçado por mês (saídas negativas, como no realizado); perto do realizado médio, para o
    # desvio do EBITDA oscilar em torno de zero
    "FATURAMENTO - VENDAS REALIZADAS": 610000, "CUSTO DO PRODUTO VENDIDO (FORNECEDOR)": -481000,
    "DAS - SIMPLES NACIONAL": -21500, "SALÁRIOS (CLT)": -48000, "INSS (CLT)": -10500, "FGTS (CLT)": -3900,
    "PROLABORE SÓCIO A": -6000, "PROLABORE SÓCIO B": -6000, "ENERGIA ELÉTRICA": -7000, "ALUGUEL IMÓVEL": -9500,
    "ÁGUA E ESGOTO": -1000, "CONTABILIDADE": -1800, "COPA E COZINHA": -1800,
    "TARIFAS DE MÁQUININHAS REDE": -2700, "TARIFAS DE MÁQUININHAS CIELO": -2100,
}


def main(pasta: Path = DEMO, hoje: dt.date | None = None) -> Path:
    hoje = hoje or dt.date.today()
    rnd = random.Random(2026)
    lancs = lancamentos(rnd)
    vendas = {m: sum(l["valor"] for l in lancs if l["data"].month == m and l["valor"] > 0
                     and l["conta"] == "RECEITA DE VENDAS DE MERCADORIA") for m in range(1, MESES + 1)}
    dre_manual = [{"ano": ANO, "mes": m, "conta": "FATURAMENTO - VENDAS REALIZADAS", "valor": round(v, 2)}
                  for m, v in vendas.items()]
    # Saídas são negativas, como nos lançamentos. Contas da DRE que vêm de relatório (CMV pela entrada por CFOP, copa pela ficha, tarifas pelos extratos das
    # maquininhas): preenchidas até outubro; novembro fica para os Relatórios do mês proporem.
    rdre = random.Random(7)
    for m in range(1, MESES):
        v = vendas[m]
        for conta, valor in (("CUSTO DO PRODUTO VENDIDO (FORNECEDOR)", -v * rdre.uniform(0.785, 0.805)),
                             ("COPA E COZINHA", -1800 * rdre.uniform(0.85, 1.15)),
                             ("CARTÃO DE CRÉDITO (TARIFAS)", -95 * rdre.uniform(0.8, 1.2)),
                             ("PROLABORE SÓCIO A", -6000), ("PROLABORE SÓCIO B", -6000),
                             ("PROLABORE SÓCIO C", 0), ("PROLABORE SÓCIO D", 0),
                             ("TARIFAS DE MÁQUININHAS REDE", -v * 0.68 * 0.55 * 0.0118),
                             ("TARIFAS DE MÁQUININHAS CIELO", -v * 0.68 * 0.45 * 0.0112)):
            dre_manual.append({"ano": ANO, "mes": m, "conta": conta, "valor": round(valor, 2)})
    orcamento = [{"ano": ANO, "mes": m, "conta": conta, "valor": valor}
                 for conta, valor in ORCAMENTO.items() for m in range(1, 13)]
    agora = dt.datetime(ANO, MESES, 30, 17, 0)
    auditoria = [[agora, "Demonstração", "Planilha gerada com dados fictícios", len(lancs), "", ""]]
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / "Fechamento Financeiro Exemplo 2026.xlsx"
    # meses fechados: até setembro; o gerador do banco fecha outubro e novembro fica em fechamento
    GeradorPlanilha(estrutura()).gerar(destino, lancamentos=lancs, ajustes=[], orcamento=orcamento, saldos=[],
                                       auditoria=auditoria, meses_fechados=MESES - 2, dre_manual=dre_manual)
    ArquivoTitulos(pasta / NOME_ARQUIVO, pasta / "BKP").gravar(carteira(lancs, random.Random(hoje.toordinal()), hoje),
                                                               "Importação RET", "dados fictícios")
    print(f"{len(lancs)} lançamentos fictícios -> {destino}")
    return destino


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEMO)
