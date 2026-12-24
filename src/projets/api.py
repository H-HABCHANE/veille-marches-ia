"""Tableau de bord multi-projets et validation des propositions. Lancer : uvicorn projets.api:app

Lecture libre en local ; décider ou clore demande le jeton PROJETS_JETON.
"""

from __future__ import annotations

import hmac
import os
from datetime import date
from html import escape

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import pilotage, suivi
from .donnees import DOSSIER

STYLE = """body{font:15px/1.5 system-ui;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#1c2733}
table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}
td,th{border-bottom:1px solid #d5dbe1;padding:.35rem .5rem;
text-align:left}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}.a{color:#a3260b;font-weight:600}"""


class Decision(BaseModel):
    valider: bool
    par: str = Field(min_length=2, max_length=40)
    responsable: str | None = Field(None, max_length=40)
    echeance: date | None = None


class Cloture(BaseModel):
    preuve: str = Field(min_length=3, max_length=300)
    par: str = Field(min_length=2, max_length=40)


def tableau(titre: str, entetes: list[str], lignes: list[tuple]) -> str:
    """Les nombres sont alignés à droite ; un texte qui commence par « ! » est mis en alerte."""
    def case(v):
        if isinstance(v, int | float):
            return f'<td class="n">{v:,.0f}</td>'.replace(",", " ")
        v = str(v)
        return f'<td class="a">⚠ {escape(v[1:])}</td>' if v.startswith("!") else f"<td>{escape(v)}</td>"
    corps = "".join("<tr>" + "".join(map(case, li)) + "</tr>" for li in lignes) or "<tr><td>Rien à signaler</td></tr>"
    return f"<h2>{escape(titre)}</h2><table><tr>{''.join(f'<th>{escape(e)}</th>' for e in entetes)}</tr>{corps}</table>"


def page(con, inconnues: list[str], jour: date) -> str:
    retards = [(t["projet"], t["nom"], "Jalon" if t["jalon"] else "Tâche", t["fin_ref"], t["fin_projetee"],
                f"!{t['retard']} jours" + (" (absent du tableur)" if t["retard_saisi"] < t["retard"] else ""))
               for t in pilotage.ecarts(con) if t["retard"] > 0]
    budgets = [(b["projet"], b["poste"], b["reference"], b["engage"], b["consomme"], b["reste_a_faire"],
                b["terminaison"], f"!{b['ecart']:+.0f}" if b["alerte"] else f"{b['ecart']:+.0f}")
               for b in pilotage.budgets(con)]
    a_valider = [(e["id"], e["type"], e["citation"], e["responsable"] or "", e["echeance"] or "", e["document"])
                 for e in con.execute("SELECT * FROM element WHERE statut = 'propose' ORDER BY id")]
    relances = [(e["projet"], e["citation"], e["responsable"] or "", e["echeance"] or "", f"!{e['motif']}")
                for e in suivi.relances(con, jour)]
    return (f"<!doctype html><html lang=fr><meta charset=utf-8><title>Suivi des projets</title><style>{STYLE}</style>"
            f"<h1>Suivi des projets</h1><p>Données fictives. Situation au {jour:%d/%m/%Y}.</p>"
            + tableau("Retards", ["Projet", "Élément", "Type", "Fin prévue", "Fin projetée", "Retard"], retards)
            + tableau("Budget (euros)", ["Projet", "Poste", "Référence", "Engagé", "Consommé", "Reste à faire",
                                         "À terminaison", "Écart"], budgets)
            + tableau("Actions à relancer", ["Projet", "Action", "Responsable", "Échéance", "Motif"], relances)
            + tableau("Proposé par l'IA, à valider", ["N°", "Type", "Citation", "Responsable", "Échéance", "Source"],
                      a_valider)
            + tableau("Incohérences d'import", ["Détail"], [(i,) for i in inconnues]))


def creer(con=None, inconnues: list[str] | None = None, jour: date | None = None) -> FastAPI:
    if con is None:
        con = pilotage.ouvrir(os.environ.get("PROJETS_DB", ":memory:"))
        if not con.execute("SELECT 1 FROM projet").fetchone():
            inconnues = pilotage.charger(con, DOSSIER)
    app = FastAPI(title="Suivi des projets")

    def autoriser(jeton: str | None):
        attendu = os.environ.get("PROJETS_JETON", "")
        if not attendu or not hmac.compare_digest((jeton or "").encode(), attendu.encode()):
            raise HTTPException(401, "jeton invalide")

    @app.get("/", response_class=HTMLResponse)
    async def accueil():
        return page(con, inconnues or [], jour or date.today())

    @app.get("/elements")
    async def elements(statut: str = "propose"):
        return [dict(e) for e in con.execute("SELECT * FROM element WHERE statut = ? ORDER BY id", (statut,))]

    @app.post("/elements/{ident}/decision")
    async def decision(ident: int, d: Decision, x_jeton: str | None = Header(None)):
        autoriser(x_jeton)
        ech = d.echeance.isoformat() if d.echeance else None
        if not suivi.decider(con, ident, d.valider, d.par, d.responsable, ech):
            raise HTTPException(409, "élément absent ou déjà décidé")
        return {"ok": True}

    @app.post("/elements/{ident}/cloture")
    async def cloture(ident: int, c: Cloture, x_jeton: str | None = Header(None)):
        autoriser(x_jeton)
        if not suivi.clore(con, ident, c.preuve, c.par):
            raise HTTPException(409, "seule une action validée peut être close")
        return {"ok": True}
    return app


def __getattr__(nom: str):                    # « app » n'est créée que si uvicorn la demande
    if nom == "app":
        return creer()
    raise AttributeError(nom)
