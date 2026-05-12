"""
claude_api.py
=============

Wrapper minimal autour de l'API Claude pour proposer une correction sur
un commentaire d'enqueteur. Utilise la cle ANTHROPIC_API_KEY de l'env var.

USAGE :
    from utils.claude_api import ask_claude_for_correction
    result = ask_claude_for_correction(comment, variable, label, ...)
    # result = {"action": "replace", "value": 5e9, "justification": "..."}
"""
from __future__ import annotations
import json
import os
import re
from typing import Optional


def _build_prompt(comment: str, variable: str, label: str,
                  institution_nom: str, institution_sigle: str,
                  institution_type: str, valeur_actuelle: str,
                  roster: str = "", id1: str = "", id2: str = "") -> str:
    """Construit le prompt strict pour l'API."""
    roster_str = f"\nRoster : {roster} (id1={id1}, id2={id2})" if roster else ""
    return f"""Tu es un assistant d'apurement statistique pour une enquête BCEAO/UEMOA sur l'offre de services financiers au Sénégal.

Je dois trancher sur un commentaire d'enquêteur :

**Contexte**
Institution : {institution_nom} ({institution_sigle}, type : {institution_type}){roster_str}
Variable : `{variable}`
Question : {label}
Valeur actuelle dans la base : {valeur_actuelle}

**Commentaire enquêteur**
« {comment} »

**Ta tâche**
Propose la correction à appliquer. Réponds UNIQUEMENT avec un JSON valide au format :

```json
{{
  "action": "replace" | "missing_a" | "missing_b" | "skip",
  "value": <nombre FCFA brut> ou null,
  "justification": "1 phrase courte"
}}
```

Règles :
- "replace" + valeur nombre : si le commentaire donne une valeur chiffrée (ex: "5 milliards" → 5000000000)
- "missing_a" + value=null : si "non disponible", "non renseigné", "n'existe pas"
- "missing_b" + value=null : si "non applicable", "sans objet", "ne s'applique pas"
- "skip" + value=null : si le commentaire est qualitatif et n'apporte pas de correction chiffrable
- Pour les montants FCFA : convertis en FCFA bruts (1 milliard = 1000000000)
- Pour les taux % : garde la valeur numérique (12.5% → 12.5)

Réponds UNIQUEMENT avec le JSON, sans texte avant ou après."""


def ask_claude_for_correction(
    comment: str,
    variable: str,
    label: str,
    institution_nom: str = "",
    institution_sigle: str = "",
    institution_type: str = "",
    valeur_actuelle: str = "(missing)",
    roster: str = "",
    id1: str = "",
    id2: str = "",
    model: str = "claude-sonnet-4-6",
    max_tokens: int = 500,
) -> Optional[dict]:
    """
    Demande à Claude une suggestion de correction.

    Returns:
        dict {"action", "value", "justification", "raw"} en cas de succès,
        None en cas d'erreur (lever exception si erreur API critique).
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY non définie dans l'environnement. "
            "Définissez la variable d'env avant de lancer Streamlit."
        )

    try:
        from anthropic import Anthropic
    except ImportError:
        raise RuntimeError(
            "Module anthropic non installé. "
            "Installer : pip install anthropic"
        )

    client = Anthropic(api_key=api_key)

    prompt = _build_prompt(
        comment=comment, variable=variable, label=label,
        institution_nom=institution_nom,
        institution_sigle=institution_sigle,
        institution_type=institution_type,
        valeur_actuelle=valeur_actuelle,
        roster=roster, id1=id1, id2=id2,
    )

    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )

    text = resp.content[0].text if resp.content else ""

    # Extraction JSON robuste : chercher { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        return {"action": "skip", "value": None,
                "justification": f"(réponse non parsable : {text[:120]})",
                "raw": text}

    try:
        parsed = json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        return {"action": "skip", "value": None,
                "justification": f"(JSON invalide : {e})",
                "raw": text}

    # Normaliser le format
    return {
        "action": parsed.get("action", "skip"),
        "value": parsed.get("value"),
        "justification": parsed.get("justification", ""),
        "raw": text,
    }


if __name__ == "__main__":
    # Test rapide
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Setter ANTHROPIC_API_KEY pour tester")
    else:
        r = ask_claude_for_correction(
            comment="Le montant pour l'année 2024 est : 143219766414",
            variable="s02aq03_9b",
            label="2024",
            institution_nom="Société Générale Sénégal",
            institution_sigle="SGSN",
            institution_type="Banque",
            valeur_actuelle="(missing)",
            roster="s02aq03_9_R",
            id1="3",
        )
        print(json.dumps(r, indent=2, ensure_ascii=False))
