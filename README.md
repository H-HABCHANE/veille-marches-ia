# Veille des marchés publics avec un LLM local

Un agent lit les appels d'offres publics (BOAMP), repère ceux qui correspondent au métier d'une entreprise et les
propose dans un petit CRM. **L'agent propose, une personne décide.** Rien n'est envoyé aux acheteurs, et les annonces
sont analysées sur la machine, sans API d'IA externe.

L'entreprise d'exemple est une PME fictive de machines spéciales ([config/profil.yaml](config/profil.yaml)).

## Résultats

Partie test : 39 annonces réelles, dont 12 pertinentes. Évaluée une seule fois, après avoir figé la consigne.

| Méthode | Annonces à lire | Bonnes annonces trouvées | Annonces proposées à raison |
|---|---|---|---|
| Mots-clés | 24/39 | 8/12 | 8/24 |
| Similarité d'embeddings | 13/39 | 4/12 | 4/13 |
| **Agent (Qwen3-4B quantifié)** | **18/39** | **11/12** (65-99 %) | **11/18** (39-80 %) |

Entre parenthèses : intervalle de confiance à 95 %. Temps médian : 21 s par annonce sur un i5-10310U, sans GPU.

**À savoir avant de lire ces chiffres**
- Les étiquettes sont **provisoires** : elles ont été posées par un assistant IA, qui a aussi aidé à écrire la consigne.
  Elles doivent être refaites par une personne (`python scripts/annoter.py`).
- Les 60 annonces ont été choisies pour contenir des cas utiles et des pièges. Dans le flux réel, les annonces
  pertinentes sont plus rares : la précision y sera plus basse.
- L'échantillon est petit : les intervalles sont larges.

Détail, erreurs et essais intermédiaires : [reports/RESULTATS.md](reports/RESULTATS.md).

## Fonctionnement

```
BOAMP ──► collecte ──► PostgreSQL + pgvector ──► agent LangGraph ──► fiche CRM ──► validation humaine
          (sans les      (doublons écartés)       │                   « à valider »
           contacts)                              ├─ contrôle des consignes cachées
                                                  ├─ LLM local : note 0-3, raison, citation
                                                  └─ vérification : la citation existe-t-elle dans l'annonce ?
                                                     sinon 1 nouvel essai, puis « à examiner »
```

- **Citation obligatoire.** Une réponse dont la citation n'est pas dans l'annonce est refusée. Cela prouve que le
  passage existe, pas que la note est juste.
- **Décision humaine imposée par la base.** Une contrainte SQL interdit une fiche « validée » sans décideur.
- **Droits séparés.** Un jeton pour lire, un autre pour décider. Chaque décision est inscrite dans un journal.

## Même méthode, autre usage : le suivi de projets

[`src/projets/`](src/projets/README.md) réutilise le LLM local, la citation vérifiée et la validation humaine pour suivre des
projets : planning Microsoft Project, budget, actions extraites des comptes rendus, assistant qui cite ses sources.

## Données personnelles et sécurité

- Seuls les champs utiles sont lus (objet, acheteur public, dates, CPV, description). Les blocs de contact ne le sont pas.
- Les e-mails, les téléphones et les noms précédés d'une civilité sont masqués. Un nom sans civilité peut rester.
- Les annonces non validées sont supprimées après 180 jours avec `veille purger`, à planifier.
- Le LLM tourne sur un réseau Docker sans accès à Internet.
- **Limite connue : la manipulation par le texte.** Le filtre bloque les consignes évidentes. Avec des phrases écrites
  pour lui échapper, 6 annonces hors sujet sur 24 ont été proposées à tort. La validation humaine reste nécessaire.

Ces mesures ne valent pas une analyse de conformité au RGPD.

## Lancer

Il faut Docker, environ 6 Go de mémoire libre et le fichier `Qwen3-4B-Q4_K_M.gguf` (2,5 Go, dépôt `Qwen/Qwen3-4B-GGUF`).

```bash
cp .env.exemple .env          # puis remplir les valeurs
docker compose up -d --build
docker compose exec api veille collecter --jours 2
docker compose exec api veille analyser --max 20
```

Page de validation : http://127.0.0.1:8000 (jeton `VEILLE_JETON_DECISION`).

## Tests et évaluation

```bash
pip install -e ".[dev]"
pytest                                             # les tests de la base demandent VEILLE_DB_TEST
python scripts/references.py                       # mots-clés et similarité
python scripts/evaluer.py --partie test --nom essai   # demande un serveur llama.cpp sur 127.0.0.1:8081
python scripts/rapport.py essai
```

## Source des données

Annonces du BOAMP, produites par la DILA (Direction de l'information légale et administrative), sous Licence Ouverte 2.0.
