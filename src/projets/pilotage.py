"""Planning et budget : import, rapprochement, écarts, propagation des retards. Aucun LLM : ce sont des calculs."""

from __future__ import annotations

import csv
import sqlite3
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from graphlib import TopologicalSorter
from pathlib import Path

NS = {"p": "http://schemas.microsoft.com/project"}


def ouvrir(chemin: str = ":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(chemin, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
    return con


def jours_ouvres(debut: date, fin: date) -> int:
    """Nombre de jours ouvrés entre deux dates (négatif si fin < début). Les jours fériés ne sont pas gérés."""
    if fin < debut:
        return -jours_ouvres(fin, debut)
    return sum((debut + timedelta(d)).weekday() < 5 for d in range(1, (fin - debut).days + 1))


def ajouter_jours(jour: date, n: int) -> date:
    while n > 0:
        jour += timedelta(1)
        n -= jour.weekday() < 5
    return jour


def importer_planning(con, chemin: Path) -> None:
    """Lit un planning enregistré au format XML par Microsoft Project."""
    racine = ET.parse(chemin).getroot()

    def lire(noeud, cle):
        v = noeud.findtext(f"p:{cle}", namespaces=NS)
        if v is None:
            raise ValueError(f"{chemin.name} : champ {cle} absent")
        return v
    projet = lire(racine, "Name")
    con.execute("INSERT INTO projet VALUES (?, ?)", (projet, lire(racine, "Title")))
    taches = racine.findall("p:Tasks/p:Task", NS)
    codes = {lire(t, "UID"): lire(t, "WBS") for t in taches}
    for t in taches:
        debut, fin = lire(t, "Start")[:10], lire(t, "Finish")[:10]
        con.execute("INSERT INTO tache (projet, code, nom, jalon, debut_ref, fin_ref, fin_estimee, source)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (projet, lire(t, "WBS"), lire(t, "Name"), int(lire(t, "Milestone")), debut, fin, fin, chemin.name))
    for t in taches:
        for a in t.findall("p:PredecessorLink/p:PredecessorUID", NS):
            con.execute("INSERT INTO dependance VALUES (?, ?, ?)", (projet, codes[a.text], lire(t, "WBS")))


def importer_suivi(con, chemin: Path) -> list[str]:
    """Rapproche le tableur de suivi et le planning. Renvoie les lignes sans tâche correspondante."""
    inconnues = []
    with chemin.open(encoding="utf-8") as f:
        for n, r in enumerate(csv.DictReader(f, delimiter=";"), 2):
            date.fromisoformat(r["fin_estimee"])
            c = con.execute("UPDATE tache SET avancement = ?, fin_estimee = ? WHERE projet = ? AND code = ?",
                            (int(r["avancement"]), r["fin_estimee"], r["projet"], r["tache"]))
            if not c.rowcount:
                inconnues.append(f"{chemin.name}, ligne {n} : tâche {r['tache']} absente du planning {r['projet']}")
    return inconnues


def importer_budget(con, chemin: Path) -> None:
    with chemin.open(encoding="utf-8") as f:
        con.executemany("INSERT INTO budget VALUES (:projet, :poste, :reference, :engage, :consomme, :reste_a_faire)",
                        csv.DictReader(f, delimiter=";"))


def projeter(con) -> None:
    """Propage les retards : une tâche ne commence pas avant la fin projetée de ses prédécesseurs."""
    for (projet,) in con.execute("SELECT code FROM projet").fetchall():
        taches = {t["code"]: t for t in con.execute("SELECT * FROM tache WHERE projet = ?", (projet,))}
        avant: dict[str, set] = {c: set() for c in taches}
        for d in con.execute("SELECT avant, apres FROM dependance WHERE projet = ?", (projet,)):
            avant[d["apres"]].add(d["avant"])
        fins: dict[str, date] = {}
        for c in TopologicalSorter(avant).static_order():        # lève CycleError si le planning boucle
            t = taches[c]
            fin, debut_ref, fin_ref = (date.fromisoformat(t[k]) for k in ("fin_estimee", "debut_ref", "fin_ref"))
            if avant[c] and t["avancement"] < 100:
                demarrage = ajouter_jours(max(fins[a] for a in avant[c]), 1)
                if demarrage > debut_ref:
                    fin = max(fin, ajouter_jours(demarrage, jours_ouvres(debut_ref, fin_ref)))
            fins[c] = fin
            con.execute("UPDATE tache SET fin_projetee = ? WHERE projet = ? AND code = ?", (fin.isoformat(), projet, c))


def ecarts(con) -> list[dict]:
    res = []
    for t in con.execute("SELECT * FROM tache ORDER BY projet, code"):
        ref, saisie, proj = (date.fromisoformat(t[k]) for k in ("fin_ref", "fin_estimee", "fin_projetee"))
        res.append(dict(t) | {"retard": jours_ouvres(ref, proj), "retard_saisi": jours_ouvres(ref, saisie)})
    return res


def budgets(con, seuil: float = 0.05) -> list[dict]:
    """Estimation à terminaison = consommé + reste à faire. Alerte au-delà du seuil par rapport à la référence."""
    res = []
    for b in con.execute("SELECT * FROM budget ORDER BY projet, poste"):
        fin = b["consomme"] + b["reste_a_faire"]
        ecart = fin - b["reference"]
        res.append(dict(b) | {"terminaison": fin, "ecart": ecart, "alerte": ecart > seuil * b["reference"]})
    return res


def charger(con, dossier: Path) -> list[str]:
    for f in sorted(dossier.glob("*.xml")):
        importer_planning(con, f)
    inconnues = importer_suivi(con, dossier / "suivi.csv")
    importer_budget(con, dossier / "budget.csv")
    con.executemany("INSERT OR IGNORE INTO anomalie VALUES (?)", [(i,) for i in inconnues])
    projeter(con)
    con.commit()
    return inconnues
