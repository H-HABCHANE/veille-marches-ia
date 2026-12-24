"""Modèles exécutés en local : embeddings multilingues et petit LLM. Aucune API externe."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from functools import lru_cache

from .config import charger


@lru_cache
def _encodeur():
    from sentence_transformers import SentenceTransformer

    nom = charger()["analyse"]["modele_embeddings"]
    try:  # copie locale d'abord : aucun appel réseau une fois le modèle téléchargé
        return SentenceTransformer(nom, device="cpu", local_files_only=True)
    except OSError:
        return SentenceTransformer(nom, device="cpu")


def encoder(textes: list[str], role: str = "passage"):
    """E5 attend un préfixe : « query » pour la demande, « passage » pour les documents."""
    return _encodeur().encode([f"{role}: {t[:2000]}" for t in textes], normalize_embeddings=True)


SCHEMA = {
    "type": "object",
    "properties": {"citation": {"type": "string", "maxLength": 220}, "raison": {"type": "string", "maxLength": 200},
                   "note": {"type": "integer", "minimum": 0, "maximum": 3}},
    "required": ["citation", "raison", "note"], "additionalProperties": False}
LOCAUX = {"localhost", "127.0.0.1", "::1", "llm"}      # « llm » : nom du service dans compose.yaml


class LLMLocal:
    """Client d'un serveur llama.cpp local. La forme de la réponse est imposée par un schéma JSON."""

    def __init__(self, url: str | None = None, max_tokens: int = 160, schema: dict = SCHEMA):
        self.url = (url or os.environ.get("VEILLE_LLM", "http://127.0.0.1:8081")).rstrip("/")
        if urllib.parse.urlparse(self.url).hostname not in LOCAUX:
            raise ValueError("Le LLM doit être local : les données ne sortent pas de la machine.")
        self.max_tokens, self.schema = max_tokens, schema

    def __call__(self, messages: list[dict]) -> str:
        corps = {"messages": messages, "temperature": 0, "seed": 0, "max_tokens": self.max_tokens,
                 "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False},
                 "response_format": {"type": "json_schema", "json_schema": {"name": "avis", "schema": self.schema}}}
        req = urllib.request.Request(self.url + "/v1/chat/completions", data=json.dumps(corps).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as rep:
            return json.load(rep)["choices"][0]["message"]["content"]
