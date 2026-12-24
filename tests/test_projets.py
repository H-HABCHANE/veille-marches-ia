"""Suivi de projets, sans LLM : calculs, contrôles, base et page web."""

import json
import sqlite3
import zipfile
from datetime import date
from graphlib import CycleError

import pytest
from fastapi.testclient import TestClient

from projets import api, assistant, donnees, extraction, pilotage, suivi

MARDI = date(2027, 1, 12)
LIGNES = ["Nadir envoie la liste avant le 22 janvier.", "Le comité retient le double joint."]
CR = {"code": "CR-X", "projet": "RAME-A", "jour": "2027-01-12", "lignes": LIGNES}


@pytest.fixture
def pilote():
    c = pilotage.ouvrir()
    return c, pilotage.charger(c, donnees.DOSSIER)


def element(**k):
    return json.dumps({"elements": [{"ligne": 1, "type": "action", "citation": LIGNES[0], "responsable": "Nadir",
                                     "echeance": "avant le 22 janvier"} | k]})


def test_retard_propage_meme_si_le_tableur_ne_le_dit_pas(pilote):
    con, inconnues = pilote
    reception = next(t for t in pilotage.ecarts(con) if t["code"] == "A5")
    assert reception["retard_saisi"] == 0 and reception["retard"] == 10
    assert len(inconnues) == 1 and "Z9" in inconnues[0]


def test_sans_retard_rien_ne_bouge(pilote):
    con, _ = pilote
    con.execute("UPDATE tache SET fin_estimee = fin_ref")
    pilotage.projeter(con)
    assert all(t["retard"] == 0 for t in pilotage.ecarts(con))


def test_planning_en_boucle_refuse(pilote):
    con, _ = pilote
    con.execute("INSERT INTO dependance VALUES ('RAME-A', 'A5', 'A1')")
    with pytest.raises(CycleError):
        pilotage.projeter(con)


def test_budget_a_terminaison(pilote):
    b = {(x["projet"], x["poste"]): x for x in pilotage.budgets(pilote[0])}
    assert b["RAME-B", "Sous-traitance"]["terminaison"] == 71000 and b["RAME-B", "Sous-traitance"]["alerte"]
    assert not b["DEPOT-C", "Génie civil"]["alerte"]


@pytest.mark.parametrize("texte, attendu", [
    ("avant le 22 janvier", "2027-01-22"), ("échéance 12/02/2027", "2027-02-12"), ("d'ici fin février", "2027-02-28"),
    ("pour la fin du mois", "2027-01-31"), ("sous quinzaine", "2027-01-26"), ("sous huit jours", "2027-01-19"),
    ("d'ici vendredi", "2027-01-15"), ("mardi", "2027-01-19"), ("le 31 février", None), ("rapidement", None)])
def test_dates_relatives(texte, attendu):
    d = extraction.resoudre_date(texte, MARDI)
    assert (d.isoformat() if d else None) == attendu


def test_echeance_de_janvier_vue_en_decembre():
    assert extraction.resoudre_date("avant le 10 janvier", date(2026, 12, 20)) == date(2027, 1, 10)


def test_verification_de_l_extraction():
    def v(r):
        return extraction.verifier(r, LIGNES, ["Nadir", "Sacha"], MARDI)
    assert v(element())[0][0]["echeance"] == "2027-01-22"
    assert v(element(ligne=2))[0][0]["ligne"] == 1                              # mauvaise ligne corrigée
    assert v(element(citation="Nadir démissionne avant lundi."))[0] == []       # phrase inventée
    assert v(element(responsable="Paul"))[0][0]["responsable"] is None          # personne inconnue
    assert v(element(echeance="avant le 30 mars"))[0][0]["echeance"] is None    # échéance inventée
    assert v("pas du json") == ([], ["réponse illisible"])


def test_etiquettes_jamais_dans_le_texte():
    crs = donnees.comptes_rendus()
    assert len(crs) == 9 and not any("[[" in li or "|" in li for c in crs for li in c["lignes"])
    assert {c["partie"] for c in crs} == {"reglage", "test"}


def test_lecture_word(tmp_path):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    corps = "<w:p><w:r><w:t>Nadir envoie </w:t></w:r><w:r><w:t>la liste.</w:t></w:r></w:p><w:p/>"
    with zipfile.ZipFile(tmp_path / "cr.docx", "w") as z:
        z.writestr("word/document.xml", f"<w:document {ns}><w:body>{corps}</w:body></w:document>")
    assert extraction.lire_docx(tmp_path / "cr.docx") == ["Nadir envoie la liste."]


def proposer(con):
    suivi.enregistrer(con, CR, [{"ligne": 1, "type": "action", "citation": LIGNES[0], "responsable": "Nadir",
                                 "echeance": "2027-01-22"}])


def test_rien_n_est_valide_sans_personne(pilote):
    con, _ = pilote
    proposer(con)
    assert suivi.relances(con, date(2027, 2, 1)) == []                          # une proposition n'est pas une action
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE element SET statut = 'valide'")


def test_cycle_de_vie_et_historique(pilote):
    con, _ = pilote
    proposer(con)
    assert not suivi.clore(con, 1, "photo", "Camille")                          # pas encore validée
    assert suivi.decider(con, 1, True, "Camille") and not suivi.decider(con, 1, False, "Sacha")
    assert suivi.relances(con, date(2027, 1, 20))[0]["motif"] == "échéance proche"
    assert suivi.relances(con, date(2027, 1, 25))[0]["motif"] == "en retard"
    with pytest.raises(sqlite3.IntegrityError):
        suivi.clore(con, 1, " ", "Camille")
    con.rollback()
    assert suivi.clore(con, 1, "courriel du 21/01", "Camille") and suivi.relances(con, date(2027, 2, 1)) == []
    assert [tuple(h) for h in con.execute("SELECT avant, apres FROM historique")] == [
        ("propose", "valide"), ("valide", "clos")]


def test_assistant_refuse_une_reponse_non_sourcee():
    p = [{"source": "budget.csv", "texte": "RAME-B : estimation à terminaison 71000 euros"}]

    def c(**k):
        return assistant.controler(json.dumps({"trouve": True, "passage": 1, "citation": "terminaison 71000 euros",
                                               "reponse": "71 000 euros."} | k), p)
    assert c()["source"] == "budget.csv"
    assert c(reponse="72 000 euros.")["source"] is None
    assert c(citation="terminaison 99 euros")["source"] is None
    assert c(passage=4)["source"] is None and c(trouve=False)["reponse"] == assistant.ABSENT


def test_page_et_jeton(pilote, monkeypatch):
    con, _ = pilote
    suivi.enregistrer(con, CR, [{"ligne": 1, "type": "action", "citation": "<script>x</script> Nadir",
                                 "responsable": "Nadir", "echeance": None}])
    monkeypatch.setenv("PROJETS_JETON", "secret-test")
    client = TestClient(api.creer(con, date(2027, 2, 16)))
    html = client.get("/").text
    assert "absent du tableur" in html and "Z9" in html and "<script>" not in html
    corps = {"valider": True, "par": "Camille", "echeance": "2027-02-01"}
    assert client.post("/elements/1/decision", json=corps).status_code == 401
    ok = {"X-Jeton": "secret-test"}
    assert client.post("/elements/1/decision", json=corps, headers=ok).status_code == 200
    assert client.post("/elements/1/decision", json=corps, headers=ok).status_code == 409
    assert "en retard" in client.get("/").text
    monkeypatch.delenv("PROJETS_JETON")
    assert client.post("/elements/1/cloture", json={"preuve": "photo", "par": "Camille"},
                       headers={"X-Jeton": ""}).status_code == 401


def test_demo_sans_llm(tmp_path, monkeypatch):
    from projets.__main__ import main

    monkeypatch.setenv("PROJETS_DB", str(tmp_path / "p.db"))
    main(["demo"])
    main(["demo"])                                                              # relancer ne crée pas de doublon
    con = pilotage.ouvrir(str(tmp_path / "p.db"))
    assert con.execute("SELECT count(*) FROM element WHERE statut = 'propose'").fetchone()[0] == 20
