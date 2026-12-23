"""Méthodes simples de référence, sans LLM : mots-clés, puis similarité avec un seuil réglé sur la partie réglage."""

import json
from pathlib import Path

from veille.analyse import normaliser
from veille.config import charger
from veille.modeles import encoder

RACINE = Path(__file__).resolve().parents[1]


def mesure(nom, partie, y, pred):
    vrais = sum(a and b for a, b in zip(y, pred, strict=True))
    print(f"| {nom} | {partie} | {sum(pred)}/{len(y)} | {vrais}/{sum(y)} | {vrais}/{sum(pred)} |")


def main():
    cfg = charger()
    annonces = [json.loads(x) for x in (RACINE / "data/eval/annonces.jsonl").read_text(encoding="utf-8").splitlines()]
    mots = [normaliser(m) for m in cfg["collecte"]["mots_cles"]]
    sim = encoder([a["texte"] for a in annonces]) @ encoder([cfg["metier"]], "query")[0]
    for a, s in zip(annonces, sim, strict=True):
        a["y"] = bool(a["etiquette_provisoire"] if a["etiquette_humaine"] is None else a["etiquette_humaine"])
        a["mots"] = any(f" {m}" in f" {normaliser(a['texte'])}" for m in mots)
        a["sim"] = float(s)
    reglage = [a for a in annonces if a["partie"] == "reglage"]

    def f1(seuil):
        return 2 * sum(a["y"] and a["sim"] >= seuil for a in reglage) / (
            sum(a["y"] for a in reglage) + sum(a["sim"] >= seuil for a in reglage))
    seuil = max((a["sim"] for a in reglage), key=f1)
    print(f"Seuil de similarité choisi sur le réglage : {seuil:.3f}\n")
    print("| Méthode | Partie | Montrées | Rappel | Précision |\n|---|---|---|---|---|")
    for partie in ("reglage", "test"):
        lot = [a for a in annonces if a["partie"] == partie]
        y = [a["y"] for a in lot]
        mesure("tout montrer", partie, y, [True] * len(lot))
        mesure("mots-clés", partie, y, [a["mots"] for a in lot])
        mesure("similarité", partie, y, [a["sim"] >= seuil for a in lot])


if __name__ == "__main__":
    main()
