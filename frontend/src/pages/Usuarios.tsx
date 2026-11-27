import { FormEvent, useCallback, useEffect, useState } from "react";
import { Camera, KeyRound, Pencil, Star, UserPlus } from "lucide-react";
import { Avatar, prepararFoto } from "../components/Avatar";
import { api, Usuario } from "../api";
import { useAcesso } from "../acesso";
import { Carregando, Modal, useAviso } from "../components/ui";

/** Configurações → Usuários: o administrador cria o acesso de consulta, troca senhas e ativa/desativa. */
export function Usuarios() {
  const avisar = useAviso();
  const { usuario, admin, recarregar, versaoFoto } = useAcesso();
  const [renomeando, setRenomeando] = useState<string | null>(null);
  const [lista, setLista] = useState<Usuario[] | null>(null);
  const [erro, setErro] = useState("");
  const [novo, setNovo] = useState(false);
  const [senhaDe, setSenhaDe] = useState<string | null>(null);   // nome; "eu" = a minha (pede a atual)
  const [favorito, setFavorito] = useState("");
  useEffect(() => { api.sessao().then((s) => setFavorito(s.favorito)).catch(() => {}); }, []);
  const favoritar = async (nome: string) => {
    const novo = favorito === nome ? "" : nome;
    try { setFavorito((await api.favoritar(novo)).favorito); avisar("ok", novo ? `${novo} aparece primeiro na entrada deste computador.` : "Sem favorito: a entrada mostra o último usuário."); }
    catch (e) { avisar("erro", (e as Error).message); }
  };

  const carregar = useCallback(() => {
    api.usuarios().then((l) => { setLista(l); setErro(""); }).catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(() => { if (admin) carregar(); }, [admin, carregar]);

  const trocarFoto = (u: Usuario) => {
    const campo = document.createElement("input");
    campo.type = "file"; campo.accept = "image/*";
    campo.onchange = async () => {
      const f = campo.files?.[0];
      if (!f) return;
      try { await api.usuarioFoto(u.nome, await prepararFoto(f)); avisar("ok", `Foto de ${u.nome} atualizada.`); carregar(); recarregar(); }
      catch (e) { avisar("erro", (e as Error).message); }
    };
    campo.click();
  };
  const tirarFoto = async (u: Usuario) => {
    try { await api.usuarioFoto(u.nome, null); avisar("ok", `Foto de ${u.nome} removida.`); carregar(); recarregar(); }
    catch (e) { avisar("erro", (e as Error).message); }
  };
  const ativo = async (u: Usuario) => {
    try { await api.usuarioAtivo(u.nome, !u.ativo); avisar("ok", `${u.nome} ${u.ativo ? "desativado" : "ativado"}.`); carregar(); }
    catch (e) { avisar("erro", (e as Error).message); }
  };

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo"><h1>Usuários</h1>
          <p className="sub">Quem entra no app. O administrador grava; o perfil Consulta só vê. A estrela escolhe quem aparece primeiro na entrada deste computador.</p></div>
        <div className="acoes-cab">
          <button className="botao" onClick={() => setSenhaDe("eu")}><KeyRound size={15} aria-hidden="true" /> Trocar a minha senha</button>
          {admin && <button className="botao primario" onClick={() => setNovo(true)}><UserPlus size={15} aria-hidden="true" /> Novo usuário</button>}
        </div>
      </header>
      {admin && !lista && !erro && <Carregando texto="Lendo os usuários…" />}
      {erro && <div className="bloco"><p>{erro}</p><button className="botao" onClick={carregar}>Tentar de novo</button></div>}
      {lista && (
        <div className="bloco">
          <table className="tabela tabela-usuarios">
            <thead><tr><th>Usuário</th><th>Perfil</th><th>Situação</th><th aria-label="Ações"></th></tr></thead>
            <tbody>
              {lista.map((u) => (
                <tr key={u.nome} className={u.ativo ? "" : "inativo"}>
                  <td><button className={`estrela ${favorito === u.nome ? "ativa" : ""}`} onClick={() => favoritar(u.nome)} disabled={!u.ativo}
                              aria-pressed={favorito === u.nome} title={favorito === u.nome ? "Favorito neste computador (clique para tirar)" : "Aparecer primeiro na entrada deste computador"}
                              aria-label={`Favorito: ${u.nome}`}><Star size={14} /></button>
                    <span className="usuario-celula"><Avatar nome={u.nome} foto={u.foto} tamanho={30} versao={versaoFoto} />
                    <strong>{u.nome}</strong>{u.nome === usuario?.nome && <small className="mudo"> · você</small>}</span></td>
                  <td><span className={`selo-perfil ${u.perfil}`}>{u.perfil === "admin" ? "Administrador" : "Consulta"}</span></td>
                  <td>{u.ativo ? "Ativo" : "Desativado"}</td>
                  <td className="acoes-linha"><div className="acoes-botoes">
                    <button className="botao pequeno" onClick={() => trocarFoto(u)} title="Escolher uma imagem (é recortada em quadrado)"><Camera size={13} aria-hidden="true" /> Foto</button>
                    {u.foto && <button className="botao pequeno" onClick={() => tirarFoto(u)}>Tirar foto</button>}
                    <button className="botao pequeno" onClick={() => setRenomeando(u.nome)}><Pencil size={13} aria-hidden="true" /> Renomear</button>
                    {u.nome !== usuario?.nome && <button className="botao pequeno" onClick={() => setSenhaDe(u.nome)}>Trocar senha</button>}
                    {u.nome !== usuario?.nome && <button className="botao pequeno" onClick={() => ativo(u)}>{u.ativo ? "Desativar" : "Ativar"}</button>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {novo && <NovoUsuario aoFechar={() => setNovo(false)} aoCriar={() => { setNovo(false); carregar(); }} />}
      {senhaDe && <TrocarSenha nome={senhaDe} aoFechar={() => setSenhaDe(null)} />}
      {renomeando && <Renomear nome={renomeando} aoFechar={() => setRenomeando(null)} aoRenomear={() => { setRenomeando(null); carregar(); recarregar(); }} />}
    </section>
  );
}

function NovoUsuario({ aoFechar, aoCriar }: { aoFechar: () => void; aoCriar: () => void }) {
  const avisar = useAviso();
  const [nome, setNome] = useState("");
  const [senha, setSenha] = useState("");
  const [perfil, setPerfil] = useState<"consulta" | "admin">("consulta");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviar = async (e: FormEvent) => {
    e.preventDefault(); setEnviando(true); setErro("");
    try { await api.usuarioCriar(nome.trim(), senha, perfil); avisar("ok", `Usuário ${nome.trim()} criado.`); aoCriar(); }
    catch (x) { setErro((x as Error).message); } finally { setEnviando(false); }
  };
  return (
    <Modal titulo="Novo usuário" aoFechar={aoFechar}>
      <form className="form-usuario" onSubmit={enviar}>
        <label>Usuário<input className="campo" name="novo-usuario" autoComplete="off" spellCheck={false} autoFocus required value={nome} onChange={(e) => setNome(e.target.value)} /></label>
        <label>Senha (mínimo 4 caracteres)<input className="campo" type="password" name="nova-senha" autoComplete="new-password" required minLength={4} value={senha} onChange={(e) => setSenha(e.target.value)} /></label>
        <div className="segmentos" role="radiogroup" aria-label="Perfil">
          {([["consulta", "Consulta (só vê)"], ["admin", "Administrador"]] as const).map(([v, t]) => (
            <button key={v} type="button" role="radio" aria-checked={perfil === v} className={perfil === v ? "ativo" : ""} onClick={() => setPerfil(v)}>{t}</button>
          ))}
        </div>
        <p className="entrada-erro" role="alert">{erro}</p>
        <div className="modal-acoes"><button type="button" className="botao" onClick={aoFechar}>Cancelar</button>
          <button className="botao primario" type="submit" disabled={enviando}>{enviando ? "Criando…" : "Criar usuário"}</button></div>
      </form>
    </Modal>
  );
}

function TrocarSenha({ nome, aoFechar }: { nome: string; aoFechar: () => void }) {
  const avisar = useAviso();
  const minha = nome === "eu";
  const [atual, setAtual] = useState("");
  const [nova, setNova] = useState("");
  const [confirma, setConfirma] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviar = async (e: FormEvent) => {
    e.preventDefault(); setErro("");
    if (nova !== confirma) { setErro("As senhas não conferem."); return; }
    setEnviando(true);
    try {
      if (minha) await api.minhaSenha(atual, nova); else await api.usuarioSenha(nome, nova);
      avisar("ok", minha ? "Sua senha foi trocada." : `Senha de ${nome} trocada.`); aoFechar();
    } catch (x) { setErro((x as Error).message); } finally { setEnviando(false); }
  };
  return (
    <Modal titulo={minha ? "Trocar a minha senha" : `Trocar a senha de ${nome}`} aoFechar={aoFechar}>
      <form className="form-usuario" onSubmit={enviar}>
        {minha && <label>Senha atual<input className="campo" type="password" name="senha-atual" autoComplete="current-password" autoFocus required value={atual} onChange={(e) => setAtual(e.target.value)} /></label>}
        <label>Nova senha (mínimo 4 caracteres)<input className="campo" type="password" name="nova-senha" autoComplete="new-password" autoFocus={!minha} required minLength={4} value={nova} onChange={(e) => setNova(e.target.value)} /></label>
        <label>Confirme a nova senha<input className="campo" type="password" name="confirma-senha" autoComplete="new-password" required value={confirma} onChange={(e) => setConfirma(e.target.value)} /></label>
        <p className="entrada-erro" role="alert">{erro}</p>
        <div className="modal-acoes"><button type="button" className="botao" onClick={aoFechar}>Cancelar</button>
          <button className="botao primario" type="submit" disabled={enviando}>{enviando ? "Gravando…" : "Trocar senha"}</button></div>
      </form>
    </Modal>
  );
}

function Renomear({ nome, aoFechar, aoRenomear }: { nome: string; aoFechar: () => void; aoRenomear: () => void }) {
  const avisar = useAviso();
  const [novo, setNovo] = useState(nome);
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviar = async (e: FormEvent) => {
    e.preventDefault(); setErro(""); setEnviando(true);
    try { await api.usuarioRenomear(nome, novo.trim()); avisar("ok", `${nome} agora se chama ${novo.trim()}.`); aoRenomear(); }
    catch (x) { setErro((x as Error).message); } finally { setEnviando(false); }
  };
  return (
    <Modal titulo={`Renomear ${nome}`} aoFechar={aoFechar}>
      <form className="form-usuario" onSubmit={enviar}>
        <label>Novo nome<input className="campo" name="novo-nome" autoComplete="off" spellCheck={false} autoFocus required value={novo} onChange={(e) => setNovo(e.target.value)} /></label>
        <p className="nota">A senha continua a mesma. O histórico antigo guarda o nome da época.</p>
        <p className="entrada-erro" role="alert">{erro}</p>
        <div className="modal-acoes"><button type="button" className="botao" onClick={aoFechar}>Cancelar</button>
          <button className="botao primario" type="submit" disabled={enviando || !novo.trim() || novo.trim() === nome}>{enviando ? "Gravando…" : "Renomear"}</button></div>
      </form>
    </Modal>
  );
}
