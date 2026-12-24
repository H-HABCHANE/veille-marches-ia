"""Données fictives d'un pilote : trois projets, plannings au format XML de Microsoft Project, suivi au format CSV."""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

DOSSIER = Path(__file__).resolve().parents[2] / "data/projets"
NS = "http://schemas.microsoft.com/project"

# code, nom, jalon, début et fin de référence, prédécesseurs
PLANNINGS = {
    "RAME-A": ("Rénovation des portes", [
        ("A1", "Études des joints", 0, "2027-01-04", "2027-01-22", []),
        ("A2", "Approvisionnement des joints", 0, "2027-01-25", "2027-02-19", ["A1"]),
        ("A3", "Montage sur les rames", 0, "2027-02-22", "2027-03-26", ["A2"]),
        ("A4", "Formation des opérateurs", 0, "2027-02-01", "2027-02-12", []),
        ("A5", "Réception par le client", 1, "2027-03-29", "2027-03-29", ["A3", "A4"])]),
    "RAME-B": ("Modernisation de la climatisation", [
        ("B1", "Banc d'essai", 0, "2027-01-11", "2027-02-05", []),
        ("B2", "Câblage des voitures", 0, "2027-02-08", "2027-03-05", ["B1"]),
        ("B3", "Dossier de recette", 0, "2027-02-01", "2027-02-12", []),
        ("B4", "Mise en service", 1, "2027-03-08", "2027-03-08", ["B2", "B3"])]),
    "DEPOT-C": ("Extension du dépôt", [
        ("C1", "Dalle de la fosse 2", 0, "2027-01-18", "2027-02-12", []),
        ("C2", "Travaux électriques", 0, "2027-02-15", "2027-03-05", ["C1"]),
        ("C3", "Accord de la mairie", 1, "2027-02-26", "2027-02-26", []),
        ("C4", "Ouverture du dépôt", 1, "2027-03-15", "2027-03-15", ["C2", "C3"])]),
}
# Suivi tenu à la main dans un tableur : avancement et nouvelle fin estimée. Z9 est une erreur de saisie volontaire.
SUIVI = [("RAME-A", "A1", 100, "2027-01-22"), ("RAME-A", "A2", 60, "2027-03-05"), ("RAME-A", "A3", 0, "2027-03-26"),
         ("RAME-A", "A4", 100, "2027-02-12"), ("RAME-B", "B1", 100, "2027-02-10"), ("RAME-B", "B2", 20, "2027-03-05"),
         ("RAME-B", "B3", 80, "2027-02-17"), ("DEPOT-C", "C1", 100, "2027-02-12"), ("DEPOT-C", "C2", 10, "2027-03-05"),
         ("DEPOT-C", "C3", 0, "2027-03-10"), ("DEPOT-C", "Z9", 50, "2027-03-01")]
# référence, engagé, consommé, reste à faire (euros)
BUDGETS = [("RAME-A", "Pièces", 180000, 165000, 120000, 58000), ("RAME-A", "Main-d'œuvre", 95000, 60000, 52000, 61000),
           ("RAME-B", "Pièces", 140000, 90000, 70000, 62000), ("RAME-B", "Sous-traitance", 60000, 58000, 47000, 24000),
           ("DEPOT-C", "Génie civil", 220000, 200000, 150000, 65000),
           ("DEPOT-C", "Électricité", 80000, 30000, 9000, 70000)]


def ecrire(dossier: Path = DOSSIER) -> None:
    ET.register_namespace("", NS)
    for code, (nom, taches) in PLANNINGS.items():
        racine = ET.Element(f"{{{NS}}}Project")
        ET.SubElement(racine, f"{{{NS}}}Name").text = code
        ET.SubElement(racine, f"{{{NS}}}Title").text = nom
        bloc, uid = ET.SubElement(racine, f"{{{NS}}}Tasks"), {t[0]: str(i) for i, t in enumerate(taches, 1)}
        for c, n, jalon, debut, fin, avant in taches:
            t = ET.SubElement(bloc, f"{{{NS}}}Task")
            for cle, v in (("UID", uid[c]), ("Name", n), ("WBS", c), ("Milestone", str(jalon)),
                           ("Start", f"{debut}T08:00:00"), ("Finish", f"{fin}T17:00:00")):
                ET.SubElement(t, f"{{{NS}}}{cle}").text = v
            for a in avant:
                ET.SubElement(ET.SubElement(t, f"{{{NS}}}PredecessorLink"), f"{{{NS}}}PredecessorUID").text = uid[a]
        ET.indent(racine)
        ET.ElementTree(racine).write(dossier / f"{code}.xml", encoding="utf-8", xml_declaration=True)
    postes = ["projet", "poste", "reference", "engage", "consomme", "reste_a_faire"]
    for nom, entete, lignes in (("suivi", ["projet", "tache", "avancement", "fin_estimee"], SUIVI),
                                ("budget", postes, BUDGETS)):
        with (dossier / f"{nom}.csv").open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter=";", lineterminator="\n").writerows([entete, *lignes])


def comptes_rendus(chemin: Path = DOSSIER / "comptes_rendus.txt") -> list[dict]:
    """Sépare le texte et les étiquettes. Une ligne = une phrase, numérotée à partir de 1."""
    crs: list[dict] = []
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("## "):
            code, partie, projet, jour, noms = (x.strip() for x in ligne[3:].split("|"))
            crs.append({"code": code, "partie": partie, "projet": projet, "jour": jour,
                        "participants": noms.split(", "), "lignes": [], "attendus": []})
        elif ligne and not ligne.startswith("#"):
            m = re.match(r"\[\[(\w+)\|(\w*)\|([\d-]*)\]\] ", ligne)
            crs[-1]["lignes"].append(ligne[m.end():] if m else ligne)
            if m:
                crs[-1]["attendus"].append({"ligne": len(crs[-1]["lignes"]), "type": m[1],
                                            "responsable": m[2] or None, "echeance": m[3] or None})
    return crs


if __name__ == "__main__":
    ecrire()
