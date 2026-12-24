"""Mesure l'extraction et l'assistant. Demande le serveur llama.cpp sur 127.0.0.1:8081.

python scripts/evaluer_projets.py --partie reglage | test
"""

import argparse
import json
import re
import time
from pathlib import Path

from projets import assistant, donnees, extraction, pilotage, suivi
from veille.modeles import LLMLocal, encoder

RACINE = Path(__file__).resolve().parents[1]


def mesurer(crs: list[dict], sorties: dict[str, list[dict]]) -> dict:
    """Un élément est juste si la ligne et le type sont justes. Responsable et date sont comptés à part."""
    vrais = proposes = attendus = resp = dates = actions = 0
    for cr in crs:
        ref = {(a["ligne"], a["type"]): a for a in cr["attendus"]}
        pred = {(e["ligne"], e["type"]): e for e in sorties[cr["code"]]}
        communs = ref.keys() & pred.keys()
        vrais, proposes, attendus = vrais + len(communs), proposes + len(pred), attendus + len(ref)
        for c in (c for c in communs if c[1] == "action"):
            actions += 1
            resp += ref[c]["responsable"] == pred[c]["responsable"]
            dates += ref[c]["echeance"] == pred[c]["echeance"]
    return {"attendus": attendus, "proposes": proposes, "justes": vrais, "actions_trouvees": actions,
            "responsable_juste": resp, "echeance_juste": dates}


def reponse_juste(q: dict, r: dict) -> bool:
    """Bonne source et mot attendu. « 71 000 » et « 71000 » sont le même nombre."""
    if q["source"] is None or r["source"] != q["source"]:
        return r["source"] == q["source"]
    return q["mot"].lower() in re.sub(r"(?<=\d)\s(?=\d{3}\b)", "", r["reponse"]).lower()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--partie", choices=["reglage", "test"], required=True)
    o = p.parse_args()
    tous = donnees.comptes_rendus()
    crs = [c for c in tous if c["partie"] == o.partie]
    llm, llm_sorties, rejets, durees = LLMLocal(max_tokens=1100, schema=extraction.SCHEMA), {}, [], []
    for cr in crs:
        t = time.perf_counter()
        llm_sorties[cr["code"]], r = extraction.par_llm(llm, cr)
        durees.append(round(time.perf_counter() - t, 1))
        rejets += r
        ref = {(a["ligne"], a["type"]) for a in cr["attendus"]}
        pred = {(e["ligne"], e["type"]) for e in llm_sorties[cr["code"]]}
        print(cr["code"], durees[-1], "s | manqués", sorted(ref - pred), "| en trop", sorted(pred - ref), r, flush=True)

    con = pilotage.ouvrir()
    pilotage.charger(con, donnees.DOSSIER)
    for cr in tous:                                             # l'assistant voit les textes, pas les étiquettes
        suivi.enregistrer(con, cr, [])
    corpus = assistant.passages(con)
    vecteurs = encoder([c["texte"] for c in corpus])
    llm_q, reponses = LLMLocal(max_tokens=260, schema=assistant.SCHEMA), []
    questions = [q for q in json.loads((donnees.DOSSIER / "questions.json").read_text()) if q["partie"] == o.partie]
    for q in questions:
        t = time.perf_counter()
        r = assistant.repondre(q["q"], corpus, vecteurs, encoder, llm_q)
        juste = reponse_juste(q, r)
        reponses.append({"question": q["q"], "attendu": q["source"], "juste": juste,
                         "secondes": round(time.perf_counter() - t, 1)} | r)
        print("juste " if juste else "ÉCART ", q["q"], "->", r["source"], r["reponse"], r["motif"], flush=True)
    avec, sans = [r for r in reponses if r["attendu"]], [r for r in reponses if not r["attendu"]]
    bilan = {"extraction": {"llm": mesurer(crs, llm_sorties) | {"rejets": len(rejets), "secondes": durees},
                            "regles": mesurer(crs, {c["code"]: extraction.par_regles(c) for c in crs})},
             "assistant": {"avec_reponse": len(avec), "justes": sum(r["juste"] for r in avec),
                           "source_dans_les_passages": sum(r["attendu"] in r["passages"] for r in avec),
                           "sans_reponse": len(sans), "abstentions": sum(r["juste"] for r in sans)}}
    (RACINE / f"reports/projets_{o.partie}.json").write_text(json.dumps(
        bilan | {"elements": llm_sorties, "reponses": reponses}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
