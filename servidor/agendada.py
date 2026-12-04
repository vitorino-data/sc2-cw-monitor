"""Atualização diária completa (com matchups), disparada pelo timer do systemd.

Pede a coleta à própria API (a mesma do botão "Atualizar dados"), assim as duas
nunca rodam ao mesmo tempo e a página mostra o andamento normalmente. Se uma
atualização manual estiver rodando, espera ela terminar e então roda a completa.

Uso (na VPS, com as variáveis de /etc/sc2-monitor.env):
  python servidor/agendada.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("SC2_API_URL", "http://127.0.0.1:8100")
LIMITE_SEG = 50 * 60  # a API já interrompe a coleta aos 45 minutos


def _chamar(caminho: str, dados: dict | None = None) -> dict:
    req = urllib.request.Request(API + caminho)
    if dados is not None:
        req.data = json.dumps(dados).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _esperar(pausa: float) -> dict:
    fim = time.monotonic() + LIMITE_SEG
    while time.monotonic() < fim:
        estado = _chamar("/status")
        if not estado.get("rodando"):
            return estado
        time.sleep(pausa)
    raise TimeoutError("a coleta não terminou dentro do limite")


def executar(pausa: float = 15) -> int:
    codigo = os.environ.get("CODIGO_ATUALIZACAO", "")
    if not codigo:
        print("CODIGO_ATUALIZACAO não definido (veja /etc/sc2-monitor.env)")
        return 2
    try:
        for _ in range(2):
            resp = _chamar("/atualizar", {"codigo": codigo, "matchups": True})
            if not resp.get("ja_rodando"):
                break
            print("Já havia uma atualização rodando; esperando ela terminar para rodar a completa.")
            _esperar(pausa)
        else:
            print("A API continuou ocupada; atualização diária não iniciada.")
            return 1
        print(f"Atualização completa iniciada em {resp.get('iniciado_em')}")
        estado = _esperar(pausa)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        print(f"Falha na atualização diária: {e}")
        return 1
    if estado.get("ok"):
        print(f"Atualização completa concluída em {estado.get('terminado_em')}")
        return 0
    print(f"Atualização completa falhou: {estado.get('erro')}")
    return 1


if __name__ == "__main__":
    sys.exit(executar())
