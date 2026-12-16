import { FormEvent, useState } from "react";
import { Check, LogIn, Star } from "lucide-react";
import { api, EstadoSessao } from "../api";
import { Logo } from "../components/ui";
import { Avatar } from "../components/Avatar";
import "../entrada-clara.css";

/** Tela de entrada (fonte banco). O usuário favorito deste computador (ou o último que entrou) já vem escolhido: basta a
 *  senha. "Outro usuário" mostra os demais cartões. Na primeira vez, cria o administrador. */
type Cartao = EstadoSessao["usuarios"][number];

function CartaoUsuario({ u, ativo, favorito, aoEscolher }: { u: Cartao; ativo: boolean; favorito: boolean; aoEscolher?: () => void }) {
  return (
    <button type="button" className={`entrada-usuario ${ativo ? "ativo" : ""}`} onClick={aoEscolher} aria-pressed={ativo} disabled={!aoEscolher}>
      <Avatar nome={u.nome} foto={u.foto} tamanho={ativo ? 40 : 32} />
      <span className="entrada-usuario-texto"><strong>{u.nome}</strong><small>{u.perfil === "admin" ? "Administrador" : "Consulta"}</small></span>
      {favorito && <Star size={13} className="entrada-favorito" aria-label="Favorito neste computador" />}
      {ativo && aoEscolher && <Check size={15} aria-hidden="true" />}
    </button>
  );
}

export function Entrada({ sessao, aoEntrar }: { sessao: EstadoSessao; aoEntrar: () => void }) {
  const criarAdmin = sessao.precisa_criar_admin;
  const usuarios = sessao.usuarios;
  const inicial = usuarios.find((u) => u.nome === sessao.favorito) ?? usuarios.find((u) => u.nome === sessao.ultimo_usuario) ?? usuarios[0];
  const [nome, setNome] = useState(criarAdmin ? "" : inicial?.nome ?? "");
  const [outros, setOutros] = useState(false);
  const [senha, setSenha] = useState("");
  const [confirma, setConfirma] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const escolhido = usuarios.find((u) => u.nome === nome);

  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    setErro("");
    if (criarAdmin && senha !== confirma) { setErro("As senhas não conferem."); return; }
    setEnviando(true);
    try {
      if (criarAdmin) await api.primeiroAdmin(nome.trim(), senha); else await api.entrar(nome.trim(), senha);
      aoEntrar();
    } catch (x) {
      setErro((x as Error).message);
      setSenha(""); setConfirma("");
    } finally {
      setEnviando(false);
    }
  };
  const escolher = (n: string) => { setNome(n); setOutros(false); setSenha(""); setErro(""); };

  return (
    <div className="entrada">
      <div className="entrada-quadro">
        <form className="entrada-cartao" onSubmit={enviar} aria-labelledby="entrada-titulo">
          <Logo compacto />
          <div className="entrada-titulo">
            <h1 id="entrada-titulo" className="entrada-nome">Hoth Finance</h1>
            <span className="entrada-sub">HOTH SOLUTIONS</span>
          </div>
          {criarAdmin ? (
            <>
              <p className="entrada-texto">Primeiro acesso ao banco de dados: crie o usuário administrador. Só ele grava e cria o acesso de consulta.</p>
              <label className="entrada-campo">Usuário
                <input className="campo" name="usuario" autoComplete="username" spellCheck={false} autoFocus value={nome}
                       onChange={(e) => setNome(e.target.value)} required />
              </label>
            </>
          ) : (
            <div className="entrada-usuarios">
              {escolhido && <CartaoUsuario u={escolhido} ativo favorito={escolhido.nome === sessao.favorito} />}
              {outros && (
                <div className="entrada-outros" role="group" aria-label="Escolha o usuário">
                  {usuarios.filter((u) => u.nome !== nome).map((u) => (
                    <CartaoUsuario key={u.nome} u={u} ativo={false} favorito={u.nome === sessao.favorito} aoEscolher={() => escolher(u.nome)} />
                  ))}
                </div>
              )}
              {usuarios.length > 1 && (
                <button type="button" className="link entrada-trocar" onClick={() => setOutros((x) => !x)} aria-expanded={outros}>
                  {outros ? "Fechar" : "Outro usuário"}
                </button>
              )}
            </div>
          )}
          <label className="entrada-campo">Senha
            <input key={nome} className="campo" type="password" name="senha" autoComplete={criarAdmin ? "new-password" : "current-password"}
                   autoFocus={!criarAdmin} value={senha} onChange={(e) => setSenha(e.target.value)} required minLength={criarAdmin ? 4 : undefined} />
          </label>
          {criarAdmin && (
            <label className="entrada-campo">Confirme a senha
              <input className="campo" type="password" name="confirma" autoComplete="new-password" value={confirma}
                     onChange={(e) => setConfirma(e.target.value)} required />
            </label>
          )}
          <p className="entrada-erro" role="alert" aria-live="polite">{erro}</p>
          <button className="botao primario" type="submit" disabled={enviando || (!criarAdmin && !nome)}>
            <LogIn size={15} aria-hidden="true" /> {enviando ? "Entrando…" : criarAdmin ? "Criar e entrar" : "Entrar"}
          </button>
          <span className="entrada-lema">Finanças com clareza.</span>
        </form>
        <div className="entrada-titanio" aria-hidden="true">
          <span className="entrada-marca-oficial" />
          <span className="entrada-assinatura">Finanças com clareza.</span>
        </div>
      </div>
    </div>
  );
}
