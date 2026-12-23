"""Commandes : collecter, analyser, lister, purger."""

from __future__ import annotations

import argparse
from datetime import date, timedelta

from . import boamp, stockage
from .config import charger


def main() -> None:
    p = argparse.ArgumentParser(prog="veille", description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("collecter").add_argument("--jours", type=int, default=3)
    s.add_parser("analyser").add_argument("--max", type=int, default=50)
    s.add_parser("lister").add_argument("--statut", default="a_valider")
    s.add_parser("purger")
    o = p.parse_args()
    cfg = charger()

    with stockage.connecter() as con:
        if o.cmd == "collecter":
            from .modeles import encoder

            depuis = (date.today() - timedelta(days=o.jours)).isoformat()
            annonces = list(boamp.collecter(depuis, cfg["collecte"]["mots_cles"], cfg["collecte"]["cpv"]).values())
            vecteurs = encoder([a.texte for a in annonces]) if annonces else []
            n = sum(stockage.ajouter(con, a.dict(), v) for a, v in zip(annonces, vecteurs, strict=True))
            print(f"{len(annonces)} annonces trouvées, {n} nouvelles")
        elif o.cmd == "analyser":
            from .analyse import construire
            from .modeles import LLMLocal

            graphe = construire(LLMLocal())
            for a in stockage.a_analyser(con)[:o.max]:
                etat = graphe.invoke({"texte": a["texte"], "similarite": 1.0})
                stockage.proposer(con, a["id"], etat, cfg["analyse"]["modele_llm"])
                con.commit()
                print(a["id"], etat["statut"], etat["motif"], flush=True)
        elif o.cmd == "lister":
            for r in stockage.lister(con, o.statut):
                print(f"[{r['note']}] {r['id']} {r['objet'][:90]} | {r['acheteur'][:40]} | {r['date_limite']}")
        elif o.cmd == "purger":
            print(stockage.purger(con, cfg["conservation_jours"]), "annonces supprimées")


if __name__ == "__main__":
    main()
