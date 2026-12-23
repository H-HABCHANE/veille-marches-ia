"""Base PostgreSQL + pgvector : annonces, fiches CRM, journal des décisions, purge."""

from __future__ import annotations

import hashlib
import os

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from .analyse import normaliser
from .config import RACINE

DECISIONS = {"valider": "validee", "refuser": "refusee"}


def connecter(url: str | None = None) -> psycopg.Connection:
    url = url or os.environ["VEILLE_DB"]
    con = psycopg.connect(url, row_factory=dict_row)
    con.execute((RACINE / "sql" / "schema.sql").read_text(encoding="utf-8"))
    con.commit()
    register_vector(con)
    return con


def empreinte(objet: str, acheteur: str) -> str:
    return hashlib.sha256(f"{normaliser(objet)}|{normaliser(acheteur)}".encode()).hexdigest()


def journaliser(con, acteur: str, action: str, annonce_id: str | None = None, detail: str | None = None) -> None:
    con.execute("INSERT INTO journal (acteur, action, annonce_id, detail) VALUES (%s, %s, %s, %s)",
                (acteur, action, annonce_id, detail))


def ajouter(con, a: dict, vecteur) -> bool:
    """Ajoute une annonce. Renvoie False si elle est déjà connue (même numéro ou republication)."""
    r = con.execute(
        """INSERT INTO annonce (id, empreinte, objet, acheteur, date_parution, date_limite, departements, cpv,
                                texte, url, vecteur)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id""",
        (a["id"], empreinte(a["objet"], a["acheteur"]), a["objet"], a["acheteur"], a["date_parution"],
         a["date_limite"], a["departements"], a["cpv"], a["texte"], a["url"], vecteur)).fetchone()
    return r is not None


def a_analyser(con) -> list[dict]:
    return con.execute("""SELECT a.id, a.texte FROM annonce a LEFT JOIN opportunite o ON o.annonce_id = a.id
                          WHERE o.annonce_id IS NULL ORDER BY a.date_parution DESC, a.id""").fetchall()


def proposer(con, annonce_id: str, etat: dict, modele: str) -> None:
    con.execute("""INSERT INTO opportunite (annonce_id, statut, note, raison, citation, motif, modele)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (annonce_id, etat["statut"], etat.get("note"), etat.get("raison"), etat.get("citation"),
                 etat["motif"], modele))
    journaliser(con, "agent", "proposition", annonce_id, f"{etat['statut']} : {etat['motif']}")


def decider(con, annonce_id: str, decision: str, role: str) -> bool:
    statut = DECISIONS[decision]
    r = con.execute("""UPDATE opportunite SET statut = %s, decidee_par = %s, maj_le = now()
                       WHERE annonce_id = %s RETURNING annonce_id""", (statut, role, annonce_id)).fetchone()
    if r:
        journaliser(con, role, decision, annonce_id)
    return r is not None


def lister(con, statut: str) -> list[dict]:
    return con.execute("""SELECT a.id, a.objet, a.acheteur, a.date_parution, a.date_limite, a.departements, a.url,
                                 o.statut, o.note, o.raison, o.citation, o.motif
                          FROM opportunite o JOIN annonce a ON a.id = o.annonce_id
                          WHERE o.statut = %s ORDER BY o.note DESC NULLS LAST, a.date_limite""", (statut,)).fetchall()


def rechercher(con, vecteur, limite: int = 5) -> list[dict]:
    return con.execute("""SELECT id, objet, acheteur, url, 1 - (vecteur <=> %s) AS similarite
                          FROM annonce ORDER BY vecteur <=> %s LIMIT %s""", (vecteur, vecteur, limite)).fetchall()


def purger(con, jours: int) -> int:
    """Supprime les annonces anciennes qui n'ont pas été validées par un humain."""
    n = con.execute("""DELETE FROM annonce a WHERE a.collectee_le < now() - make_interval(days => %s)
                       AND NOT EXISTS (SELECT 1 FROM opportunite o WHERE o.annonce_id = a.id
                                       AND o.statut = 'validee')""", (jours,)).rowcount
    journaliser(con, "systeme", "purge", detail=f"{n} annonces de plus de {jours} jours")
    return n
