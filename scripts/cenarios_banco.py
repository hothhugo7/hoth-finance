"""Roda os cenários comparados planilha-cópia × banco-cópia a partir de uma planilha (que só é COPIADA).

    .venv\\Scripts\\python.exe scripts\\cenarios_banco.py <planilha de origem> <pasta de trabalho> [nome do cenário ...]
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.cenarios import rodar  # noqa: E402

if __name__ == "__main__":
    origem, pasta = Path(sys.argv[1]), Path(sys.argv[2])
    t = time.perf_counter()
    r = rodar(origem, pasta, so=sys.argv[3:] or None, progresso=lambda m: print(m, flush=True))
    ok = sum(1 for x in r if x["ok"])
    print(f"\n{ok}/{len(r)} cenários iguais · {time.perf_counter() - t:.0f}s")
    for x in r:
        if not x["ok"]:
            print("✗", x["nome"])
            for d in x["diferencas"][:8]:
                print("    ", d)
    (pasta / "resultado.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
