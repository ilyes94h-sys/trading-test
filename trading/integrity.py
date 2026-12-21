"""Alarme anti-modification : empreinte des fichiers qui portent les règles de risque.

La référence n'est PAS dans le dépôt : c'est la variable d'environnement RISK_FILES_SHA256,
qu'Ilyes colle lui-même dans l'environnement cloud « trading ». Les agents ne peuvent pas la changer.
Si l'empreinte calculée ne correspond pas (ou si la référence manque), aucun ordre ne part.

Après un changement de règles voulu par Ilyes : `python -m trading.cli empreinte`, puis mettre
la nouvelle valeur dans RISK_FILES_SHA256.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ENV_VAR = "RISK_FILES_SHA256"
# Les fichiers qui décident si un ordre part, de combien, et qui surveillent les agents.
# Tout le code Python de trading/ et scripts/ est couvert (un module importé peut tout modifier),
# y compris un fichier qui y serait ajouté.
OTHER_FILES = (
    ".claude/settings.json",   # branchement du garde-fou, permissions
    ".claude/agents/arbitre.md",
    ".claude/agents/bull-analyst.md",
    ".claude/agents/bear-analyst.md",
    "CLAUDE.md",               # procédure de l'orchestrateur
    ".github/workflows/alarme-regles.yml",
    ".github/workflows/releve-telegram.yml",  # écrit les réponses aux accords
)


def files(root: Path = REPO) -> list[str]:
    code = sorted(p.relative_to(root).as_posix() for d in ("trading", "scripts") for p in (root / d).rglob("*.py"))
    return code + list(OTHER_FILES)


FILES = tuple(files())


def current_hash(root: Path = REPO) -> str:
    h = hashlib.sha256()
    for rel in files(root):
        p = root / rel
        data = p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else b"<absent>"
        h.update(rel.encode() + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    return h.hexdigest()


def check(root: Path = REPO) -> tuple[bool, str]:
    """(True, '') si tout est conforme, sinon (False, explication en français)."""
    ref = os.environ.get(ENV_VAR, "").strip().lower()
    cur = current_hash(root)
    if not ref:
        return False, (f"référence {ENV_VAR} absente de l'environnement : ordres bloqués par prudence. "
                       f"Empreinte actuelle à vérifier puis coller : {cur}")
    if ref != cur:
        return False, (f"les fichiers de règles ont changé sans mise à jour de {ENV_VAR} "
                       f"(attendu {ref[:12]}…, trouvé {cur[:12]}…). Ordres bloqués.")
    return True, ""


class TamperError(RuntimeError):
    pass


def assert_ok() -> None:
    ok, why = check()
    if not ok:
        raise TamperError("ALARME INTÉGRITÉ : " + why)
