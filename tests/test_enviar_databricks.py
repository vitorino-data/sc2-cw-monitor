"""Testes do envio ao Databricks, com um volume simulado (não acessam a rede)."""
import contextlib
import io
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "servidor"))

from enviar_databricks import dias_encerrados, sincronizar  # noqa: E402


class VolumeFalso:
    def __init__(self, falha_em=None):
        self.arquivos = {}
        self.falha_em = falha_em

    def listar(self):
        return set(self.arquivos)

    def enviar(self, arquivo):
        if arquivo.name == self.falha_em:
            raise OSError("sem rede")
        self.arquivos[arquivo.name] = arquivo.read_bytes()


def utc(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=timezone.utc)


class EnviarDatabricksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        for nome in ("2026-12-25.csv", "2026-12-26.csv", "2026-12-27.csv", "rascunho.csv"):
            (self.pasta / nome).write_text(nome, encoding="utf-8")

    def sincronizar(self, volume, agora, simular=False):
        with contextlib.redirect_stdout(io.StringIO()):
            return sincronizar(volume, self.pasta, agora, simular)

    def test_dia_aberto_fica_de_fora(self):
        nomes = [a.name for a in dias_encerrados(self.pasta, utc(27, 23, 59))]
        self.assertEqual(nomes, ["2026-12-25.csv", "2026-12-26.csv"])

    def test_espera_a_folga_depois_da_meia_noite(self):
        self.assertEqual(len(dias_encerrados(self.pasta, utc(28, 0, 20))), 2)
        self.assertEqual(len(dias_encerrados(self.pasta, utc(28, 0, 35))), 3)

    def test_envia_so_o_que_falta(self):
        volume = VolumeFalso()
        self.assertEqual(self.sincronizar(volume, utc(27, 12)), 2)
        self.assertEqual(self.sincronizar(volume, utc(27, 12)), 0)
        self.assertEqual(self.sincronizar(volume, utc(28, 1)), 1)

    def test_retoma_depois_de_falha(self):
        volume = VolumeFalso(falha_em="2026-12-26.csv")
        with self.assertRaises(OSError):
            self.sincronizar(volume, utc(28, 1))
        self.assertEqual(volume.listar(), {"2026-12-25.csv"})
        volume.falha_em = None
        self.assertEqual(self.sincronizar(volume, utc(28, 1)), 2)

    def test_simular_nao_envia(self):
        volume = VolumeFalso()
        self.assertEqual(self.sincronizar(volume, utc(27, 12), simular=True), 2)
        self.assertEqual(volume.listar(), set())


if __name__ == "__main__":
    unittest.main()
