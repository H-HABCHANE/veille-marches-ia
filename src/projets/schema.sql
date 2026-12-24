-- Référentiel : projet, tâche, jalon, dépendance, budget, document, puis action / décision / risque proposés par l'IA.
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS projet (code TEXT PRIMARY KEY, nom TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tache (
    projet TEXT NOT NULL REFERENCES projet, code TEXT NOT NULL, nom TEXT NOT NULL,
    jalon INTEGER NOT NULL CHECK (jalon IN (0, 1)),
    debut_ref TEXT NOT NULL, fin_ref TEXT NOT NULL CHECK (fin_ref >= debut_ref),
    avancement INTEGER NOT NULL DEFAULT 0 CHECK (avancement BETWEEN 0 AND 100),
    fin_estimee TEXT NOT NULL, fin_projetee TEXT, source TEXT NOT NULL,
    PRIMARY KEY (projet, code));
CREATE TABLE IF NOT EXISTS dependance (
    projet TEXT NOT NULL, avant TEXT NOT NULL, apres TEXT NOT NULL, PRIMARY KEY (projet, avant, apres),
    FOREIGN KEY (projet, avant) REFERENCES tache, FOREIGN KEY (projet, apres) REFERENCES tache);
CREATE TABLE IF NOT EXISTS budget (
    projet TEXT NOT NULL REFERENCES projet, poste TEXT NOT NULL,
    reference REAL NOT NULL CHECK (reference > 0), engage REAL NOT NULL CHECK (engage >= 0),
    consomme REAL NOT NULL CHECK (consomme >= 0), reste_a_faire REAL NOT NULL CHECK (reste_a_faire >= 0),
    PRIMARY KEY (projet, poste));
CREATE TABLE IF NOT EXISTS anomalie (detail TEXT PRIMARY KEY);                 -- lignes d'import non rapprochées
CREATE TABLE IF NOT EXISTS document (code TEXT PRIMARY KEY, projet TEXT NOT NULL REFERENCES projet, jour TEXT NOT NULL,
    texte TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS element (
    id INTEGER PRIMARY KEY, document TEXT NOT NULL REFERENCES document, ligne INTEGER NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('action', 'decision', 'risque')),
    citation TEXT NOT NULL, responsable TEXT, echeance TEXT,
    statut TEXT NOT NULL DEFAULT 'propose' CHECK (statut IN ('propose', 'valide', 'refuse', 'clos')),
    decide_par TEXT, preuve TEXT,
    UNIQUE (document, ligne, type),
    CHECK ((statut = 'propose') = (decide_par IS NULL)),                       -- l'IA propose, une personne décide
    CHECK (statut <> 'clos' OR (type = 'action' AND length(preuve) > 0)));     -- pas de clôture sans preuve
CREATE TABLE IF NOT EXISTS historique (
    id INTEGER PRIMARY KEY, le TEXT NOT NULL DEFAULT (datetime('now')), element INTEGER NOT NULL REFERENCES element,
    avant TEXT NOT NULL, apres TEXT NOT NULL, par TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS tracer AFTER UPDATE OF statut ON element WHEN old.statut <> new.statut BEGIN
    INSERT INTO historique (element, avant, apres, par) VALUES (new.id, old.statut, new.statut, new.decide_par);
END;
