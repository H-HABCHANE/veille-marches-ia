# Suivi de projets assisté par un LLM local

Le planning est dans Microsoft Project, l'avancement dans un tableur, les décisions dans des comptes rendus. Ce module les
rapproche dans une base SQL. **Python calcule, le LLM propose, une personne décide.** Toutes les données sont fictives.

```
planning (XML Microsoft Project) ─┐
suivi et budget (CSV) ────────────┼─► base SQL ─► retards propagés, budget à terminaison ─► tableau de bord
comptes rendus (Word, texte) ─► LLM local ─► citation vérifiée ─► « proposé » ─► validation humaine ─► relances
                                                                                 assistant : réponse + source, ou « je ne trouve pas »
```

## Résultats sur la partie test

6 comptes rendus et 18 questions, évalués une seule fois avec une consigne figée avant ([rapport](../../reports/projets_test.json)).
Modèle : Qwen3-4B quantifié, sur un PC sans GPU, 31 à 57 secondes par compte rendu.

| Éléments à trouver | LLM : trouvés | LLM : proposés | Mots-clés : trouvés | Mots-clés : proposés |
|---|---|---|---|---|
| Actions (13) | **13** | 15 | 9 | 9 |
| Décisions (7) | 2 | 3 | 1 | 2 |
| Risques (6) | 2 | 2 | 4 | 5 |
| **Total (26)** | **17** | 20 | 14 | 16 |

- **Actions : utilisable.** Les 13 sont trouvées, avec le bon responsable et la bonne échéance.
- **Décisions et risques : insuffisant.** 9 sur 13 sont manqués, et de simples mots-clés font mieux sur les risques. La relecture
  du compte rendu reste nécessaire. Pistes : un modèle plus grand, ou un passage séparé par type.
- **Assistant :** 12 réponses justes et bien sourcées sur 12, et 6 abstentions sur 6 questions sans réponse.

**À savoir avant de lire ces chiffres.** Les textes, les étiquettes et les questions ont été écrits pour ce module, avec l'aide
d'un assistant IA. Ils sont courts et peu nombreux. De vrais comptes rendus seront plus longs et plus confus. Au premier
comptage, deux réponses étaient notées fausses à cause d'un espace (« 71 000 » au lieu de « 71000 ») : le script de comptage a
été corrigé, pas les réponses.

## Ce que le calcul apporte

Le tableur annonce la réception de RAME-A à l'heure. Mais les joints arrivent avec 10 jours ouvrés de retard : en suivant les
dépendances du planning, la réception passe du 29 mars au 12 avril. Le tableau de bord signale les 10 jours et indique « absent
du tableur ». Une ligne du tableur sans tâche correspondante est signalée, jamais ignorée.

Budget : estimation à terminaison = consommé + reste à faire, avec une alerte au-delà de 5 % de dépassement.

## Garde-fous

- Une phrase que le LLM n'a pas recopiée du texte est rejetée. Un responsable hors de la liste des participants est effacé.
- Le LLM recopie « d'ici vendredi », Python calcule la date.
- L'assistant ne peut pas donner un nombre absent du passage qu'il cite.
- La base refuse une action validée sans décideur, et une clôture sans preuve. Chaque changement est dans l'historique.
- Décider demande un jeton. Le client LLM refuse une adresse qui n'est pas locale.

## Lancer

```bash
pip install -e ".[dev]"
python -m projets demo                              # données fictives et propositions déjà calculées, sans LLM
PROJETS_DB=projets.db PROJETS_JETON=à-choisir uvicorn projets.api:app
python -m projets analyser reunion.docx --projet RAME-A --jour 2027-02-23 --participants Nadir,Sacha   # LLM sur le port 8081
python scripts/evaluer_projets.py --partie test
```

## Limites

- Pas de connexion à SharePoint, Teams, Planner ou Dataverse : les échanges passent par des fichiers.
- Les fichiers XML suivent le format de Microsoft Project mais ont été générés : aucun export réel n'a été essayé.
- Les relances sont listées, pas envoyées. Les jours fériés ne sont pas pris en compte.
