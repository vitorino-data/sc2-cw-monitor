#!/usr/bin/env python3
"""Envia ao volume do Databricks os CSVs diários do SC2 CW Monitor que ainda não estão lá.

Só envia dias já encerrados em UTC: o CSV do dia cresce a cada coleta, e o Auto Loader
lê cada arquivo uma vez só. Como compara a pasta com o volume, recupera atrasos sozinho.

Variáveis de ambiente:
  DATABRICKS_HOST    ex.: https://dbc-xxxx.cloud.databricks.com
  DATABRICKS_TOKEN   token com o escopo "files"
  DATABRICKS_VOLUME  pasta de destino no volume
  SC2_HIST_DIR       pasta dos CSVs

Uso: enviar_databricks.py [--simular]   (--simular só mostra o que seria enviado)
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# Uma coleta iniciada às 23:59 UTC ainda grava no arquivo de ontem depois da meia-noite.
FOLGA = timedelta(minutes=30)


def dias_encerrados(pasta: Path, agora: datetime) -> list[Path]:
    """CSVs com nome AAAA-MM-DD.csv de dias que já terminaram em UTC, do mais antigo ao mais novo."""
    limite = (agora - FOLGA).date()
    encerrados = []
    for arquivo in sorted(pasta.glob("*.csv")):
        try:
            dia = date.fromisoformat(arquivo.stem)
        except ValueError:
            continue
        if dia < limite:
            encerrados.append(arquivo)
    return encerrados


class Volume:
    """Acesso mínimo a uma pasta de volume pela Files API."""

    def __init__(self, host: str, token: str, pasta: str):
        self.host = host.rstrip("/")
        self.token = token
        self.pasta = pasta.rstrip("/")

    def _chamar(self, metodo: str, caminho: str, corpo: bytes | None = None) -> bytes:
        pedido = urllib.request.Request(self.host + caminho, data=corpo, method=metodo)
        pedido.add_header("Authorization", f"Bearer {self.token}")
        if corpo is not None:
            pedido.add_header("Content-Type", "application/octet-stream")
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            return resposta.read()

    def listar(self) -> set[str]:
        nomes, pagina = set(), None
        while True:
            consulta = "?" + urllib.parse.urlencode({"page_token": pagina}) if pagina else ""
            caminho = "/api/2.0/fs/directories" + urllib.parse.quote(self.pasta) + consulta
            resposta = json.loads(self._chamar("GET", caminho))
            nomes.update(item["name"] for item in resposta.get("contents", []))
            pagina = resposta.get("next_page_token")
            if not pagina:
                return nomes

    def enviar(self, arquivo: Path) -> None:
        # overwrite=false: um arquivo já enviado nunca é trocado, porque não seria relido
        destino = urllib.parse.quote(f"{self.pasta}/{arquivo.name}")
        self._chamar("PUT", f"/api/2.0/fs/files{destino}?overwrite=false", arquivo.read_bytes())


def sincronizar(volume: Volume, pasta: Path, agora: datetime, simular: bool = False) -> int:
    """Envia o que falta e devolve quantos arquivos faltavam."""
    no_volume = volume.listar()
    faltam = [a for a in dias_encerrados(pasta, agora) if a.name not in no_volume]
    for arquivo in faltam:
        if not simular:
            volume.enviar(arquivo)
        print(f"{'seria enviado' if simular else 'enviado'}: {arquivo.name} ({arquivo.stat().st_size} bytes)")
    print(f"{len(faltam)} arquivo(s) {'a enviar' if simular else 'enviado(s)'}, {len(no_volume)} já no volume")
    return len(faltam)


def main() -> int:
    try:
        host, token, destino, pasta = (
            os.environ[nome]
            for nome in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_VOLUME", "SC2_HIST_DIR")
        )
    except KeyError as erro:
        print(f"ERRO: falta a variável {erro}", file=sys.stderr)
        return 1
    if not host.startswith("https://"):
        print("ERRO: DATABRICKS_HOST precisa começar com https://", file=sys.stderr)
        return 1
    if not Path(pasta).is_dir():
        print(f"ERRO: a pasta {pasta} não existe", file=sys.stderr)
        return 1
    try:
        sincronizar(Volume(host, token, destino), Path(pasta), datetime.now(timezone.utc), "--simular" in sys.argv[1:])
    except urllib.error.HTTPError as erro:
        detalhe = erro.read(500).decode("utf-8", "replace")
        print(f"ERRO: o Databricks respondeu {erro.code}: {detalhe}", file=sys.stderr)
        return 1
    except OSError as erro:  # inclui falha de rede e timeout
        print(f"ERRO: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
