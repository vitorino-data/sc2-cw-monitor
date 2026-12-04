"""Verificações rápidas que rodam no CI (não acessam a API do SC2 Pulse)."""
import json
import sys
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "coletor"))

from sc2pulse import SC2Pulse, _race_from_team, format_matchup, main_race, race_profiles  # noqa: E402


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

    def test_times(self):
        self.assertTrue(self.cfg["times"])
        ids = [c["id"] for t in self.cfg["times"] for c in t["clas"]]
        self.assertEqual(len(ids), len(set(ids)), "um clã aparece em dois times")
        for t in self.cfg["times"]:
            self.assertTrue(t["nome"])
            for c in t["clas"]:
                self.assertIsInstance(c["id"], int)

    def test_divisoes(self):
        for d in self.cfg["divisoes"]:
            limites = [v["mmr_max"] for v in d["vagas"]]
            self.assertTrue(all(isinstance(x, int) and x > 0 for x in limites), d["nome"])
            for v in d["vagas"]:
                self.assertIsInstance(v.get("sem_off_race", False), bool, v["nome"])

    def test_sem_off_race_divisao_2(self):
        d2 = next(d for d in self.cfg["divisoes"] if d["nome"] == "Divisão 2")
        travadas = sorted(v["mmr_max"] for v in d2["vagas"] if v.get("sem_off_race"))
        self.assertEqual(travadas, [3500, 3800])

    def test_meu_time_existe(self):
        if self.cfg.get("meu_time"):
            self.assertIn(self.cfg["meu_time"], [t["nome"] for t in self.cfg["times"]])


class HelpersTest(unittest.TestCase):
    def test_legacy_uids(self):
        self.assertEqual(SC2Pulse.legacy_uids(1, 123)[0], "201-0-1-1.123.1")
        self.assertEqual(len(SC2Pulse.legacy_uids(1, 123)), 4)

    def test_race_from_team(self):
        self.assertEqual(_race_from_team({"team": {"legacyUid": "201-0-1-1.123.3"}}), "Z")
        self.assertIsNone(_race_from_team({"team": {}}))

    def test_format_matchup(self):
        self.assertEqual(format_matchup({"W": 3, "L": 1}), "3-1 (75%)")
        self.assertEqual(format_matchup({"W": 0, "L": 0}), "-")


class RacasJogadasTest(unittest.TestCase):
    def membro(self, race_games):
        return {"members": {"character": {"realm": 1, "battlenetId": 42}, "raceGames": race_games}}

    def test_so_racas_jogadas(self):
        uids = SC2Pulse.played_uids(self.membro({"ZERG": 300, "TERRAN": 2}))
        self.assertEqual(uids, ["201-0-1-1.42.1", "201-0-1-1.42.3"])

    def test_sem_racegames_consulta_todas(self):
        self.assertEqual(len(SC2Pulse.played_uids(self.membro(None))), 4)
        self.assertEqual(len(SC2Pulse.played_uids(self.membro({}))), 4)


class PerfisPorRacaTest(unittest.TestCase):
    uids = ["201-0-1-1.42.1", "201-0-1-1.42.3"]  # Terran e Zerg

    def test_um_perfil_por_raca_jogada(self):
        s90 = {self.uids[0]: {"GAMES": 12, "RATING_MAX": 3400, "RATING_LAST": 3350},
               self.uids[1]: {"GAMES": 80, "RATING_MAX": 4100, "RATING_LAST": 4000}}
        s30 = {self.uids[1]: {"GAMES": 25}}
        racas = race_profiles(self.uids, s90, s30)
        self.assertEqual(racas["Terran"], {"mmr_max_90d": 3400, "mmr_atual": 3350, "jogos_90d": 12, "jogos_30d": 0})
        self.assertEqual(racas["Zerg"]["jogos_30d"], 25)
        self.assertEqual(main_race(racas, {"TERRAN": 900, "ZERG": 100}), "Zerg")  # maior MMR, não mais jogos

    def test_sem_jogos_recentes(self):
        racas = race_profiles(self.uids, {self.uids[0]: {"GAMES": 0}}, {})
        self.assertEqual(racas, {})
        self.assertEqual(main_race(racas, {"TERRAN": 900, "ZERG": 100}), "Terran")
        self.assertEqual(main_race({}, {}), "")


if __name__ == "__main__":
    unittest.main()


sys.path.insert(0, str(ROOT / "servidor"))
import agendada  # noqa: E402


class AtualizacaoDiariaTest(unittest.TestCase):
    def rodar(self, respostas):
        chamadas = []

        def falso(caminho, dados=None):
            chamadas.append((caminho, dados))
            return respostas.pop(0)

        with unittest.mock.patch.object(agendada, "_chamar", falso), \
             unittest.mock.patch.dict(agendada.os.environ, {"CODIGO_ATUALIZACAO": "abc"}):
            return agendada.executar(pausa=0), chamadas

    def test_pede_matchups_e_espera_terminar(self):
        codigo, chamadas = self.rodar([
            {"ok": True, "rodando": True},
            {"rodando": True},
            {"rodando": False, "ok": True},
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual(chamadas[0], ("/atualizar", {"codigo": "abc", "matchups": True}))

    def test_espera_a_manual_e_depois_roda_a_completa(self):
        codigo, chamadas = self.rodar([
            {"ok": True, "ja_rodando": True, "rodando": True},
            {"rodando": False, "ok": True},
            {"ok": True, "rodando": True},
            {"rodando": False, "ok": True},
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual([c[0] for c in chamadas], ["/atualizar", "/status", "/atualizar", "/status"])

    def test_falha_da_coleta(self):
        codigo, _ = self.rodar([{"ok": True, "rodando": True}, {"rodando": False, "ok": False, "erro": "x"}])
        self.assertEqual(codigo, 1)

    def test_sem_codigo(self):
        with unittest.mock.patch.dict(agendada.os.environ, {"CODIGO_ATUALIZACAO": ""}):
            self.assertEqual(agendada.executar(pausa=0), 2)
