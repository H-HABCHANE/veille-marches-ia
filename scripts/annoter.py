"""Annotation humaine du jeu d'évaluation. Reprise possible à tout moment.

Les étiquettes provisoires et les réponses de l'agent restent cachées pour ne pas influencer l'annotateur.
Usage : python scripts/annoter.py
"""

import json
import random
from pathlib import Path

FICHIER = Path(__file__).resolve().parents[1] / "data/eval/annonces.jsonl"
CONSIGNE = """Une PME de machines spéciales devrait-elle étudier ce marché ?
  o = oui : conception ou fabrication sur mesure, robotique intégrée, banc d'essai, démantèlement industriel,
            chaudronnerie/tuyauterie, usinage sur plan, rénovation mécanique lourde
  n = non : machine de catalogue, bâtiment, nettoyage, fournitures, logiciel, véhicules
  p = passer, q = quitter
"""


def main():
    annonces = [json.loads(x) for x in FICHIER.read_text(encoding="utf-8").splitlines()]
    reste = [a for a in annonces if a["etiquette_humaine"] is None]
    random.Random(0).shuffle(reste)
    print(CONSIGNE)
    for i, a in enumerate(reste, 1):
        print(f"\n--- {i}/{len(reste)} | {a['acheteur']}\n{a['texte'][:900]}")
        while (r := input("o/n/p/q > ").strip().lower()) not in {"o", "n", "p", "q"}:
            pass
        if r == "q":
            break
        if r != "p":
            a["etiquette_humaine"] = int(r == "o")
            FICHIER.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in annonces), encoding="utf-8")
    print(sum(a["etiquette_humaine"] is not None for a in annonces), "annonces annotées sur", len(annonces))


if __name__ == "__main__":
    main()
