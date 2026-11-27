import { Brain, Database, History, ListTree, ScrollText, Tags, Users } from "lucide-react";
import { useAcesso } from "../acesso";
import { Usuarios } from "./Usuarios";
import { ConferenciaBanco } from "./ConferenciaBanco";
import { Historico } from "./Historico";
import { Aprendizado } from "./Aprendizado";
import { Categorias } from "./Categorias";
import { PlanoContas } from "./PlanoContas";
import { Versoes } from "./Versoes";

export type SecaoConfig = "categorias-fluxo" | "categorias-lancamentos" | "aprendizado" | "versoes" | "historico" | "usuarios" | "banco";

export const SECOES: { id: SecaoConfig; rotulo: string; icone: typeof Tags }[] = [
  { id: "categorias-fluxo", rotulo: "Categorias – Fluxo de Caixa", icone: Tags },
  { id: "categorias-lancamentos", rotulo: "Categorias – Lançamentos", icone: ListTree },
  { id: "aprendizado", rotulo: "Aprendizado das classificações", icone: Brain },
  { id: "versoes", rotulo: "Versões e auditoria", icone: History },
  { id: "historico", rotulo: "Histórico de alterações", icone: ScrollText },
  { id: "usuarios", rotulo: "Usuários", icone: Users },
  { id: "banco", rotulo: "Banco de dados (validação)", icone: Database },
];

export function Configuracoes({ secao, ir, contas, bancos, aoMudar }: {
  secao: SecaoConfig; ir: (s: SecaoConfig) => void; contas: string[]; bancos: string[]; aoMudar: () => void;
}) {
  const { ativo, admin } = useAcesso();
  const secoes = SECOES.filter((x) => (admin ? x.id !== "usuarios" || ativo : x.id === "historico"));
  if (!secoes.some((x) => x.id === secao)) secao = secoes[0].id;
  return (
    <section className="pagina">
      <header className="pagina-cab"><div><h1>Configurações</h1></div></header>
      <div className="config-abas" role="tablist">
        {secoes.map(({ id, rotulo, icone: Icone }) => (
          <button key={id} role="tab" aria-selected={secao === id} className={`config-aba ${secao === id ? "ativa" : ""}`} onClick={() => ir(id)}>
            <Icone size={15} /> {rotulo}
          </button>
        ))}
      </div>
      <div className="config-conteudo">
        {secao === "categorias-fluxo" && <Categorias />}
        {secao === "categorias-lancamentos" && <PlanoContas aoMudar={aoMudar} />}
        {secao === "aprendizado" && <Aprendizado contas={contas} bancos={bancos} />}
        {secao === "versoes" && <Versoes aoMudar={aoMudar} />}
        {secao === "historico" && <Historico contas={contas} />}
        {secao === "usuarios" && <Usuarios />}
        {secao === "banco" && <ConferenciaBanco />}
      </div>
    </section>
  );
}
