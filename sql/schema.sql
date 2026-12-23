CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS annonce (
    id             text PRIMARY KEY,
    empreinte      text NOT NULL UNIQUE,          -- objet + acheteur normalisés : évite les republications
    objet          text NOT NULL,
    acheteur       text NOT NULL,                 -- organisme public, jamais une personne
    date_parution  date NOT NULL,
    date_limite    timestamptz,
    departements   text[] NOT NULL DEFAULT '{}',
    cpv            text[] NOT NULL DEFAULT '{}',
    texte          text NOT NULL,
    url            text NOT NULL,
    vecteur        vector(384) NOT NULL,
    collectee_le   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS annonce_vecteur ON annonce USING hnsw (vecteur vector_cosine_ops);

-- Petit CRM : une fiche par opportunité, avec la proposition de l'agent et la décision humaine
CREATE TABLE IF NOT EXISTS opportunite (
    annonce_id   text PRIMARY KEY REFERENCES annonce(id) ON DELETE CASCADE,
    statut       text NOT NULL CHECK (statut IN ('ecartee', 'a_valider', 'a_examiner', 'validee', 'refusee')),
    note         smallint CHECK (note BETWEEN 0 AND 3),
    raison       text,
    citation     text,
    motif        text NOT NULL,
    modele       text NOT NULL,
    maj_le       timestamptz NOT NULL DEFAULT now(),
    -- une opportunité validée ou refusée l'est toujours par un humain identifié par son rôle
    decidee_par  text,
    CHECK ((statut IN ('validee', 'refusee')) = (decidee_par IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS journal (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    le          timestamptz NOT NULL DEFAULT now(),
    acteur      text NOT NULL,
    action      text NOT NULL,
    annonce_id  text,
    detail      text
);
