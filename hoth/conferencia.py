"""Extratos só para conferência do contas a pagar (ex.: o Santander de hoje, para ver se os agendados caíram).

Não grava nada nos lançamentos: os movimentos ficam num arquivo à parte (`Dados\\conferencia_extratos.json`) e só
entram na conciliação do contas a pagar. Quando o mesmo movimento é importado de verdade (Importar extrato), o ID é o
mesmo e a cópia de conferência deixa de ser usada. Movimentos com mais de 15 dias saem sozinhos.
"""
import datetime as dt
import json
import os
from pathlib import Path

VALIDADE_DIAS = 15


class Conferencia:
    def __init__(self, arquivo: Path):
        self.arquivo = Path(arquivo)
        try:
            self.dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.dados = {"importacoes": [], "lancamentos": {}}
        self.versao = len(self.dados.get("lancamentos", {}))

    def _gravar(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.dados, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, self.arquivo)
        self.versao += 1

    def adicionar(self, lancamentos: list[dict], arquivo: str, banco: str) -> dict:
        guardados = self.dados.setdefault("lancamentos", {})
        novos = 0
        for l in lancamentos:
            if l["id"] not in guardados:
                novos += 1
            guardados[l["id"]] = {k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in l.items()
                                  if k in ("id", "banco", "data", "descricao", "documento", "valor")}
        datas = [l["data"] for l in lancamentos if isinstance(l.get("data"), dt.date)]
        self.dados.setdefault("importacoes", []).append({
            "arquivo": arquivo, "banco": banco, "quando": dt.datetime.now().isoformat(timespec="seconds"),
            "lidos": len(lancamentos), "novos": novos,
            "de": min(datas).isoformat() if datas else None, "ate": max(datas).isoformat() if datas else None})
        self.dados["importacoes"] = self.dados["importacoes"][-20:]
        self._gravar()
        return {"lidos": len(lancamentos), "novos": novos}

    def lancamentos(self, ids_no_banco: set, hoje: dt.date) -> list[dict]:
        """Movimentos de conferência ainda não importados de verdade e com até 15 dias."""
        saida = []
        for l in self.dados.get("lancamentos", {}).values():
            data = dt.date.fromisoformat(l["data"])
            if l["id"] in ids_no_banco or (hoje - data).days > VALIDADE_DIAS:
                continue
            saida.append({**l, "data": data, "conferencia": True})
        return saida

    def importacoes(self) -> list[dict]:
        return list(reversed(self.dados.get("importacoes", [])))

    def limpar(self):
        self.dados = {"importacoes": [], "lancamentos": {}}
        self._gravar()
