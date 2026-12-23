"""API et page de validation. Lecture et décision demandent chacune leur jeton. Aucun envoi vers l'extérieur."""

from __future__ import annotations

import html
import os
import secrets
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from . import stockage

app = FastAPI(title="Veille des marchés publics", docs_url="/docs")
Statut = Literal["a_valider", "a_examiner", "validee", "refusee", "ecartee"]


def base():
    con = stockage.connecter()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _verifier(jeton: str, *variables: str) -> None:
    attendus = [os.environ.get(v, "") for v in variables]
    if not any(a and secrets.compare_digest(jeton.encode(), a.encode()) for a in attendus):
        raise HTTPException(403, "jeton refusé")


def lecteur(x_jeton: Annotated[str, Header()] = "") -> None:
    _verifier(x_jeton, "VEILLE_JETON_LECTURE", "VEILLE_JETON_DECISION")


def decideur(x_jeton: Annotated[str, Header()] = "") -> None:
    _verifier(x_jeton, "VEILLE_JETON_DECISION")


@app.get("/sante")
def sante() -> dict:
    return {"statut": "ok"}


@app.get("/opportunites", dependencies=[Depends(lecteur)])
def opportunites(statut: Statut = "a_valider", con=Depends(base)) -> list[dict]:
    return stockage.lister(con, statut)


@app.get("/recherche", dependencies=[Depends(lecteur)])
def recherche(q: Annotated[str, Query(min_length=3, max_length=300)], con=Depends(base)) -> list[dict]:
    from .modeles import encoder

    return stockage.rechercher(con, encoder([q], "query")[0])


@app.post("/opportunites/{annonce_id}/{decision}", dependencies=[Depends(decideur)])
def decision(annonce_id: str, decision: Literal["valider", "refuser"], con=Depends(base)) -> dict:
    if not stockage.decider(con, annonce_id, decision, "commercial"):
        raise HTTPException(404, "opportunité inconnue")
    return {"id": annonce_id, "statut": stockage.DECISIONS[decision]}


PAGE = (stockage.RACINE / "src" / "veille" / "page.html")


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    return PAGE.read_text(encoding="utf-8").replace("{{titre}}", html.escape(app.title))
