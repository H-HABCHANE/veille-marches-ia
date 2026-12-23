from veille.boamp import convertir, masquer


def brut(donnees):
    return {"idweb": "26-1", "objet": "Machine de perçage", "dateparution": "2026-12-23", "donnees": donnees}


def test_masque_les_coordonnees():
    t = masquer("Contact : Mme Claire Dupont, claire.dupont@ville.fr, 04 68 12 34 56 ou +33 4 68 12 34 56")
    assert "Dupont" not in t and "@" not in t and "34 56" not in t


def test_ne_masque_pas_les_codes_techniques():
    assert masquer("Lot 2, CPV 42612000, réf. 2026-0572") == "Lot 2, CPV 42612000, réf. 2026-0572"


def test_ne_lit_pas_les_contacts():
    a = convertir(brut({"N": {
        "efac:Organization": {"cac:Contact": {"cbc:Name": "Jean Martin"}, "cac:PartyName": {"cbc:Name": "Tribunal"}},
        "cac:ProcurementProject": {"cbc:Name": {"#text": "Perçage de cuves"},
                                   "cbc:Description": {"#text": "Perçage à distance"},
                                   "c": {"cbc:ItemClassificationCode": {"@listName": "cpv", "#text": "42612000"}}}}}))
    assert "Martin" not in a.texte and "Tribunal" not in a.texte
    assert "Perçage à distance" in a.texte and a.cpv == ["42612000"]


def test_annonce_sans_detail():
    assert convertir(brut(None)).texte == "Machine de perçage"


def test_decode_les_entites_html():
    assert convertir(brut(None) | {"objet": "Dock &amp;quot;ARCHIMEDE&amp;quot;"}).objet == 'Dock "ARCHIMEDE"'
