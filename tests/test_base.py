"""Tests sur une vraie base PostgreSQL (variable VEILLE_DB_TEST), sinon ignorés."""

import os

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient

from veille import api, stockage

URL = os.environ.get("VEILLE_DB_TEST")
pytestmark = pytest.mark.skipif(not URL, reason="VEILLE_DB_TEST absente")
V = np.eye(384, dtype=np.float32)


@pytest.fixture
def con():
    with stockage.connecter(URL) as c:
        c.execute("TRUNCATE annonce, opportunite, journal")
        c.commit()
        yield c


def annonce(i="26-1", objet="Banc d'essai"):
    return dict(id=i, objet=objet, acheteur="Université", date_parution="2026-12-23", date_limite=None,
                departements=["66"], cpv=[], texte=objet, url="https://www.boamp.fr/x")


def remplir(con):
    stockage.ajouter(con, annonce(), V[0])
    stockage.proposer(con, "26-1", {"statut": "a_valider", "note": 3, "motif": "note 3/3"}, "test")
    con.commit()


def test_republication_ignoree(con):
    assert stockage.ajouter(con, annonce(), V[0])
    assert not stockage.ajouter(con, annonce("26-2", "BANC D’ESSAI"), V[1])


def test_recherche_vectorielle(con):
    stockage.ajouter(con, annonce(), V[0])
    stockage.ajouter(con, annonce("26-2", "Balayage"), V[1])
    assert stockage.rechercher(con, V[1])[0]["id"] == "26-2"


def test_validation_sans_humain_refusee_par_la_base(con):
    stockage.ajouter(con, annonce(), V[0])
    con.commit()
    with pytest.raises(psycopg.errors.CheckViolation):
        stockage.proposer(con, "26-1", {"statut": "validee", "motif": "x"}, "test")
    con.rollback()


def test_purge_garde_les_opportunites_validees(con):
    remplir(con)
    stockage.ajouter(con, annonce("26-2", "Balayage"), V[1])
    stockage.decider(con, "26-1", "valider", "commercial")
    con.execute("UPDATE annonce SET collectee_le = now() - interval '400 days'")
    assert stockage.purger(con, 180) == 1
    assert con.execute("SELECT id FROM annonce").fetchall() == [{"id": "26-1"}]


def test_droits_de_l_api(con, monkeypatch):
    remplir(con)
    for k, v in (("VEILLE_DB", URL), ("VEILLE_JETON_LECTURE", "lire"), ("VEILLE_JETON_DECISION", "decider")):
        monkeypatch.setenv(k, v)
    c = TestClient(api.app)
    assert c.get("/opportunites").status_code == 403
    assert len(c.get("/opportunites", headers={"X-Jeton": "lire"}).json()) == 1
    assert c.post("/opportunites/26-1/valider", headers={"X-Jeton": "lire"}).status_code == 403
    assert c.post("/opportunites/26-1/valider", headers={"X-Jeton": "decider"}).json()["statut"] == "validee"
    assert con.execute("SELECT acteur FROM journal ORDER BY id DESC LIMIT 1").fetchone()["acteur"] == "commercial"


def test_api_sans_jeton_configure_est_fermee(con, monkeypatch):
    monkeypatch.setenv("VEILLE_DB", URL)
    monkeypatch.delenv("VEILLE_JETON_LECTURE", raising=False)
    monkeypatch.delenv("VEILLE_JETON_DECISION", raising=False)
    assert TestClient(api.app).get("/opportunites", headers={"X-Jeton": ""}).status_code == 403
