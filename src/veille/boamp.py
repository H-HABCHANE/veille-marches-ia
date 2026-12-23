"""Collecte des avis de marché sur l'API ouverte du BOAMP (DILA).

Protection des données : les annonces brutes contiennent des noms, téléphones et e-mails de contact.
On ne lit que les champs d'une liste blanche (objet, descriptions, lots, codes CPV, acheteur public),
puis on masque les coordonnées qui resteraient dans les textes libres.
"""

from __future__ import annotations

import gzip
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field

URL = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TEL = re.compile(r"(?<!\d)(?:\+33\s?(?:\(0\)\s?)?|0)[1-9](?:[\s.\-]?\d{2}){4}(?!\d)")
NOM = re.compile(r"\b(?:M\.|Mme|Mlle|Monsieur|Madame)\s+[A-ZÀ-Ý][\w'\-À-ÿ]+(?:\s+[A-ZÀ-Ý][\w'\-À-ÿ]+)?")
# Dernier élément du chemin -> lu seulement dans les blocs qui décrivent le marché
BLOCS = ("cac:ProcurementProject", "natureMarche", "description", "caracteristiques", "lots", "lot")
CHAMPS = ("cbc:Name", "cbc:Description", "intitule", "description", "objet", "principales")
INTERDITS = ("Contact", "correspondant", "organisme", "PostalAddress", "RealizedLocation", "Party", "adr")


@dataclass
class Annonce:
    id: str
    objet: str
    acheteur: str
    date_parution: str
    date_limite: str | None
    departements: list[str]
    cpv: list[str]
    texte: str
    url: str
    famille: str = ""
    extra: dict = field(default_factory=dict)

    def dict(self) -> dict:
        return asdict(self)


def masquer(texte: str) -> str:
    """Remplace e-mails, téléphones et noms précédés d'une civilité."""
    texte = EMAIL.sub("[email]", texte)
    texte = TEL.sub("[téléphone]", texte)
    return NOM.sub("[personne]", texte)


def _parcourir(noeud, chemin=()):
    if isinstance(noeud, dict):
        for cle, val in noeud.items():
            yield from _parcourir(val, chemin + (cle,))
    elif isinstance(noeud, list):
        for val in noeud:
            yield from _parcourir(val, chemin)
    elif noeud is not None:
        yield chemin, str(noeud)


def _propre(texte: str) -> str:
    """Décode les entités HTML (parfois encodées deux fois) et réduit les espaces."""
    return re.sub(r"\s+", " ", html.unescape(html.unescape(texte))).strip()


def _extraire(donnees: dict) -> tuple[list[str], list[str]]:
    textes, cpv = [], []
    for chemin, val in _parcourir(donnees):
        noms = [c for c in chemin if c != "#text"]
        if not noms or noms[-1].startswith("@") or any(i in c for c in noms for i in INTERDITS):
            continue
        if noms[-1] in ("cbc:ItemClassificationCode", "classPrincipale") and re.fullmatch(r"\d{8}(-\d)?", val):
            cpv.append(val[:8])
        elif noms[-1] in CHAMPS and any(c in BLOCS for c in noms[:-1]):
            textes.append(_propre(val))
    return list(dict.fromkeys(textes)), list(dict.fromkeys(cpv))


def convertir(brut: dict) -> Annonce:
    donnees = brut.get("donnees") or "{}"
    textes, cpv = _extraire(json.loads(donnees) if isinstance(donnees, str) else donnees)
    objet = masquer(_propre(brut.get("objet") or ""))
    corps = [t for t in map(masquer, textes) if t.lower() != objet.lower() and len(t) > 3]
    return Annonce(
        id=brut["idweb"], objet=objet, acheteur=brut.get("nomacheteur") or "",
        date_parution=brut["dateparution"], date_limite=brut.get("datelimitereponse"),
        departements=brut.get("code_departement") or [], cpv=cpv, texte="\n".join([objet, *corps]),
        url=brut.get("url_avis") or f"https://www.boamp.fr/pages/avis/?q=idweb:{brut['idweb']}",
        famille=brut.get("famille") or "")


def _appel(params: dict, essais: int = 3) -> dict:
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "veille-marches-ia/0.1", "Accept-Encoding": "gzip"})
    for i in range(essais):
        try:
            with urllib.request.urlopen(req, timeout=30) as rep:
                brut = rep.read()
            return json.loads(gzip.decompress(brut) if brut[:2] == b"\x1f\x8b" else brut)
        except (urllib.error.URLError, TimeoutError):
            if i == essais - 1:
                raise
            time.sleep(2 ** i)
    raise RuntimeError("inaccessible")


def chercher(depuis: str, jusque: str | None = None, mot: str | None = None, limite: int = 100,
             decalage: int = 0) -> list[Annonce]:
    where = f'dateparution>="{depuis}" and nature="APPEL_OFFRE"'
    if jusque:
        where += f' and dateparution<="{jusque}"'
    if mot:
        propre = mot.replace('"', " ")
        where += f' and search(objet,"{propre}")'
    rep = _appel({"where": where, "limit": min(limite, 100), "offset": decalage, "order_by": "dateparution desc"})
    return [convertir(r) for r in rep["results"]]


def collecter(depuis: str, mots: list[str], prefixes_cpv: list[str], pages: int = 5) -> dict[str, Annonce]:
    """Deux voies : mots-clés dans le titre, puis dernières annonces filtrées par code CPV."""
    trouvees: dict[str, Annonce] = {}
    for mot in mots:
        for a in chercher(depuis, mot=mot):
            trouvees.setdefault(a.id, a)
    for page in range(pages):
        lot = chercher(depuis, decalage=100 * page)
        for a in lot:
            if any(c.startswith(tuple(prefixes_cpv)) for c in a.cpv):
                trouvees.setdefault(a.id, a)
        if len(lot) < 100:
            break
    return trouvees
