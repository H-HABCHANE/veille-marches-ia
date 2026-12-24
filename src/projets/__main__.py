"""python -m projets importer | demo
python -m projets analyser reunion.docx --projet RAME-A --jour 2027-02-23 --participants Nadir,Sacha

La base est le fichier donné par PROJETS_DB (projets.db par défaut).
"""

import argparse
import json
import os
from datetime import date
from pathlib import Path

from . import donnees, extraction, pilotage, suivi


def main(argv=None):
    p = argparse.ArgumentParser(prog="projets")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("importer", help="plannings, suivi et budget")
    s.add_parser("demo", help="importe tout et ajoute les propositions enregistrées pendant le test, sans LLM")
    a = s.add_parser("analyser", help="un compte rendu .docx ou .txt, avec le LLM local")
    a.add_argument("fichier", type=Path)
    a.add_argument("--projet", required=True)
    a.add_argument("--jour", type=date.fromisoformat, required=True)
    a.add_argument("--participants", required=True)
    o = p.parse_args(argv)
    con = pilotage.ouvrir(os.environ.get("PROJETS_DB", "projets.db"))
    if o.cmd in ("importer", "demo") and not con.execute("SELECT 1 FROM projet").fetchone():
        print(*pilotage.charger(con, donnees.DOSSIER), sep="\n")
    if o.cmd == "demo":
        rapport = donnees.DOSSIER.parents[1] / "reports/projets_test.json"
        elements = json.loads(rapport.read_text(encoding="utf-8"))["elements"]
        for cr in donnees.comptes_rendus():
            suivi.enregistrer(con, cr, elements.get(cr["code"], []))
    if o.cmd == "analyser":
        from veille.modeles import LLMLocal

        lignes = (extraction.lire_docx(o.fichier) if o.fichier.suffix == ".docx" else
                  [li.strip() for li in o.fichier.read_text(encoding="utf-8").splitlines() if li.strip()])
        cr = {"code": o.fichier.stem, "projet": o.projet, "jour": o.jour.isoformat(), "lignes": lignes,
              "participants": [n.strip() for n in o.participants.split(",")]}
        elements, rejets = extraction.par_llm(LLMLocal(max_tokens=1100, schema=extraction.SCHEMA), cr)
        suivi.enregistrer(con, cr, elements)
        print(f"{len(elements)} éléments proposés, à valider ; {len(rejets)} rejetés")


if __name__ == "__main__":
    main()
