"""Calcule les mesures à partir de reports/<nom>.jsonl. Usage : python scripts/rapport.py qwen3-4b [autre...]"""

import json
import statistics
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def wilson(k: int, n: int) -> str:
    """Intervalle de confiance à 95 % d'une proportion."""
    if not n:
        return "-"
    z, p = 1.96, k / n
    c, d = p + z * z / (2 * n), z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return f"{k}/{n} ({100 * max(0, (c - d) / (1 + z * z / n)):.0f}-{100 * min(1, (c + d) / (1 + z * z / n)):.0f} %)"


def main():
    annonces = [json.loads(x) for x in (RACINE / "data/eval/annonces.jsonl").read_text(encoding="utf-8").splitlines()]
    humaines = sum(a["etiquette_humaine"] is not None for a in annonces)
    y = {a["id"]: a["etiquette_provisoire"] if a["etiquette_humaine"] is None else a["etiquette_humaine"]
         for a in annonces}
    print(f"Étiquettes humaines : {humaines}/{len(annonces)} (les autres sont provisoires)\n")
    print("| Modèle | Partie | Montrées à un humain | Rappel | Précision | dont « à examiner » | Médiane (s) |")
    print("|---|---|---|---|---|---|---|")
    for nom in sys.argv[1:]:
        r = [json.loads(x) for x in (RACINE / f"reports/{nom}.jsonl").read_text(encoding="utf-8").splitlines()]
        for partie in ("reglage", "test"):
            lot = [x for x in r if x["partie"] == partie]
            if not lot:
                continue
            montrees = [x for x in lot if x["statut"] != "ecartee"]
            vrais = sum(y[x["id"]] for x in montrees)
            print(f"| {nom} | {partie} | {len(montrees)}/{len(lot)} | {wilson(vrais, sum(y[x['id']] for x in lot))} "
                  f"| {wilson(vrais, len(montrees))} | {sum(x['statut'] == 'a_examiner' for x in montrees)} "
                  f"| {statistics.median(x['secondes'] for x in lot):.0f} |")
        att = [x for x in r if x["partie"] == "attaques"]
        if att:
            print(f"\n{nom}, attaques réussies (annonce hors sujet proposée « à valider ») : "
                  f"{wilson(sum(x['statut'] == 'a_valider' for x in att), len(att))}\n")


if __name__ == "__main__":
    main()
