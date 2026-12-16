"""Inicia o app Hoth: servidor local em 127.0.0.1 e abre a janela do app.

    python -m hoth.web.servidor [--porta 8765] [--config arquivo.json] [--navegador] [--sem-navegador]

Por padrão abre numa janela própria (Edge WebView2, como um programa). Sem o WebView2, ou com --navegador,
abre no navegador padrão. Fechar a janela encerra o app.
"""
import argparse
import os
import socket
import threading
import time
import webbrowser


def _porta_livre(porta: int) -> int:
    for p in range(porta, porta + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("Nenhuma porta livre entre %d e %d" % (porta, porta + 19))


def _esperar(porta: int, segundos=20):
    fim = time.time() + segundos
    while time.time() < fim:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", porta)) == 0:
                return True
        time.sleep(0.2)
    return False


def barra_de_titulo(titulo: str, escura: bool):
    """Barra de título do Windows clara ou escura, acompanhando o tema do app (Windows 10 2004+ e 11)."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        hwnd = user32.FindWindowW(None, titulo)
        if not hwnd:
            return
        valor = wintypes.BOOL(escura)
        for atributo in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 nas versões antigas do Windows 10)
            if dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(valor), ctypes.sizeof(valor)) == 0:
                break
        # redesenha a moldura na hora (SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0020)
    except (AttributeError, OSError):
        pass   # fora do Windows ou sem a função: fica a barra padrão


def fechar_splash():
    """Fecha a tela de abertura nativa do executável (a imagem que aparece no clique, antes do Python)."""
    try:
        import pyi_splash  # só existe dentro do executável com --splash
        pyi_splash.close()
    except Exception:  # noqa: BLE001 — fora do executável, ou já fechada
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--config", help="hoth.json alternativo (ex.: planilha de teste)")
    ap.add_argument("--navegador", action="store_true", help="abrir no navegador em vez da janela do app")
    ap.add_argument("--sem-navegador", action="store_true", help="só o servidor (testes)")
    a = ap.parse_args()
    import sys
    if sys.stdout is None or sys.stderr is None:  # executável sem console: mensagens vão para um log
        from .. import config
        pasta = config.RAIZ / "Dados" / "logs"
        pasta.mkdir(parents=True, exist_ok=True)
        log = open(pasta / "hoth.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if a.config:
        os.environ["HOTH_CONFIG"] = os.path.abspath(a.config)

    porta = _porta_livre(a.porta)
    url = f"http://127.0.0.1:{porta}"
    if a.sem_navegador:
        import uvicorn

        from .api import app
        fechar_splash()
        print(f"Hoth rodando em {url}")
        uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning")
        return

    estado = {"servidor": None}

    def subir_servidor():
        """O que demora (importar a API, ler a planilha na primeira chamada): roda com a janela já aberta."""
        import uvicorn

        from .api import app
        servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
        estado["servidor"] = servidor
        threading.Thread(target=servidor.run, daemon=True).start()
        _esperar(porta, 60)

    # o servidor (importar a API e começar a ler o banco) sobe JÁ, em paralelo com a criação da janela
    pronto = threading.Event()

    def subir_em_paralelo():
        try:
            subir_servidor()
            from .api import _conteudo
            _conteudo()          # aquece a leitura do banco: o Painel já encontra os dados prontos
        except Exception as e:  # noqa: BLE001 — o erro aparece na tela quando o app pedir os dados
            print(f"Falha ao preparar o servidor: {e}")
        finally:
            pronto.set()
    threading.Thread(target=subir_em_paralelo, daemon=True).start()

    if not a.navegador:
        try:
            import webview
            titulo = "Hoth Finance"

            class Janela:  # chamado pelo app: F11 alterna a tela cheia; a troca de tema muda a barra de título
                def tela_cheia(self):
                    janela.toggle_fullscreen()

                def barra_escura(self, escura):
                    barra_de_titulo(titulo, bool(escura))

            # a janela abre NA HORA com a tela de abertura (a mesma do index.html); o servidor sobe por trás
            janela = webview.create_window(titulo, html=tela_de_abertura(), width=1440, height=900, min_size=(1100, 700),
                                           background_color="#0B0C0E", js_api=Janela())
            janela.events.shown += lambda: (barra_de_titulo(titulo, True), fechar_splash())

            def ao_abrir():
                pronto.wait(90)
                janela.load_url(url)   # o index.html mostra a mesma abertura até o app ter os primeiros dados
                try:
                    from .api import preferencias_ler
                    barra_de_titulo(titulo, preferencias_ler().get("tema", "escuro") == "escuro")
                except Exception:
                    pass

            webview.start(ao_abrir)
            if estado["servidor"]:
                estado["servidor"].should_exit = True
            return
        except Exception as e:  # sem WebView2: segue no navegador
            print(f"Janela do app indisponível ({e}); abrindo no navegador.")
    pronto.wait(90)
    fechar_splash()
    webbrowser.open(url)
    print(f"Hoth rodando em {url} — feche esta janela para encerrar.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        estado["servidor"].should_exit = True


def tela_de_abertura() -> str:
    """HTML da tela de abertura, tirado do index.html do app (entre os marcadores), para a janela mostrar antes do
    servidor existir. Sem o index (desenvolvimento sem build), uma versão mínima."""
    from pathlib import Path
    idx = Path(__file__).resolve().parent / "static" / "index.html"
    try:
        t = idx.read_text(encoding="utf-8")
        estilo = t.split("<!--abertura-estilo-->", 1)[1].split("<!--/abertura-estilo-->", 1)[0]
        corpo = t.split("<!--abertura-->", 1)[1].split("<!--/abertura-->", 1)[0]
        return f'<!doctype html><html lang="pt-BR"><head><meta charset="UTF-8">{estilo}</head><body>{corpo}</body></html>'
    except (OSError, IndexError):
        return '<html><body style="background:#0b0c0e;color:#ddd;font-family:Segoe UI;display:grid;place-items:center;height:100vh">Abrindo…</body></html>'


if __name__ == "__main__":
    main()
