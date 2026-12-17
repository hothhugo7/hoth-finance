export class ErroApi extends Error {
  constructor(msg: string, public status = 0) { super(msg); }
}

async function req<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  const r = import.meta.env.MODE === "vitrine"
    ? await (await import("./vitrine")).pedir(caminho, opcoes)      // demonstração: respostas gravadas, nada grava
    : await fetch(caminho, { cache: "no-store", ...opcoes });
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* resposta sem JSON */
    }
    if (r.status === 401 && !caminho.startsWith("/api/sessao")) window.dispatchEvent(new Event("hoth:sem-sessao"));
    throw new ErroApi(msg, r.status);
  }
  return r.json() as Promise<T>;
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export interface Estado {
  empresa: string;
  ano: number;
  planilha: string;
  planilha_aberta: string;
  fonte?: "banco" | "planilha";
  lancamentos: number;
  pendentes: number;
  pendentes_valor: number;
  bancos: { banco: string; lancamentos: number; ultima_data: string | null }[];
  ultima_importacao: [string, string, string, number, string, string] | null;
  backups: number;
  rascunho_plano: number;
}

export interface Resultados {
  ano: number;
  meses: { mes: number; faturamento: number; impostos: number; cmv: number; margem: number; despesas: number;
    ebitda: number; lucro: number; orcado: number }[];
  despesas_contas: { conta: string; valores: number[] }[];
}

export interface AjusteDre { ano: number; mes: number; conta: string; tipo: string; valor: number; motivo: string }

export interface PainelAjustes {
  ano: number;
  meses_fechados: number;
  contas: { nome: string; codigo: string; grupo: string; grupo_nome: string; saida: boolean; manual: boolean }[];
  ajustes: AjusteDre[];
  bases: Record<string, number[]>;
  assinatura: string;
}

export interface LinhaOrcamento { ano: number; mes: number; conta: string; valor: number }

export interface PainelOrcamento {
  ano: number;
  meses_fechados: number;
  contas: PainelAjustes["contas"];
  orcamento: LinhaOrcamento[];
  realizado: Record<string, number[]>;
  assinatura: string;
}

export interface Dfc {
  ano: number;
  ultimo_mes: number;
  meses_fechados: number;
  grupos: { codigo: string; nome: string; natureza: string; valores: number[]; contas: { conta: string; codigo: string; valores: number[] }[] }[];
  total: number[];
  bancos: { banco: string; tipo: string; inicial: number[]; final: number[]; movimento: number[]; informado: (number | null)[] }[];
  sem_classificacao: number[];
  conta_invalida: number[];
}

export interface IndicadorSetor { produtos: number; venda: number; cmv: number; lucro: number; margem: number | null; qtde: Record<string, number> }
export interface AlertaSetor {
  id: string; tipo: string; regra: string; codigo: string; produto: string; setor: string; un: string; qtde: number;
  venda: number; cmv: number | null; lucro: number; classe: string; estado: string;
}
export interface ProdutoSetor {
  codigo: string; produto: string; un: string; setor: string; qtde: number; venda: number; cmv: number | null; lucro: number;
  margem: number | null; classe: string; classe_controle: string; alertas: string[];
}
export interface HistoricoProduto {
  periodo: string; produto: string; un: string; setor: string; qtde: number; venda: number; cmv: number | null; lucro: number; margem: number | null;
  classe: string; alertas: string[]; regras: string[]; posicao_setor: number; produtos_setor: number; part_setor: number | null; part_loja: number | null;
}
export interface ConferenciaSetores {
  periodo: string; estado: "FINAL" | "BLOQUEADO"; bloqueios: string[];
  fontes: Record<string, { nome: string; sha256: string; produtos: number }>;
  total: IndicadorSetor; indicadores: Record<string, IndicadorSetor>;
  conciliacao: { controle: string; geral: number; setores: number; diferenca: number; ok: boolean }[];
  divergencias: { setor: string; codigo: string; campo: string; setorial: unknown; geral: unknown }[];
  lucro_x_venda_menos_cmv: number; abc_diferente_do_controle: number; alertas: AlertaSetor[];
}
export interface PeriodoSetores extends ConferenciaSetores {
  processado_em: string; produtos: ProdutoSetor[];
  comparacao: { periodo_anterior: string | null;
    setores: Record<string, { venda_anterior: number; lucro_anterior: number; cmv_anterior?: number; margem_anterior: number | null; variacao_venda: number | null }>;
    produtos: Record<string, { venda_anterior: number | null; qtde_anterior: number | null; setor_anterior: string | null; margem_anterior: number | null }>;
    so_no_anterior?: { codigo: string; produto: string; setor: string; venda_anterior: number }[] };
}

export interface ContaDre { conta: string; codigo: string; valores: number[]; orcado: number[]; origem: "manual" | "lancamentos"; meses_com_ajuste: number[] }
export type LinhaDre =
  | { tipo: "grupo"; codigo: string; nome: string; natureza: string; base: boolean; valores: number[]; orcado: number[]; contas: ContaDre[] }
  | { tipo: "resultado"; nome: string; valores: number[]; orcado: number[] };
export interface Dre { ano: number; empresa: string; meses_fechados: number; linhas: LinhaDre[] }
export interface ItemDre {
  id?: string;
  tipo: "lancamento" | "manual" | "ajuste"; mes: number; data?: string; descricao: string; valor: number; banco?: string;
  origem?: string; documento?: string; observacao?: string; motivo?: string; conta: boolean; motivo_fora: string;
}
export interface DetalheDre { conta: string; codigo: string; manual: boolean; meses: number[]; total: number; por_mes: Record<string, number>; itens: ItemDre[]; fecha: boolean; soma_itens: number }

type Mensal = number[];
export interface PainelCaixa {
  realizado: {
    ano: number; ultimo_mes: number; meses_fechados: number;
    recebimentos: Mensal; saidas_operacionais: Mensal; repasses: Mensal; retiradas: Mensal; investimentos: Mensal; outros: Mensal;
    movimentacoes: Mensal; geracao_operacional: Mensal; geracao_caixa: Mensal; variacao: Mensal; total_dfc: Mensal;
    saldo_inicial: number; saldo_final: Mensal;
    bancos: { banco: string; tipo: string; inicial: Mensal; final: Mensal }[];
    grupos: { codigo: string; nome: string; natureza: string; valores: Mensal }[];
  };
  projetado: {
    hoje: string; meses_base: number[]; media: Record<string, number>; saldo_atual: number; mes_saldo: number; tendencia_saldo: number[];
    provisoes: { conta: string; categoria: string; media: number }[];
    meses: { ano: number; mes: number; corrente: boolean; ja_pago: number; ja_recebido: number; programado: number; entradas_lancadas: number;
      por_categoria: Record<string, number>; saida_media: number; a_provisionar: number; recebimento_tendencia: number; geracao_tendencia: number }[];
    semanas: { inicio: string; fim: string; programado: number; titulos: number; entradas_lancadas: number; recebimento_estimado: number }[];
    vencidos: { quantidade: number; valor: number };
  };
}

export interface GeracaoBanco { quantidades: Record<string, number>; hash_planilha: string; importado_em: string | null; caminho: string; segundos_leitura_planilha: number; segundos_leitura_banco: number }
export interface ConferenciaBanco { ok: boolean; aviso?: string; itens: { grupo: string; nome: string; ok: boolean; esperado: string; obtido: string; diferencas: string[] }[] }
export interface CenariosBanco { ok: boolean; quando: string; cenarios: { nome: string; ok: boolean; diferencas: string[] }[] }
export interface SituacaoFechamento { ano: number; meses_fechados: number; proximo: number | null; pendencias: { tipo: string; texto: string; quantidade: number; valor: number }[] }
export interface DreManualGrade { ano: number; meses_fechados: number; assinatura: string; contas: { codigo: string; conta: string; grupo: string; valores: (number | null)[] }[] }
export interface ContasDespesas {
  ano: number; meses: number[]; anteriores: number[]; hoje: string; meses_fechados: number; regras: Record<string, string>;
  total_pago: number; total_anterior: number; transferencias_fora: number;
  categorias: { categoria: string; valor: number; anterior: number }[];
  por_mes: ({ mes: number } & Record<string, number>)[];
  contas: { conta: string; categoria: string; valor: number }[];
  maiores: { data: string; descricao: string; banco: string; conta: string; categoria: string; valor: number }[];
  fornecedores: { fornecedor: string; valor: number; boletos: number }[]; fornecedores_total: number;
  a_pagar: { faixas: { faixa: string; valor: number; quantidade: number }[]; total: number;
    proximos: { fornecedor: string; vencimento: string; valor: number; dias: number; situacao: string; documento: string }[];
    fora: { situacao: string; quantidade: number; valor: number }[] };
}

export interface Pendencias {
  situacoes: { situacao: string; texto: string; quantidade: number; valor: number }[];
  para_ligar: number;
  carregando?: boolean;
}

export interface Sugestao {
  conta: string;
  motivo: string;
}

export interface Novo {
  id: string;
  data: string;
  descricao: string;
  valor: number;
  proposta: string;
  regra: string;
  confianca: string;
  favorecido: string;
  comprovante: string;
  cpf_cnpj: string;
  sugestoes: Sugestao[];
  candidatos: string[];
}

export interface Previa {
  token: string;
  banco: string;
  arquivo: string;
  lidos: number;
  ja_existem: number;
  saldos: { banco: string; ano: number; mes: number; saldo: number }[];
  comprovantes_nao_lidos: string[];
  novos: Novo[];
}

export interface ResultadoGravacao {
  detalhe: string;
  gravados: number;
  duplicados_ignorados: number;
  saldos: string[];
  backup: string | null;
}

export interface LinhaCaixa {
  linha: number;
  data: string | null;
  descricao: string;
  plano_original: string;
  conta: string;
  valor: number;
  avisos: string[];
  loterica: boolean;
  id: string;
  ja_existe: boolean;
  fora_periodo: boolean;
  correcao_de: string;
  incluir: boolean;
}

export interface Titulo {
  id: string;
  codigo: string;
  fornecedor: string;
  documento: string;
  parcela: string | number;
  duplicata: string;
  compra: string | null;
  vencimento: string;
  valor: number;
  banco_ret: string;
  conta: string;
  no_ret: string;
  marca: string;
  observacao: string;
  historico: string;
  situacao: string;
  situacao_texto: string;
  prova: string;
  data_pagamento: string | null;
  valor_pago: number | null;
  banco_pagamento: string;
  descricao_pagamento: string;
  id_lancamento: string;
  malote: string;
  candidatos: { id: string; data: string; banco: string; descricao: string }[];
}

export interface ResumoSituacao { situacao: string; texto: string; quantidade: number; valor: number }

export interface ListaTitulos {
  arquivo: string;
  existe: boolean;
  resumo: ResumoSituacao[];
  total: number;
  soma: number;
  itens: Titulo[];
  ultima_importacao: { quando: string; detalhe: string } | null;
}

export interface PreviaRet {
  tipo: "abertos" | "pagas";
  conhecidos?: number;
  ja_registrados?: number;
  token: string;
  arquivo: string;
  lidos: number;
  total: number;
  de: string;
  ate: string;
  novos: number;
  valor_novos: number;
  mudaram: { fornecedor: string; documento: string; vencimento: string; valor: number; valor_antes: number; vencimento_antes: string }[];
  sairam: { fornecedor: string; documento: string; vencimento: string; valor: number }[];
}

export interface CandidatoMalote {
  id: string;
  fornecedor: string;
  documento: string;
  parcela: string | number;
  vencimento: string;
  valor: number;
  situacao_texto: string;
  outro_malote: string;
}

export interface SugestaoMalote {
  id: string;
  fornecedor: string;
  documento: string;
  vencimento: string;
  baixa_ret: string;
}

export interface Malote {
  id: string;
  envio: string;
  total_fita: number | null;
  observacao: string;
  quantidade: number;
  soma: number;
  pendentes: number;
  valor_pendente: number;
  dias: number | null;
  valores: { valor: number; titulo: string; observacao: string; fornecedor: string; vencimento: string | null;
    documento: string; parcela: string | number; situacao?: string; situacao_texto: string; voltou: boolean; data_pagamento: string | null;
    ordem: number; sugestoes: SugestaoMalote[] }[];
  para_ligar: number;
}

export interface FornecedorCategoria {
  codigo: string;
  fornecedor: string;
  categoria: string;
  origem: "" | "exemplo" | "voce";
  titulos: number;
  em_aberto: number;
  sugestao: string;
  conta: string;
}

export interface ListaCategorias {
  categorias: string[];
  fornecedores: FornecedorCategoria[];
  pendentes: number;
  da_versao_loja: number;
}

export interface DiaFluxo {
  data: string;
  dia: string;
  entradas: number;
  saidas_categoria: Record<string, number>;
  saidas: number;
  resultado: number;
  acumulado: number;
  tipo: "realizado" | "hoje" | "projetado";
}

export interface EntradaFluxo { id: string; data: string; descricao: string; valor: number; forma: string }

export interface Fluxo {
  de: string;
  ate: string;
  categorias: string[];
  dias: DiaFluxo[];
  totais: { entradas: number; saidas: number; resultado: number; por_categoria: Record<string, number> };
  menor_acumulado: { data: string; valor: number } | null;
  meses: { rotulo: string; entradas: number; saidas: number; resultado: number; por_categoria: Record<string, number> }[];
  titulos: { id: string; data: string; valor: number; tipo: string; situacao: string; categoria: string; fornecedor: string; documento: string; vencimento: string }[];
  sem_categoria: number;
  entradas_lancadas: EntradaFluxo[];
  sugestao: { semanas: number; media_diaria: number; por_dia_semana: Record<string, number> };
  planilha: string;
  planilha_existe: boolean;
  aviso_planilha: string;
}

export interface UltimoCaixa {
  ultima_data: string | null;
  ultima_colagem: string | null;
  linhas: { data: string; descricao: string; valor: number; conta: string }[];
}

export interface Regra {
  tipo: "fornecedor" | "descricao";
  chave: string;
  nome: string;
  conta: string;
}

export interface Aprendido {
  banco: string;
  descricao: string;
  sentido: "entrada" | "saída";
  vezes: number;
  conta: string;
  consistencia: number;
  outras: { conta: string; vezes: number }[];
  regra: string | null;
}

export interface Aprendizado {
  regras: Regra[];
  aprendidos: Aprendido[];
  total: number;
  arquivo_regras: string;
}

export interface FaturaArquivo {
  arquivo: string;
  nome: string;
  pasta: string;
  vencimento: string;
  total: number;
  itens: number;
  confere: boolean;
  situacao: "pronta" | "sem_debito" | "varios_debitos" | "aberta" | "aberta_mao";
  aberta_em: string | null;
  aberta_mao: string | null;
  debito: { data: string; valor: number } | null;
}

export interface FaturaAberta {
  id: string; vencimento: string; total: number; data_debito: string; itens: number; situacao: string; aberta_em: string; arquivo: string;
}

export interface ListaFaturas {
  faturas: FaturaArquivo[];
  debitos_sem_pdf: { data: string; valor: number; descricao: string }[];
  ignoradas: number;
  pasta: string;
  abertas: FaturaAberta[];
}

export interface ItemFatura {
  id: string; data_compra: string; descricao: string; valor: number; texto_fatura: string;
  proposta: string; regra: string; confianca: string; sugestoes: string[];
}

export interface PreviaFatura {
  token: string;
  arquivo: string;
  vencimento: string;
  total: number;
  cartao: string;
  agrupada: boolean;
  debito: { data: string; valor: number; descricao: string; conta: string } | null;
  aviso: string;
  itens: ItemFatura[];
}

export interface Lancamento {
  id: string;
  banco: string;
  data: string;
  descricao: string;
  valor: number;
  conta: string;
  grupo: string;
  origem: string;
  observacao: string;
  documento?: string;
  codigo?: string;
  referencia?: string;
  importado_em?: string | null;
}
export interface ConsultaLancamentos { total: number; soma: number; entradas: number; saidas: number; origens: string[]; editavel_banco: string; itens: Lancamento[] }
export interface EdicaoLancamento { id?: string; data?: string | null; descricao?: string; valor?: number; conta?: string; observacao?: string; motivo: string; confirmar?: boolean }

export interface GrupoPlano {
  codigo: string;
  nome: string;
  natureza: string;
  entra_dre: boolean;
  entra_dfc: boolean;
  resultado_apos: string;
  base_percentual: boolean;
}

export interface ContaPlano {
  codigo: string;
  nome: string;
  grupo: string;
  grupo_nome: string;
  grupo_dre: string;
  entra_dfc: boolean;
  entra_dre: boolean;
  dre_manual: boolean;
  fixo_variavel: string;
  ativa: boolean;
  observacao: string;
  uso: number;
}

export interface Plano {
  grupos: GrupoPlano[];
  contas: ContaPlano[];
  rascunho: Record<string, unknown>[];
  renomeacoes: Record<string, string>;
}

export interface Versoes {
  backups: { arquivo: string; tamanho: number; data: string }[];
  auditoria: [string, string, string, number, string, string][];
}

export const api = {
  estado: () => req<Estado>("/api/estado"),
  contas: () => req<string[]>("/api/contas"),
  previa: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return req<Previa>("/api/importacao/previa", { method: "POST", body: f });
  },
  gravar: (token: string, escolhas: Record<string, string>) =>
    req<ResultadoGravacao>("/api/importacao/gravar", json({ token, escolhas })),
  caixaInterpretar: (texto: string, desde: string) =>
    req<{ linhas: LinhaCaixa[] }>("/api/caixa/interpretar", json({ texto, desde: desde || null })),
  caixaGravar: (linhas: LinhaCaixa[]) =>
    req<{ gravados: number; duplicados_ignorados: number; detalhe: string; backup: string | null }>(
      "/api/caixa/gravar", json({ linhas })),
  cpHoje: () => req<CpHoje>("/api/cp/hoje"),
  cpConferencia: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return req<{ detalhe: string; novos_pagos: number }>("/api/cp/conferencia", { method: "POST", body: f });
  },
  cpConferenciaLimpar: () => req<{ detalhe: string }>("/api/cp/conferencia/limpar", { method: "POST" }),
  cpTitulos: (p: Record<string, string>) =>
    req<ListaTitulos>(`/api/cp/titulos?${new URLSearchParams(Object.entries(p).filter(([, v]) => v))}`),
  cpPrevia: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return req<PreviaRet>("/api/cp/previa", { method: "POST", body: f });
  },
  cpDia: () => req<CpDia>("/api/cp/dia"),
  cpBuscar: (q: string) => req<{ itens: (TituloDia & { situacao: string })[] }>(`/api/cp/buscar?q=${encodeURIComponent(q)}`),
  cpImportar: (token: string) => req<{ detalhe: string; backup: string | null }>("/api/cp/importar", json({ token })),
  cpMarcar: (ids: string[], marca: string, observacao = "", lancamento = "") =>
    req<{ alterados: number }>("/api/cp/marcar", json({ ids, marca, observacao, lancamento })),
  cpCandidatos: (valor: number, envio: string, escolhidos: string[], malote = "") =>
    req<CandidatoMalote[]>("/api/cp/malote/candidatos", json({ valor, envio, escolhidos, malote })),
  cpSalvarMalote: (envio: string, total_fita: number | null, observacao: string,
                   valores: { valor: number; titulo: string; observacao: string }[]) =>
    req<{ id: string; detalhe: string }>("/api/cp/malote", json({ envio, total_fita, observacao, valores })),
  cpEditarMalote: (id: string, envio: string, total_fita: number | null, observacao: string,
                   valores: { valor: number; titulo: string; observacao: string }[]) =>
    req<{ id: string; detalhe: string }>("/api/cp/malote/editar", json({ id, envio, total_fita, observacao, valores, conferido: true })),
  cpExcluirMalote: (id: string) => req<{ detalhe: string }>("/api/cp/malote/excluir", json({ id, conferido: true })),
  cpLigarMalote: (malote: string, ordem: number, titulo: string) =>
    req<{ detalhe: string }>("/api/cp/malote/ligar", json({ malote, ordem, titulo, conferido: true })),
  cpMalotes: () => req<Malote[]>("/api/cp/malotes"),
  cpMaloteProcurar: () => req<{ detalhe: string; ligados: number }>("/api/cp/malote/procurar", { method: "POST" }),
  resultados: () => req<Resultados>("/api/resultados"),
  pendencias: () => req<Pendencias>("/api/pendencias"),
  ajustes: () => req<PainelAjustes>("/api/ajustes"),
  gravarAjustes: (ajustes: AjusteDre[], assinatura: string, resumo: string) =>
    req<{ detalhe: string; backup: string }>("/api/ajustes", json({ ajustes, assinatura, resumo })),
  orcamento: () => req<PainelOrcamento>("/api/orcamento"),
  gravarOrcamento: (linhas: LinhaOrcamento[], assinatura: string, resumo: string) =>
    req<{ detalhe: string; backup: string }>("/api/orcamento", json({ linhas, assinatura, resumo })),
  dfc: () => req<Dfc>("/api/dfc"),
  dre: () => req<Dre>("/api/dre"),
  caixaPainel: () => req<PainelCaixa>("/api/caixa/painel"),
  despesas: (de: number, ate: number) => req<ContasDespesas>(`/api/despesas?de=${de}&ate=${ate}`),
  dreDetalhe: (conta: string, meses: number[]) => req<DetalheDre>(`/api/dre/detalhe?conta=${encodeURIComponent(conta)}&meses=${meses.join(",")}`),
  planilhaGerada: () => req<{ detalhe: string; arquivo: string }>("/api/relatorio/planilha/abrir", { method: "POST" }),
  dreExcel: (de: number, ate: number) => req<{ detalhe: string; arquivo: string }>("/api/dre/excel/abrir", json({ de, ate })),
  setores: () => req<{ pasta: string; periodos: { periodo: string; estado: string; venda: number; alertas: number; processado_em: string }[] }>("/api/setores"),
  setoresProduto: (codigo: string) => req<{ codigo: string; historico: HistoricoProduto[] }>(`/api/setores/produto/${encodeURIComponent(codigo)}`),
  setoresPeriodo: (periodo: string) => req<PeriodoSetores>(`/api/setores/${periodo}`),
  setoresPrevia: (periodo: string, arquivos: Record<"geral" | "acougue" | "hortifruti" | "padaria", File>) => {
    const f = new FormData();
    f.append("periodo", periodo);
    for (const [papel, arq] of Object.entries(arquivos)) f.append(papel, arq);
    return req<ConferenciaSetores & { token: string; ja_existe: boolean }>("/api/setores/previa", { method: "POST", body: f });
  },
  setoresGravar: (token: string, substituir: boolean) => req<{ detalhe: string; pasta: string }>("/api/setores/gravar", json({ token, substituir })),
  preferencias: () => req<{ tema: Tema }>("/api/preferencias"),
  gravarPreferencias: (tema: Tema) => req<{ tema: Tema }>("/api/preferencias", json({ tema })),
  cpCategorias: () => req<ListaCategorias>("/api/cp/categorias"),
  cpSalvarCategorias: (itens: { codigo: string; fornecedor: string; categoria: string }[], nova = "") =>
    req<{ detalhe: string; aviso_fluxo: string }>("/api/cp/categorias", json({ itens, nova })),
  fluxo: (de: string, ate: string) => req<Fluxo>(`/api/fluxo?de=${de}&ate=${ate}`),
  fluxoEntradas: (incluir: { data: string; descricao: string; valor: number; forma: string; repetir_ate: string | null }[],
                  remover: string[] = []) =>
    req<{ detalhe: string; aviso_fluxo: string }>("/api/fluxo/entradas", json({ incluir, remover })),
  fluxoPlanilha: () => req<{ detalhe: string }>("/api/fluxo/planilha", { method: "POST" }),
  caixaUltimo: () => req<UltimoCaixa>("/api/caixa/ultimo"),
  abrirPlanilha: (qual: "oficial" | "fluxo") => req<{ detalhe: string }>("/api/abrir", json({ qual })),
  aprendizado: (busca: string, banco: string, sentido: string) =>
    req<Aprendizado>(`/api/aprendizado?${new URLSearchParams({ busca, banco, sentido })}`),
  salvarRegra: (tipo: string, chave: string, nome: string, conta: string | null) =>
    req<{ detalhe: string }>("/api/aprendizado/regra", json({ tipo, chave, nome, conta })),
  faturas: () => req<ListaFaturas>("/api/fatura/lista"),
  faturaPrevia: (arquivo: string, agrupar: boolean) => req<PreviaFatura>("/api/fatura/previa", json({ arquivo, agrupar })),
  faturaEnviar: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return req<PreviaFatura>("/api/fatura/enviar", { method: "POST", body: f });
  },
  faturaGravar: (token: string, escolhas: Record<string, string>) =>
    req<{ detalhe: string; backup: string; aviso_fluxo: string }>("/api/fatura/gravar", json({ token, escolhas })),
  faturaDesfazer: (id: string) => req<{ detalhe: string; backup: string }>("/api/fatura/desfazer", json({ id })),
  checklist: () => req<Checklist>("/api/checklist"),
  central: (mes?: number) => req<Central>(`/api/central${mes ? `?mes=${mes}` : ""}`),
  centralSetores: (mes: number) => req<{ detalhe: string }>("/api/central/setores", json({ mes })),
  centralImportar: (mes: number, tipo: string, arquivos: File[]) => {
    const f = new FormData();
    f.append("mes", String(mes));
    f.append("tipo", tipo);
    for (const a of arquivos) f.append("arquivos", a);
    return req<{ detalhe: string; arquivos: string[]; resumo: Record<string, unknown>; aviso: string }>("/api/central/importar", { method: "POST", body: f });
  },
  marcarChecklist: (tipo: "dia" | "mes", periodo: string, id: string, feito: boolean) =>
    req<{ ok: boolean }>("/api/checklist/marcar", json({ tipo, periodo, id, feito })),
  sessao: () => req<EstadoSessao>("/api/sessao"),
  entrar: (nome: string, senha: string) => req<{ nome: string; perfil: string }>("/api/sessao/entrar", json({ nome, senha })),
  primeiroAdmin: (nome: string, senha: string) => req<{ nome: string; perfil: string }>("/api/sessao/primeiro-admin", json({ nome, senha })),
  sair: () => req<{ ok: boolean }>("/api/sessao/sair", { method: "POST" }),
  favoritar: (nome: string) => req<{ favorito: string }>("/api/preferencias/favorito", json({ nome })),
  usuarios: () => req<Usuario[]>("/api/usuarios"),
  usuarioCriar: (nome: string, senha: string, perfil: string) => req<{ ok: boolean }>("/api/usuarios/criar", json({ nome, senha, perfil })),
  usuarioSenha: (nome: string, nova: string) => req<{ ok: boolean }>("/api/usuarios/senha", json({ nome, nova })),
  usuarioRenomear: (nome: string, novo: string) => req<{ ok: boolean }>("/api/usuarios/renomear", json({ nome, novo })),
  usuarioFoto: (nome: string, imagem: string | null) => req<{ ok: boolean }>("/api/usuarios/foto", json({ nome, imagem })),
  usuarioAtivo: (nome: string, ativo: boolean) => req<{ ok: boolean }>("/api/usuarios/ativo", json({ nome, ativo })),
  minhaSenha: (atual: string, nova: string) => req<{ ok: boolean }>("/api/usuarios/minha-senha", json({ atual, nova })),
  historico: (p: Record<string, string | number>) => {
    const q = new URLSearchParams(Object.entries(p).filter(([, v]) => v !== "").map(([k, v]) => [k, String(v)]));
    return req<HistoricoLog>(`/api/historico?${q}`);
  },
  lancamentos: (p: Record<string, string | number | boolean>) => {
    const q = new URLSearchParams(Object.entries(p).filter(([, v]) => v !== "" && v !== 0 && v !== false)
      .map(([k, v]) => [k, String(v)]));
    return req<ConsultaLancamentos>(`/api/lancamentos?${q}`);
  },
  bancoImportar: () => req<GeracaoBanco>("/api/banco/importar", { method: "POST" }),
  bancoTroca: () => req<EstadoTroca>("/api/banco/troca"),
  bancoTrocar: (confirmacao: string) => req<{ planilha_congelada: string }>("/api/banco/trocar", json({ confirmacao })),
  bancoVoltar: (confirmacao: string) => req<{ fonte: string }>("/api/banco/voltar", json({ confirmacao })),
  bancoRelatorio: () => req<RelatorioValidacao>("/api/banco/relatorio", { method: "POST" }),
  bancoRelatorios: () => req<ResumoRelatorio[]>("/api/banco/relatorios"),
  bancoRelatorioLer: (arquivo: string) => req<RelatorioValidacao>(`/api/banco/relatorios/${encodeURIComponent(arquivo)}`),
  bancoCenarios: () => req<CenariosBanco>("/api/banco/cenarios", { method: "POST" }),
  bancoConferencia: () => req<ConferenciaBanco>("/api/banco/conferencia"),
  fechamento: () => req<SituacaoFechamento>("/api/fechamento"),
  fechar: (b: { acao: "fechar" | "reabrir"; motivo: string; confirmar?: boolean }) => req<{ detalhe: string; meses_fechados: number }>("/api/fechamento", json(b)),
  dreManual: () => req<DreManualGrade>("/api/dre-manual"),
  gravarDreManual: (b: { alteracoes: { codigo: string; mes: number; valor: number | null }[]; assinatura: string; motivo: string; confirmar?: boolean }) =>
    req<{ detalhe: string; alterados: number }>("/api/dre-manual", json(b)),
  comentarLancamento: (id: string, observacao: string) => req<{ detalhe: string }>("/api/lancamentos/comentar", json({ id, observacao })),
  editarLancamento: (e: EdicaoLancamento) => req<{ detalhe: string }>("/api/lancamentos/editar", json(e)),
  excluirLancamento: (e: EdicaoLancamento) => req<{ detalhe: string }>("/api/lancamentos/excluir", json(e)),
  incluirLancamento: (e: EdicaoLancamento) => req<{ detalhe: string; id: string }>("/api/lancamentos/incluir", json(e)),
  reclassificar: (ids: string[], conta: string) =>
    req<{ alterados: number; backup: string }>("/api/lancamentos/reclassificar", json({ ids, conta })),
  plano: () => req<Plano>("/api/plano"),
  operacao: (op: Record<string, unknown>) => req<Plano>("/api/plano/operacao", json(op)),
  descartar: () => req<Plano>("/api/plano/rascunho", { method: "DELETE" }),
  aplicarPlano: () => req<{ backup: string; detalhe: string }>("/api/plano/aplicar", { method: "POST" }),
  versoes: () => req<Versoes>("/api/versoes"),
  restaurar: (arquivo: string) => req<{ backup: string }>("/api/versoes/restaurar", json({ arquivo })),
};

const brl = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const dinheiro = (v: number) => brl.format(v);
export const dataBR = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const [d, h] = iso.split("T");
  const [a, m, dia] = d.split("-");
  return `${dia}/${m}/${a}${h ? " " + h.slice(0, 5) : ""}`;
};
/** "1.394,71", "R$ 1394,71" ou "1394.71" -> 1394.71; texto que não é valor -> null. */
export type Tema = "escuro" | "claro";
export const MESES_NOMES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
export const MESES_CURTOS = MESES_NOMES.map((m) => m.slice(0, 3));
const casas = (v: number, n: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n });
export const percentual = (v: number) => `${casas(v * 100, 1)}%`;
/** "R$ 10,49 milhões", "R$ 1,07 milhão", "R$ 764 mil". */
export const valorCurto = (v: number) => {
  const a = Math.abs(v), sinal = v < 0 ? "−" : "";
  if (a >= 1e6) return `${sinal}R$ ${casas(a / 1e6, 2)} ${a < 2e6 ? "milhão" : "milhões"}`;
  return a >= 1e3 ? `${sinal}R$ ${casas(a / 1e3, 0)} mil` : `${sinal}R$ ${casas(a, 0)}`;
};
export const valorEixo = (v: number) => {
  const a = Math.abs(v), sinal = v < 0 ? "−" : "";
  if (a >= 1e6) return `${sinal}${casas(a / 1e6, a % 1e5 ? 2 : 1)} mi`;
  return a ? `${sinal}${casas(a / 1e3, 0)} mil` : "0";
};

export const valorBR = (texto: string): number | null => {
  let t = texto.replace(/R\$|\s/g, "");
  if (!t) return null;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
  return /^-?\d+(\.\d{1,2})?$/.test(t) ? Number(t) : null;
};
export const semAcento =(s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase().trim();

const MINUSCULAS = new Set(["de", "da", "do", "das", "dos", "e", "em", "a", "o", "para", "com"]);
const SIGLAS = /^(clt|sa|ltda|me|epp|eireli|rh|pix|iof|inss|fgts|icms|irpj|csll|pis|cofins|ret|nf|ti|ebitda|ebit|cpv|cmv|dre|dfc|iss|irrf|cofins|ipva|iptu)$/i;
/** "FORNECEDOR EM GERAL" -> "Fornecedor em geral" (só apresentação; siglas ficam em maiúsculas). */
export const bonito = (t: string) => t.toLowerCase().split(/(\s+|[()/.-])/).map((w, i) =>
  SIGLAS.test(w) || (i === 0 && w === "das") ? w.toUpperCase() : i > 0 && MINUSCULAS.has(w) ? w : w.charAt(0).toUpperCase() + w.slice(1)).join("");

export type LinhaHistorico = {
  id: number | null; quando: string; usuario: string; perfil: string; acao: string; tela: string; tabela: string; chave: string;
  antes: Record<string, unknown> | null; depois: Record<string, unknown> | null; motivo: string; lote: number | null;
  origem: "app" | "planilha";
};
export type HistoricoLog = { total: number; itens: LinhaHistorico[]; acoes: string[]; usuarios: string[] };

export type EstadoSessao = { ativo: boolean; precisa_criar_admin: boolean; usuario: { nome: string; perfil: string; foto: boolean } | null; ultimo_usuario: string;
  usuarios: { nome: string; perfil: string; foto: boolean }[]; favorito: string };
export type Usuario = { nome: string; perfil: "admin" | "consulta"; ativo: boolean; criado_em: string; foto: boolean };

export type ResumoRelatorio = { arquivo: string; quando: string; ok: boolean; planilha: string; hash_planilha: string; conferencia: string; cenarios: string };
export type RelatorioValidacao = {
  arquivo: string; quando: string; ok: boolean; planilha: string; hash_planilha: string; hash_igual_depois: boolean;
  conferencia: { itens: { grupo: string; nome: string; ok: boolean; esperado: string; obtido: string; diferencas: string[] }[]; aviso: string | null };
  cenarios: { nome: string; ok: boolean; diferencas: string[] }[];
};

export type EstadoTroca = { fonte: "planilha" | "banco"; banco: string; planilha: string; ok: boolean; motivos: string[]; relatorio: ResumoRelatorio | null };

export type ItemChecklist = { id: string; titulo: string; detalhe: string; feito: boolean; automatico: boolean; destino: string };
export type ListaChecklist = { titulo: string; itens: ItemChecklist[]; feitos: number; total: number; mes?: string };
export type Checklist = { dia: string; parcial?: boolean; diario: ListaChecklist; mensal: (ListaChecklist & { mes: string }) | null };

export interface CartaoCentral {
  id: string; titulo: string; grupo: string; descricao: string; ext: string[]; multiplo: boolean; obrigatorio: boolean; subpasta: string;
  importado: { arquivos: string[]; importado_em: string; usuario: string; originais: string[]; resumo: Record<string, any> } | null;
}
export interface PropostaDre { codigo: string; conta: string; atual: number | null; proposto: number; diferenca: number; origem: string }
export interface Central {
  ano: number; mes: number; meses_fechados: number; fechado: boolean; pasta: string; erro_pasta: string;
  cartoes: CartaoCentral[]; propostas: PropostaDre[]; faltando: string[]; assinatura: string;
  setores: { curvas: boolean; gerado: boolean; texto?: string; ok?: boolean; quando?: string };
}

export interface ItemHoje {
  id: string; fornecedor: string; documento: string; valor: number; vencimento: string; situacao: string; situacao_texto: string;
  prova: string; malote: string; banco_ret: string; marca: string; data_pagamento: string | null; valor_pago: number | null; banco_pagamento: string;
}
export interface AlertaCp { tipo: string; titulo: string; detalhe: string; valor: number | null; id: string | null; nivel: "erro" | "alerta" }
export interface CpHoje {
  hoje: string; importado_hoje: boolean; ultima_importacao: string | null;
  vencem_hoje: ItemHoje[]; total_hoje: number; vencidos: ItemHoje[]; total_vencidos: number; conferidos_recentes: ItemHoje[];
  proximos: { data: string; titulos: number; valor: number; no_malote: number }[];
  alertas: AlertaCp[]; resumo_alertas: Record<string, number>;
  de_fora: ItemHoje[]; total_de_fora: number;
  dia: { de: string; ate: string; quantidade: number; total: number; pagos: ItemHoje[]; valor_pagos: number;
         encaminhados: ItemHoje[]; valor_encaminhados: number; faltam: ItemHoje[]; valor_faltam: number;
         atrasados: ItemHoje[]; valor_atrasados: number };
  pendencias_antigas: { sem_prova: number; valor_sem_prova: number };
  conferencia: { arquivo: string; banco: string; quando: string; lidos: number; novos: number; de: string | null; ate: string | null }[];
  cartao: { faturas: { vencimento: string; total: number; arquivo: string; itens: number }[]; lendo: boolean };
}

export interface TituloDia { id: string; fornecedor: string; documento: string; parcela: unknown; valor: number; vencimento: string;
  banco_ret: string; baixa_ret: string | null }
export interface CpDia {
  hoje: string; de: string; ate: string; ultima_importacao: string | null; importado_hoje: boolean;
  faltam: TituloDia[]; valor_faltam: number; pagos: TituloDia[]; valor_pagos: number; quantidade: number; total: number;
  atrasados: TituloDia[]; valor_atrasados: number; proximos: { data: string; dia: string; quantidade: number; valor: number }[];
}
