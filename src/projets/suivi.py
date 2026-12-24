"""Suivi des actions : proposition de l'IA, décision humaine, clôture avec preuve, relances."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta


def enregistrer(con: sqlite3.Connection, cr: dict, elements: list[dict]) -> None:
    con.execute("INSERT OR IGNORE INTO document VALUES (?, ?, ?, ?)",
                (cr["code"], cr["projet"], cr["jour"], "\n".join(cr["lignes"])))
    con.executemany(
        "INSERT OR IGNORE INTO element (document, ligne, type, citation, responsable, echeance)"
        " VALUES (:document, :ligne, :type, :citation, :responsable, :echeance)",
        [e | {"document": cr["code"]} for e in elements])
    con.commit()


def decider(con, ident: int, valider: bool, par: str, responsable: str | None = None,
            echeance: str | None = None) -> bool:
    """La personne peut corriger le responsable et l'échéance en validant. Une décision ne se prend qu'une fois."""
    if echeance:
        date.fromisoformat(echeance)
    c = con.execute("UPDATE element SET statut = ?, decide_par = ?, responsable = coalesce(?, responsable),"
                    " echeance = coalesce(?, echeance) WHERE id = ? AND statut = 'propose'",
                    ("valide" if valider else "refuse", par, responsable, echeance, ident))
    con.commit()
    return c.rowcount == 1


def clore(con, ident: int, preuve: str, par: str) -> bool:
    c = con.execute("UPDATE element SET statut = 'clos', preuve = ?, decide_par = ?"
                    " WHERE id = ? AND statut = 'valide' AND type = 'action'", (preuve.strip(), par, ident))
    con.commit()
    return c.rowcount == 1


def relances(con, jour: date, delai: int = 3) -> list[dict]:
    """Actions validées à échéance proche ou dépassée, et celles qui n'ont pas d'échéance."""
    limite = (jour + timedelta(delai)).isoformat()
    lignes = con.execute("SELECT e.*, d.projet FROM element e JOIN document d ON d.code = e.document"
                         " WHERE e.type = 'action' AND e.statut = 'valide' AND (e.echeance IS NULL OR e.echeance <= ?)"
                         " ORDER BY e.echeance IS NULL, e.echeance", (limite,)).fetchall()

    def motif(e):
        if e["echeance"] is None:
            return "sans échéance"
        return "en retard" if e["echeance"] < jour.isoformat() else "échéance proche"
    return [dict(e) | {"motif": motif(e)} for e in lignes]
