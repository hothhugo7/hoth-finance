import { useEffect, useState } from "react";
import { RotateCcw } from "lucide-react";
import { api, dataBR, Versoes as TVersoes } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";

export function Versoes({ aoMudar }: { aoMudar: () => void }) {
  const [dados, setDados] = useState<TVersoes | null>(null);
  const [alvo, setAlvo] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [soLanc, setSoLanc] = useState(false);
  const [busca, setBusca] = useState("");
  const avisar = useAviso();
  const carregar = () => api.versoes().then(setDados).catch((e) => avisar("erro", e.message));
  useEffect(() => { carregar(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const restaurar = async () => {
    const arq = alvo;
    setAlvo("");
    setOcupado(true);
    try {
      const r = await api.restaurar(arq);
      avisar("ok", `Planilha restaurada. A versão que estava em uso foi guardada em ${r.backup}`);
      aoMudar();
      await carregar();
    } catch (e) {
      avisar("erro", (e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  if (!dados) return <Carregando />;
  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div>
          <h1>Versões e auditoria</h1>
          <p className="sub">Antes de cada gravação a planilha é copiada para a pasta BKP. Restaure se uma importação saiu errada.</p>
        </div>
      </header>
      {ocupado && <Carregando texto="Restaurando…" />}
      <div className="duas-colunas">
        <div className="cartao">
          <h2>Versões guardadas ({dados.backups.length})</h2>
          <table className="tabela">
            <thead><tr><th>Versão</th><th className="num">Tamanho</th><th /></tr></thead>
            <tbody>
              {dados.backups.map((b) => (
                <tr key={b.arquivo}>
                  <td>{b.arquivo.replace(/\.xlsx$/, "").replace(/_/g, " ")}</td>
                  <td className="num mini">{(b.tamanho / 1e6).toFixed(1)} MB</td>
                  <td><button className="botao pequeno" disabled={ocupado} onClick={() => setAlvo(b.arquivo)}><RotateCcw size={14} /> Restaurar</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="cartao">
          <h2>Histórico de alterações</h2>
          <div className="consulta-linha">
            <div className="segmentos segmentos-pequenos">
              <button className={!soLanc ? "ativo" : ""} onClick={() => setSoLanc(false)}>Todas as gravações</button>
              <button className={soLanc ? "ativo" : ""} onClick={() => setSoLanc(true)}>Correções de lançamentos</button>
            </div>
            <input className="campo" value={busca} placeholder="Buscar no histórico" onChange={(e) => setBusca(e.target.value)} />
          </div>
          <table className="tabela">
            <thead><tr><th>Quando</th><th>Ação</th><th>Detalhe</th></tr></thead>
            <tbody>
              {dados.auditoria.filter((a) => (!soLanc || /lançamento|reclassifica/i.test(String(a[1])))
                && (!busca || `${a[1]} ${a[2]}`.toLowerCase().includes(busca.toLowerCase()))).map((a, i) => (
                <tr key={i}><td className="nowrap">{dataBR(a[0])}{String(a[0]).length > 10 ? <small className="mudo"> {String(a[0]).slice(11, 16)}</small> : null}</td>
                  <td className="nowrap">{a[1]}</td><td className="mini">{a[2]}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {alvo && (
        <Modal titulo="Restaurar versão" aoFechar={() => setAlvo("")}
               acoes={<><button className="botao" onClick={() => setAlvo("")}>Voltar</button><button className="botao primario" onClick={restaurar}>Restaurar</button></>}>
          <p>A planilha volta para <strong>{alvo}</strong>.</p>
          <p className="nota">Tudo o que foi gravado depois dessa versão sai da planilha, mas a versão atual também vai para o BKP antes, então dá para voltar.</p>
        </Modal>
      )}
    </section>
  );
}
