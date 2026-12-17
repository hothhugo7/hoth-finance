import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeftRight, FolderInput, ChartNoAxesColumn, ClipboardPaste, CreditCard, FileSpreadsheet, FileUp, LayoutDashboard, Mail, LogOut, Menu, Moon, ReceiptText, Rows3, Settings, SlidersHorizontal, Sun, TrendingUp, TriangleAlert, X } from "lucide-react";
import { api, Estado, Pendencias, Tema } from "./api";
import { fecharAbertura, useAcesso } from "./acesso";
import { Avatar } from "./components/Avatar";
import { ListaContas, Logo, useAviso } from "./components/ui";
import { Painel } from "./pages/Painel";
import { Dashboard } from "./pages/Dashboard";
import { Planejamento, SECOES_PLANEJAMENTO, SecaoPlanejamento } from "./pages/Planejamento";
import { DreGerencial } from "./pages/DreGerencial";
import { Dfc } from "./pages/Dfc";
import { IdKpi, KPIS, Kpis } from "./pages/Kpis";
import { Importar } from "./pages/Importar";
import { ColarCaixa } from "./pages/ColarCaixa";
import { CentralRelatorios } from "./pages/CentralRelatorios";
import { ContasPagar } from "./pages/ContasPagar";
import { Malote } from "./pages/Malote";
import { FaturaCartao } from "./pages/FaturaCartao";
import { CashFlowForecasting } from "./pages/FluxoCaixa";
import { Lancamentos } from "./pages/Lancamentos";
import { Configuracoes, SECOES, SecaoConfig } from "./pages/Configuracoes";

export type Pagina = "painel" | "dashboard" | "dre" | "dfc" | "forecast" | "kpis" | "projecoes" | "importar" | "caixa" | "central" | "pagar" | "malote" | "cartao" | "lancamentos" | "config";

const GRUPOS: { titulo: string; itens: { id: Pagina; rotulo: string; icone: typeof FileUp }[] }[] = [
  { titulo: "", itens: [
    { id: "painel", rotulo: "Painel", icone: LayoutDashboard },
    { id: "dashboard", rotulo: "Visão Executiva", icone: ChartNoAxesColumn },
    { id: "dre", rotulo: "DRE Gerencial", icone: FileSpreadsheet },
    { id: "dfc", rotulo: "DFC", icone: ArrowLeftRight },
    { id: "forecast", rotulo: "Cash Flow Forecasting", icone: TrendingUp },
    { id: "projecoes", rotulo: "Controladoria", icone: SlidersHorizontal },
  ] },
  { titulo: "Entrada de dados", itens: [
    { id: "importar", rotulo: "Importar extrato", icone: FileUp },
    { id: "caixa", rotulo: "Colar Caixa Loja", icone: ClipboardPaste },
    { id: "central", rotulo: "Relatórios do mês", icone: FolderInput },
  ] },
  { titulo: "Contas", itens: [
    { id: "pagar", rotulo: "Contas a Pagar", icone: ReceiptText },
    { id: "malote", rotulo: "Malote", icone: Mail },
    { id: "cartao", rotulo: "Fatura do cartão", icone: CreditCard },
  ] },
  { titulo: "Consulta", itens: [
    { id: "lancamentos", rotulo: "Lançamentos", icone: Rows3 },
  ] },
];
const MENU = GRUPOS.flatMap((g) => g.itens);

// Endereços antigos continuam funcionando (agora dentro de Configurações).
const ANTIGOS: Record<string, SecaoConfig> = { categorias: "categorias-fluxo", plano: "categorias-lancamentos", versoes: "versoes" };

type Rota = { pagina: Pagina; secao: SecaoConfig; planejamento: SecaoPlanejamento; kpi: IdKpi | null };

function rotaDaUrl(): Rota {
  const [p, s] = window.location.hash.replace("#/", "").split("?")[0].split("/");
  const base: Rota = { pagina: "painel", secao: "categorias-fluxo", planejamento: "orcamento", kpi: null };
  if (ANTIGOS[p]) return { ...base, pagina: "config", secao: ANTIGOS[p] };
  if (p === "config") return { ...base, pagina: "config", secao: SECOES.some((x) => x.id === s) ? (s as SecaoConfig) : "categorias-fluxo" };
  // #/projecoes (endereço antigo, sem aba) abre os Ajustes DRE, que era o que essa tela fazia
  if (p === "projecoes" && s === "painel") return { ...base, pagina: "kpis", kpi: "orcado" };   // o orçado × realizado foi para os KPIs
  if (p === "projecoes") return { ...base, pagina: "projecoes", planejamento: SECOES_PLANEJAMENTO.some((x) => x.id === s) ? (s as SecaoPlanejamento) : "ajustes" };
  // endereços antigos: Fluxo de Caixa virou DFC (realizado) e Cash Flow Forecasting (projetado); os dashboards foram para KPI's
  if (p === "fluxo") return { ...base, pagina: s === "realizado" ? "dfc" : "forecast" };
  const kpi = (k: string) => (KPIS.some((x) => x.id === k) ? (k as IdKpi) : null);
  if (p === "kpis") return { ...base, pagina: "kpis", kpi: kpi(s) };
  if (p === "setores" || p === "evolucao" || p === "despesas") return { ...base, pagina: "kpis", kpi: p as IdKpi };
  return { ...base, pagina: MENU.some((m) => m.id === p) ? (p as Pagina) : "painel" };
}

const hashDa = (r: Rota) => r.pagina === "config" ? `#/config/${r.secao}` : r.pagina === "projecoes" ? `#/projecoes/${r.planejamento}`
  : r.pagina === "kpis" ? `#/kpis${r.kpi ? `/${r.kpi}` : ""}` : `#/${r.pagina}`;

// Perfil Consulta: sem as telas que existem para gravar (entrada de dados, contas, planejamento, forecasting).
const SO_ADMIN: Pagina[] = ["importar", "caixa", "central", "pagar", "malote", "cartao", "projecoes", "forecast"];

export default function App() {
  const [rota, setRota] = useState(rotaDaUrl());
  const [estado, setEstado] = useState<Estado | null>(null);
  const [contas, setContas] = useState<string[]>([]);
  const [pendencias, setPendencias] = useState<Pendencias | null>(null);
  const [tema, setTema] = useState<Tema>(() => document.documentElement.dataset.tema === "claro" ? "claro" : "escuro");
  // Celular e tablet (até 900 px): o menu lateral vira gaveta, aberta pelo botão da barra de cima.
  const [menuAberto, setMenuAberto] = useState(false);
  const menuBotao = useRef<HTMLButtonElement>(null);
  const lateral = useRef<HTMLElement>(null);
  const avisar = useAviso();
  const { ativo: comAcesso, usuario, podeGravar, sair, versaoFoto } = useAcesso();
  const pagina = !podeGravar && SO_ADMIN.includes(rota.pagina) ? "painel" : rota.pagina;
  const grupos = podeGravar ? GRUPOS : GRUPOS.map((g) => ({ ...g, itens: g.itens.filter((i) => !SO_ADMIN.includes(i.id)) })).filter((g) => g.itens.length);

  const atualizar = useCallback(async () => {
    try {
      const [e, c] = await Promise.all([api.estado(), api.contas()]);
      setEstado(e);
      setContas(c);
    } catch (err) {
      avisar("erro", `Não consegui carregar os dados: ${(err as Error).message}`);
    } finally {
      fecharAbertura();
    }
  }, [avisar]);

  // Refeito ao trocar de tela: importar, ligar malote ou confirmar pagamento mudam as contagens.
  useEffect(() => {
    let vivo = true;
    let espera: ReturnType<typeof setTimeout>;
    // o contas a pagar é calculado em segundo plano na abertura: enquanto isso, pede de novo a cada 4 s
    const pedir = () => api.pendencias().then((p) => {
      if (!vivo) return;
      setPendencias(p);
      if (p.carregando) espera = setTimeout(pedir, 4000);
    }).catch(() => vivo && setPendencias(null));
    pedir();
    return () => { vivo = false; clearTimeout(espera); };
  }, [pagina]);

  useEffect(() => {
    document.documentElement.dataset.tema = tema;
    // Na janela do app, a barra de título do Windows acompanha o tema.
    type Py = { pywebview?: { api?: { barra_escura?: (escura: boolean) => void } } };
    const aplicar = () => (window as unknown as Py).pywebview?.api?.barra_escura?.(tema === "escuro");
    if ((window as unknown as Py).pywebview?.api) aplicar();
    else window.addEventListener("pywebviewready", aplicar, { once: true });
    return () => window.removeEventListener("pywebviewready", aplicar);
  }, [tema]);
  useEffect(() => { api.preferencias().then((p) => setTema(p.tema)).catch(() => {}); }, []);
  const trocarTema = (t: Tema) => {
    setTema(t);
    api.gravarPreferencias(t).catch((e) => avisar("erro", (e as Error).message));
  };

  useEffect(() => {
    atualizar();
    const recarregar = () => { atualizar(); };
    window.addEventListener("hoth:atualizar", recarregar);   // ex.: depois de fechar o mês
    const f = () => setRota(rotaDaUrl());
    window.addEventListener("hashchange", f);
    // F11: tela cheia (na janela do app quem faz é o Python; no navegador, a API do navegador)
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== "F11") return;
      e.preventDefault();
      const py = (window as unknown as { pywebview?: { api?: { tela_cheia?: () => void } } }).pywebview;
      if (py?.api?.tela_cheia) py.api.tela_cheia();
      else if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen();
    };
    window.addEventListener("keydown", tecla);
    return () => { window.removeEventListener("hashchange", f); window.removeEventListener("keydown", tecla); window.removeEventListener("hoth:atualizar", recarregar); };
  }, [atualizar]);

  useEffect(() => setMenuAberto(false), [rota]);
  useEffect(() => {
    if (!menuAberto) return;
    const menu = lateral.current;
    menu?.querySelector<HTMLElement>(".nav-item")?.focus();
    const fechar = () => { setMenuAberto(false); menuBotao.current?.focus(); };
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); fechar(); return; }
      if (e.key !== "Tab" || !menu) return;
      // o foco não sai da gaveta enquanto ela está aberta
      const focaveis = [...menu.querySelectorAll<HTMLElement>("button:not([disabled]), a[href]")];
      const primeiro = focaveis[0], ultimo = focaveis[focaveis.length - 1];
      if (e.shiftKey && document.activeElement === primeiro) { e.preventDefault(); ultimo?.focus(); }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primeiro?.focus(); }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [menuAberto]);

  const mudarRota = (r: Rota) => {
    window.location.hash = hashDa(r);
    setRota(r);
  };
  // Ao voltar a uma tela, ela reabre na última aba/visão usada.
  const ir = (p: Pagina, secao: SecaoConfig = rota.secao) => mudarRota({ ...rota, pagina: p, secao });
  const bancos = estado?.bancos.map((b) => b.banco) ?? [];
  const vencidos = pendencias?.situacoes.find((s) => s.situacao === "vencido")?.quantidade;

  const tituloMovel = pagina === "config" ? "Configurações" : pagina === "kpis" ? "KPIs" : MENU.find((m) => m.id === pagina)?.rotulo ?? "Painel";

  return (
    <div className="app">
      <header className="barra-movel">
        <button ref={menuBotao} type="button" className="menu-botao" aria-expanded={menuAberto} aria-controls="menu-lateral"
                aria-label="Abrir menu" onClick={() => setMenuAberto(true)}>
          <Menu size={22} strokeWidth={1.8} aria-hidden="true" />
        </button>
        <span className="barra-movel-titulo">{tituloMovel}</span>
        <svg viewBox="0 0 100 100" className="barra-movel-marca" aria-hidden="true">
          <path d="M8 8 L26 20 L26 50 L54 32 L54 20 L72 8 L72 92 L54 80 L54 52 L26 70 L26 80 L8 92 Z" fill="currentColor" />
        </svg>
      </header>
      <div className={`lateral-fundo ${menuAberto ? "visivel" : ""}`} onClick={() => { setMenuAberto(false); menuBotao.current?.focus(); }}
           aria-hidden="true" />
      <aside ref={lateral} id="menu-lateral" className={`lateral ${menuAberto ? "aberta" : ""}`}>
        <button type="button" className="lateral-fechar" aria-label="Fechar menu"
                onClick={() => { setMenuAberto(false); menuBotao.current?.focus(); }}>
          <X size={20} aria-hidden="true" />
        </button>
        <Logo />
        <nav>
          {grupos.map((g) => (
            <div key={g.titulo} className="nav-grupo">
              {g.titulo && <span className="nav-titulo">{g.titulo}</span>}
              {g.itens.map(({ id, rotulo, icone: Icone }) => {
                const selo = id === "lancamentos" ? estado?.pendentes : id === "pagar" ? vencidos : id === "malote" ? pendencias?.para_ligar : 0;
                return (
                  <button key={id} className={`nav-item ${pagina === id || (id === "dashboard" && pagina === "kpis") ? "ativo" : ""}`} aria-label={rotulo}
                          aria-current={pagina === id ? "page" : undefined} onClick={() => ir(id)}>
                    <Icone size={16} strokeWidth={1.6} />
                    <span>{rotulo}</span>
                    {!!selo && <span className="selo">{selo}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
        {comAcesso && usuario && (
          <div className="lateral-usuario">
            <Avatar nome={usuario.nome} foto={usuario.foto} tamanho={26} versao={versaoFoto} />
            <span className="lateral-usuario-nome" title={usuario.nome}>{usuario.nome}</span>
            {!podeGravar && <span className="selo-consulta">Consulta · somente leitura</span>}
            <button className="icone" onClick={sair} aria-label="Sair" title="Sair"><LogOut size={14} aria-hidden="true" /></button>
          </div>
        )}
        <div className="lateral-rodape">
          <button className={`botao-config ${pagina === "config" ? "ativo" : ""}`} aria-label="Configurações" title="Configurações"
                  onClick={() => ir("config")}>
            <Settings size={18} />
            {estado && estado.rascunho_plano > 0 && <span className="selo selo-aviso">{estado.rascunho_plano}</span>}
          </button>
          {estado && <span className="lateral-empresa"><strong>{estado.empresa}</strong><span>Fechamento {estado.ano}</span></span>}
          <button className="troca-tema" aria-label={tema === "escuro" ? "Usar tema claro" : "Usar tema escuro"}
                  title={tema === "escuro" ? "Tema claro" : "Tema escuro"} onClick={() => trocarTema(tema === "escuro" ? "claro" : "escuro")}>
            {tema === "escuro" ? <Sun size={15} strokeWidth={1.6} /> : <Moon size={15} strokeWidth={1.6} />}
          </button>
        </div>
      </aside>
      <main className="conteudo">
        {estado?.planilha_aberta && (
          <div className="faixa-alerta"><TriangleAlert size={16} /> {estado.planilha_aberta}</div>
        )}
        {pagina === "painel" && <Painel estado={estado} pendencias={pendencias} ir={ir} />}
        {pagina === "dashboard" && <Dashboard pendencias={pendencias} aoVerKpis={() => mudarRota({ ...rota, pagina: "kpis", kpi: null })} />}
        {pagina === "projecoes" && <Planejamento secao={rota.planejamento} ir={(s) => mudarRota({ ...rota, planejamento: s })} />}
        {pagina === "importar" && <Importar contas={contas} aoGravar={atualizar} />}
        {pagina === "caixa" && <ColarCaixa contas={contas} aoGravar={atualizar} />}
        {pagina === "central" && <CentralRelatorios aoGravar={atualizar} />}
        {pagina === "pagar" && <ContasPagar />}
        {pagina === "malote" && <Malote />}
        {pagina === "cartao" && <FaturaCartao contas={contas} aoGravar={atualizar} />}
        {pagina === "dre" && <DreGerencial />}
        {pagina === "dfc" && <Dfc />}
        {pagina === "forecast" && <CashFlowForecasting />}
        {pagina === "kpis" && <Kpis id={rota.kpi} ir={(k) => mudarRota({ ...rota, pagina: "kpis", kpi: k })} aoVoltar={() => ir("dashboard")} />}
        {pagina === "lancamentos" && <Lancamentos contas={contas} bancos={bancos} aoMudar={atualizar} />}
        {pagina === "config" && <Configuracoes secao={rota.secao} ir={(s) => ir("config", s)} contas={contas} bancos={bancos} aoMudar={atualizar} />}
      </main>
      <ListaContas contas={contas} />
    </div>
  );
}
