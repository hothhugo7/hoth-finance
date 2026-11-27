"""Instalador do Hoth Finance (vira "Instalar Hoth Finance.exe" com scripts/gerar_instalador.py).

Leva dentro um pacote.zip com o programa (pasta programa/) e as planilhas em uso (pasta planilhas/).
Padrão, sem precisar de administrador:

    %LOCALAPPDATA%\\Hoth Finance\\            programa (Hoth Finance.exe), hoth.json, Dados\\
    %LOCALAPPDATA%\\Hoth Finance\\Planilhas\\ planilha, regras fixas, contas a pagar, fluxo, BKP\\

Reinstalar na mesma pasta atualiza o programa e mantém hoth.json, Dados e todas as planilhas.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
import winreg
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox

NOME = "Hoth Finance"
EXE = "Hoth Finance.exe"
SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
PACOTE = BASE / "pacote.zip"
PADRAO = Path(os.environ.get("LOCALAPPDATA", Path.home())) / NOME

FUNDO, PAINEL, TEXTO, MUDO, PRATA, VERDE = "#0b0c0e", "#16181c", "#f4f5f7", "#9da4af", "#d6d9de", "#4fd08c"


def info_pacote() -> dict:
    with zipfile.ZipFile(PACOTE) as z:
        return json.loads(z.read("info.json").decode("utf-8"))


def chave_existe(caminho: str) -> bool:
    for raiz in (winreg.HKEY_CLASSES_ROOT, winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            winreg.CloseKey(winreg.OpenKey(raiz, caminho))
            return True
        except OSError:
            pass
    return False


def tem_webview2() -> bool:
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for raiz, caminho in ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
                          (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
                          (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}")):
        try:
            with winreg.OpenKey(raiz, caminho) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def app_aberto() -> bool:
    saida = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}"], capture_output=True, text=True,
                           creationflags=SEM_JANELA).stdout
    return EXE.lower() in saida.lower()


def ps(comando: str):
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", comando],
                   check=True, creationflags=SEM_JANELA)


def atalho(destino_lnk: Path, alvo: Path):
    q = lambda p: str(p).replace("'", "''")
    ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(destino_lnk)}');"
       f"$s.TargetPath='{q(alvo)}';$s.WorkingDirectory='{q(alvo.parent)}';$s.IconLocation='{q(alvo)}';$s.Save()")


def pasta_especial(nome: str) -> Path:
    q = {"Desktop": "Desktop", "Programs": "Programs"}[nome]
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{q}')"],
                       capture_output=True, text=True, creationflags=SEM_JANELA)
    return Path(r.stdout.strip())


DESINSTALAR = r"""$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
Get-Process 'Hoth Finance' -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Hoth Finance.lnk') -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Programs')) 'Hoth Finance.lnk') -ErrorAction SilentlyContinue
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HothFinance' -Recurse -ErrorAction SilentlyContinue
Get-ChildItem $pasta | Where-Object { $_.Name -notin @('Planilhas', 'Dados', 'hoth.json') } | Remove-Item -Recurse -Force
Write-Host 'Hoth Finance removido. Ficaram na pasta: Planilhas, Dados e hoth.json (seus dados).'
Read-Host 'Enter para fechar'
"""


from PIL import Image, ImageDraw, ImageTk

LINHA, CAMPO, PAINEL2 = "#2b2f36", "#0f1114", "#1b1e23"


def _logo_arquivo() -> Path | None:
    for p in (BASE / "logo_hoth_horizontal.png", BASE.parent / "hoth" / "assets" / "logo_hoth_horizontal.png"):
        if p.exists():
            return p
    return None


class Arte:
    """Formas arredondadas desenhadas em 4x e reduzidas: bordas lisas, que o Canvas do Tk não faz sozinho."""

    def __init__(self):
        self.cache = {}

    def caixa(self, w, h, r, fundo, borda=None, espessura=1, fundo_pai=FUNDO, degrade=None):
        k = (w, h, r, fundo, borda, espessura, fundo_pai, degrade)
        if k not in self.cache:
            e = 4
            img = Image.new("RGBA", (w * e, h * e), fundo_pai)
            d = ImageDraw.Draw(img)
            caixa = (0, 0, w * e - 1, h * e - 1)
            if degrade:   # prata: degradê na diagonal, como o botão do app
                g = Image.new("RGBA", img.size)
                gd = ImageDraw.Draw(g)
                a, b = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in degrade]
                for x in range(img.size[0] + img.size[1]):
                    t = x / (img.size[0] + img.size[1])
                    gd.line([(x, 0), (x - img.size[1], img.size[1])], fill=tuple(int(a[j] + (b[j] - a[j]) * t) for j in range(3)), width=2)
                mascara = Image.new("L", img.size, 0)
                ImageDraw.Draw(mascara).rounded_rectangle(caixa, r * e, fill=255)
                img.paste(g, (0, 0), mascara)
            else:
                d.rounded_rectangle(caixa, r * e, fill=fundo, outline=borda, width=espessura * e if borda else 0)
            self.cache[k] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
        return self.cache[k]


class Botao(tk.Canvas):
    def __init__(self, pai, texto, comando, arte, largura=120, primario=False, fundo_pai=FUNDO):
        super().__init__(pai, width=largura, height=38, bg=fundo_pai, highlightthickness=0, cursor="hand2")
        self.arte, self.comando, self.ativo = arte, comando, True
        normal = dict(fundo=PAINEL2, borda=LINHA) if not primario else dict(fundo=PRATA, degrade=("#ffffff", "#a6acb4"))
        foco = dict(fundo="#262a30", borda="#4a4f58") if not primario else dict(fundo=PRATA, degrade=("#ffffff", "#c4c9cf"))
        self.imgs = {k: arte.caixa(largura, 38, 19, fundo_pai=fundo_pai, **v) for k, v in (("normal", normal), ("foco", foco))}
        self.imgs["inativo"] = arte.caixa(largura, 38, 19, "#17191d", "#22252a", fundo_pai=fundo_pai)
        self.fundo = self.create_image(0, 0, anchor="nw", image=self.imgs["normal"])
        self.cor = "#0b0c0e" if primario else TEXTO
        self.rotulo = self.create_text(largura / 2, 19, text=texto, fill=self.cor,
                                       font=("Segoe UI Semibold" if primario else "Segoe UI", 10))
        self.bind("<Enter>", lambda e: self.ativo and self.itemconfigure(self.fundo, image=self.imgs["foco"]))
        self.bind("<Leave>", lambda e: self.ativo and self.itemconfigure(self.fundo, image=self.imgs["normal"]))
        self.bind("<Button-1>", lambda e: self.ativo and self.comando())

    def habilitar(self, sim: bool):
        self.ativo = sim
        self.itemconfigure(self.fundo, image=self.imgs["normal" if sim else "inativo"])
        self.itemconfigure(self.rotulo, fill=self.cor if sim else "#5c626b")
        self.configure(cursor="hand2" if sim else "arrow")


class Campo(tk.Canvas):
    """Caixa de texto arredondada com botão Procurar."""

    def __init__(self, pai, var, arte, largura, escolher, fundo_pai=PAINEL):
        super().__init__(pai, width=largura, height=38, bg=fundo_pai, highlightthickness=0)
        self.arte, self.fundo_pai, self.largura = arte, fundo_pai, largura
        w = largura - 112
        self.img_ok = arte.caixa(w, 38, 10, CAMPO, LINHA, fundo_pai=fundo_pai)
        self.img_off = arte.caixa(w, 38, 10, "#121417", "#1f2227", fundo_pai=fundo_pai)
        self.caixa = self.create_image(0, 0, anchor="nw", image=self.img_ok)
        self.entrada = tk.Entry(self, textvariable=var, bd=0, relief="flat", bg=CAMPO, fg=TEXTO, insertbackground=TEXTO,
                                disabledbackground="#121417", disabledforeground="#5c626b", font=("Segoe UI", 10))
        self.create_window(14, 19, anchor="w", window=self.entrada, width=w - 28)
        self.botao = Botao(self, "Procurar…", escolher, arte, largura=100, fundo_pai=fundo_pai)
        self.create_window(largura, 0, anchor="ne", window=self.botao)

    def habilitar(self, sim: bool):
        self.entrada.configure(state="normal" if sim else "disabled")
        self.itemconfigure(self.caixa, image=self.img_ok if sim else self.img_off)
        self.botao.habilitar(sim)


class Chave(tk.Canvas):
    """Liga/desliga em forma de pílula."""

    def __init__(self, pai, texto, var, arte, fundo_pai=PAINEL):
        super().__init__(pai, width=190, height=26, bg=fundo_pai, highlightthickness=0, cursor="hand2")
        self.var = var
        self.on, self.off = arte.caixa(40, 22, 11, VERDE, fundo_pai=fundo_pai), arte.caixa(40, 22, 11, "#2a2e35", fundo_pai=fundo_pai)
        self.bola = arte.caixa(16, 16, 8, "#ffffff", fundo_pai=VERDE), arte.caixa(16, 16, 8, "#c9cdd2", fundo_pai="#2a2e35")
        self.trilho = self.create_image(0, 2, anchor="nw")
        self.ponto = self.create_image(0, 5, anchor="nw")
        self.create_text(52, 13, text=texto, anchor="w", fill=TEXTO, font=("Segoe UI", 10))
        self.bind("<Button-1>", lambda e: (var.set(not var.get()), self.desenhar()))
        self.desenhar()

    def desenhar(self):
        v = self.var.get()
        self.itemconfigure(self.trilho, image=self.on if v else self.off)
        self.itemconfigure(self.ponto, image=self.bola[0] if v else self.bola[1])
        self.coords(self.ponto, 21 if v else 3, 5)


class Instalador(tk.Tk):
    L = 720  # largura útil

    def __init__(self):
        super().__init__()
        self.info = info_pacote()
        self.title(f"Instalar {NOME}")
        self.geometry("800x690")
        self.resizable(False, False)
        self.configure(bg=FUNDO)
        try:
            self.iconbitmap(str(BASE / "hoth.ico"))
        except tk.TclError:
            pass
        self._barra_escura()
        self.arte = Arte()
        self.pasta = tk.StringVar(value=str(PADRAO))
        self.modo = tk.StringVar(value="copia")
        self.pasta_planilhas = tk.StringVar(value=str(PADRAO / "Planilhas"))
        self.planilha_existente = tk.StringVar(value=self.info.get("planilha_rede", ""))
        self.comprovantes = tk.StringVar(value=self.info.get("pasta_comprovantes", ""))
        self.faturas = tk.StringVar(value=self.info.get("pasta_faturas", ""))
        self.atalho_mesa = tk.BooleanVar(value=True)
        self.atalho_menu = tk.BooleanVar(value=True)
        self.abrir = tk.BooleanVar(value=True)
        self.pasta.trace_add("write", lambda *_: self._pasta_mudou())
        self.logo = self._logo()
        self.tela_opcoes()

    def _barra_escura(self):
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            v = ctypes.c_int(1)
            for a in (20, 19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, a, ctypes.byref(v), 4) == 0:
                    break
        except (AttributeError, OSError):
            pass

    def _logo(self):
        """Logo da Hoth com a seta verde do ícone do Hoth Finance, discreta, ao lado do H."""
        arq = _logo_arquivo()
        if not arq:
            return None
        logo = Image.open(arq).convert("RGBA")
        alt = 44
        logo = logo.resize((int(logo.width * alt / logo.height), alt), Image.LANCZOS)
        e = 4
        tela = Image.new("RGBA", ((logo.width + 30) * e, (alt + 6) * e), FUNDO)
        tela.alpha_composite(logo.resize((logo.width * e, alt * e), Image.LANCZOS), (0, 0))
        d = ImageDraw.Draw(tela)
        h = alt * e
        pontos = [(int(h * .55), int(h * .98)), (int(h * .72), int(h * .78)), (int(h * .84), int(h * .9)), (int(h * 1.08), int(h * .62))]
        d.line(pontos, fill=FUNDO, width=int(h * .14), joint="curve")
        d.line(pontos, fill=VERDE, width=int(h * .055), joint="curve")
        x, y = pontos[-1]
        d.polygon([(x + int(h * .05), y - int(h * .05)), (x - int(h * .12), y - int(h * .03)), (x + int(h * .02), y + int(h * .11))], fill=VERDE)
        return ImageTk.PhotoImage(tela.resize((tela.width // e, tela.height // e), Image.LANCZOS))

    # ------------------------------------------------------------------ telas
    def limpar(self):
        for w in self.winfo_children():
            w.destroy()

    def cabecalho(self, titulo, sub):
        topo = tk.Frame(self, bg=FUNDO)
        topo.pack(fill="x", padx=40, pady=(26, 0))
        if self.logo:
            tk.Label(topo, image=self.logo, bg=FUNDO).pack(anchor="w")
        tk.Label(topo, text=titulo, bg=FUNDO, fg=TEXTO, font=("Segoe UI Semibold", 19)).pack(anchor="w", pady=(16, 0))
        tk.Label(topo, text=sub, bg=FUNDO, fg=MUDO, font=("Segoe UI", 9)).pack(anchor="w")

    def cartao(self, altura):
        c = tk.Canvas(self, width=self.L, height=altura, bg=FUNDO, highlightthickness=0)
        c.create_image(0, 0, anchor="nw", image=self.arte.caixa(self.L, altura, 16, PAINEL, "#22252b"))
        c.pack(padx=40, pady=(14, 0))
        return c

    def texto(self, c, x, y, t, cor=TEXTO, tam=10, peso="", **kw):
        return c.create_text(x, y, text=t, anchor="w", fill=cor, font=("Segoe UI" + (" Semibold" if peso else ""), tam), **kw)

    def escolher_pasta(self, var):
        return lambda: var.set(filedialog.askdirectory(initialdir=var.get() or None) or var.get())

    def tela_opcoes(self):
        self.limpar()
        self.cabecalho(f"Instalar {NOME}", f"{self.info.get('versao', '')} · não precisa de administrador")
        L = self.L
        c1 = self.cartao(104)
        self.texto(c1, 22, 24, "Pasta do aplicativo", PRATA, 10, "b")
        c1.create_window(22, 46, anchor="nw", window=Campo(c1, self.pasta, self.arte, L - 44, self.escolher_pasta(self.pasta)))

        c2 = self.cartao(250)
        self.texto(c2, 22, 24, "Planilhas", PRATA, 10, "b")
        self.aviso = self.texto(c2, 120, 24, "", VERDE, 9)
        self.opcoes = {}
        for i, (modo, titulo, campo) in enumerate((
                ("copia", "Instalar as planilhas que vêm no instalador (recomendado)",
                 Campo(c2, self.pasta_planilhas, self.arte, L - 92, self.escolher_pasta(self.pasta_planilhas), PAINEL2)),
                ("existente", "Usar uma planilha que já existe (rede ou outra pasta)",
                 Campo(c2, self.planilha_existente, self.arte, L - 92, lambda: self.planilha_existente.set(
                     filedialog.askopenfilename(filetypes=[("Planilha", "*.xlsx")]) or self.planilha_existente.get()), PAINEL2)))):
            y = 44 + i * 100
            fundo = c2.create_image(16, y, anchor="nw")
            marca = c2.create_image(34, y + 14, anchor="nw")
            self.texto(c2, 60, y + 23, titulo, TEXTO, 10)
            c2.create_window(46, y + 44, anchor="nw", window=campo)
            for item in (fundo, marca):
                c2.tag_bind(item, "<Button-1>", lambda e, m=modo: self._escolher_modo(m))
            self.opcoes[modo] = (fundo, marca, campo)
        self.c2 = c2

        c3 = self.cartao(64)
        self.texto(c3, 22, 32, "Atalhos", PRATA, 10, "b")
        c3.create_window(120, 19, anchor="nw", window=Chave(c3, "Área de Trabalho", self.atalho_mesa, self.arte))
        c3.create_window(330, 19, anchor="nw", window=Chave(c3, "Menu Iniciar", self.atalho_menu, self.arte))

        rodape = tk.Frame(self, bg=FUNDO)
        rodape.pack(fill="x", padx=40, pady=(18, 0))
        tk.Label(rodape, text="Comprovantes e faturas: as mesmas pastas deste computador.", bg=FUNDO, fg=MUDO,
                 font=("Segoe UI", 9)).pack(side="left")
        Botao(rodape, "Instalar", self.confirmar, self.arte, 130, primario=True).pack(side="right")
        Botao(rodape, "Cancelar", self.destroy, self.arte, 110).pack(side="right", padx=10)
        self._pasta_mudou()

    def _escolher_modo(self, modo):
        if not self._atualizacao():
            self.modo.set(modo)
            self._modo_mudou()

    def _atualizacao(self) -> bool:
        return (Path(self.pasta.get()) / "hoth.json").exists()

    def _pasta_mudou(self):
        if not hasattr(self, "c2") or not self.c2.winfo_exists():
            return
        if self._atualizacao():
            self.c2.itemconfigure(self.aviso, text="já instalado nesta pasta: a configuração e as planilhas atuais ficam como estão")
        else:
            self.c2.itemconfigure(self.aviso, text="")
            self.pasta_planilhas.set(str(Path(self.pasta.get()) / "Planilhas"))
        self._modo_mudou()

    def _modo_mudou(self):
        atualizar = self._atualizacao()
        for modo, (fundo, marca, campo) in self.opcoes.items():
            sel = self.modo.get() == modo and not atualizar
            self.c2.itemconfigure(fundo, image=self.arte.caixa(self.L - 32, 92, 12, PAINEL2, PRATA if sel else "#262a30",
                                                                2 if sel else 1, fundo_pai=PAINEL))
            self.c2.itemconfigure(marca, image=self.arte.caixa(18, 18, 9, VERDE if sel else PAINEL2, None if sel else "#5c626b",
                                                                fundo_pai=PAINEL2))
            campo.habilitar(sel)

    # ------------------------------------------------------------- instalar
    def confirmar(self):
        if app_aberto():
            if not messagebox.askyesno(NOME, "O Hoth Finance está aberto. Fechar o app e continuar?\n(Nada é gravado sem você clicar em Gravar.)"):
                return
            subprocess.run(["taskkill", "/IM", EXE, "/F"], capture_output=True, creationflags=SEM_JANELA)
        if self.modo.get() == "existente" and not self._atualizacao() and not Path(self.planilha_existente.get()).is_file():
            messagebox.showwarning(NOME, "Escolha o arquivo da planilha oficial (.xlsx).")
            return
        avisos = []
        if not chave_existe(r"Excel.Application"):
            avisos.append("O Microsoft Excel não foi encontrado. O app abre, mas não consegue gravar na planilha sem ele.")
        if not tem_webview2():
            avisos.append("Falta o Microsoft Edge WebView2 (a janela do app). Sem ele o app abre no navegador. "
                          "Ele pode ser instalado pelo site da Microsoft: https://go.microsoft.com/fwlink/p/?LinkId=2124703")
        if avisos and not messagebox.askokcancel(NOME, "\n\n".join(avisos) + "\n\nContinuar a instalação?"):
            return
        self.tela_progresso()
        threading.Thread(target=self.instalar, daemon=True).start()

    def tela_progresso(self):
        self.limpar()
        self.cabecalho(f"Instalando {NOME}…", "Não feche esta janela.")
        c = self.cartao(110)
        self.etapa = self.texto(c, 24, 34, "Preparando…", TEXTO, 10)
        self.trilho_w = self.L - 48
        c.create_image(24, 60, anchor="nw", image=self.arte.caixa(self.trilho_w, 10, 5, "#262a30", fundo_pai=PAINEL))
        self.barra = c.create_image(24, 60, anchor="nw")
        self.c_prog = c

    def andar(self, texto, feito=None, total=None):
        def f():
            self.c_prog.itemconfigure(self.etapa, text=texto)
            if total:
                w = max(10, int(self.trilho_w * feito / total))
                self.c_prog.itemconfigure(self.barra, image=self.arte.caixa(w, 10, 5, VERDE, fundo_pai="#262a30"))
        self.after(0, f)

    def instalar(self):
        try:
            pasta = Path(self.pasta.get())
            atualizar = self._atualizacao()
            pasta.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(PACOTE) as z:
                prog = [m for m in z.infolist() if m.filename.startswith("programa/") and not m.is_dir()]
                for i, m in enumerate(prog, start=1):
                    destino = pasta / m.filename[len("programa/"):]
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(m) as o, open(destino, "wb") as d:
                        d.write(o.read())
                    if i % 25 == 0 or i == len(prog):
                        self.andar("Copiando o programa…", i, len(prog))
                (pasta / "Dados").mkdir(exist_ok=True)
                if not atualizar:
                    if self.modo.get() == "copia":
                        destino_pl = Path(self.pasta_planilhas.get())
                        (destino_pl / "BKP").mkdir(parents=True, exist_ok=True)
                        for m in z.infolist():
                            if m.filename.startswith("planilhas/") and not m.is_dir():
                                alvo = destino_pl / m.filename[len("planilhas/"):]
                                if not alvo.exists():   # nunca sobrescreve uma planilha que já está lá
                                    alvo.parent.mkdir(parents=True, exist_ok=True)   # Setores\AAAA-MM\...
                                    self.andar(f"Copiando {alvo.name}…")
                                    with z.open(m) as o, open(alvo, "wb") as d:
                                        d.write(o.read())
                        planilha = destino_pl / self.info["planilha_nome"]
                    else:
                        planilha = Path(self.planilha_existente.get())
                    cfg = {"planilha": str(planilha), "pasta_bkp": str(planilha.parent / "BKP"), "manter_backups": 60,
                           "pasta_comprovantes": self.comprovantes.get(), "pasta_faturas": self.faturas.get()}
                    (pasta / "hoth.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            self.andar("Criando atalhos…")
            exe = pasta / EXE
            if self.atalho_mesa.get():
                atalho(pasta_especial("Desktop") / f"{NOME}.lnk", exe)
            if self.atalho_menu.get():
                atalho(pasta_especial("Programs") / f"{NOME}.lnk", exe)
            (pasta / "Desinstalar.ps1").write_text(DESINSTALAR, encoding="utf-8-sig")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\HothFinance") as k:
                for nome, valor in (("DisplayName", NOME), ("DisplayVersion", self.info.get("versao_curta", "")),
                                    ("Publisher", "Hoth Solutions"), ("InstallLocation", str(pasta)), ("DisplayIcon", str(exe)),
                                    ("UninstallString", f'powershell -NoProfile -ExecutionPolicy Bypass -File "{pasta / "Desinstalar.ps1"}"')):
                    winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, valor)
                winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            self.after(0, lambda: self.tela_fim(pasta, atualizar))
        except Exception as e:  # mostra o erro em vez de fechar
            self.after(0, lambda: (messagebox.showerror(NOME, f"A instalação não terminou:\n{e}"), self.tela_opcoes()))

    def tela_fim(self, pasta: Path, atualizar: bool):
        self.limpar()
        self.cabecalho("Atualizado" if atualizar else "Pronto", f"{NOME} está instalado neste computador.")
        cfg = json.loads((pasta / "hoth.json").read_text(encoding="utf-8"))
        c = self.cartao(214)
        for i, (rotulo, valor) in enumerate((("Aplicativo", str(pasta)), ("Planilha", cfg.get("planilha", "")),
                                             ("Versões (BKP)", cfg.get("pasta_bkp", "")))):
            self.texto(c, 24, 30 + i * 62, rotulo, PRATA, 9, "b")
            self.texto(c, 24, 52 + i * 62, valor, TEXTO, 10, width=self.L - 48)
        tk.Label(self, text="Para desinstalar: Configurações do Windows › Aplicativos › Hoth Finance. As planilhas e os dados "
                            "não são apagados.", bg=FUNDO, fg=MUDO, font=("Segoe UI", 9), wraplength=self.L, justify="left"
                 ).pack(anchor="w", padx=40, pady=(14, 0))
        c2 = self.cartao(60)
        c2.create_window(22, 17, anchor="nw", window=Chave(c2, "Abrir agora", self.abrir, self.arte))
        rodape = tk.Frame(self, bg=FUNDO)
        rodape.pack(fill="x", padx=40, pady=(18, 0))

        def concluir():
            if self.abrir.get():
                subprocess.Popen([str(pasta / EXE)], cwd=str(pasta))
            self.destroy()
        Botao(rodape, "Concluir", concluir, self.arte, 130, primario=True).pack(side="right")


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    Instalador().mainloop()
