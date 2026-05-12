"""
parse_comment.py
================

Reproduit la logique de parsing de 02_apply_comments.do en Python pour
pre-remplir les corrections dans l'app Streamlit.

USAGE :
    from utils.parse_comment import suggest_from_comment
    result = suggest_from_comment("5 milliards", "s02aq01_3a")
    # result = {"action": "replace", "value": 5e9, "pattern": "milliards",
    #           "citation": "5 milliards"}
"""
from __future__ import annotations
import re
from typing import Optional


# Patterns reproduits depuis 02_apply_comments.do

MILLIARDS_KEYWORDS = ["milliard", "millards", "milliars", "miliard", "miliards",
                       "mlds", "mrds", "mds"]
MILLIONS_KEYWORDS  = ["million", "millions", "mio", "mn", "mns"]

NON_DISPONIBLE_PATTERNS = [
    r"non\s{0,3}(disponible|dispo|communique|renseigne|fournie?)",
    r"pas\s{0,3}(disponible|dispo|communique|renseigne|fournie?)",
    r"indispon",
    r"ne\s{1,5}(disposent?|connait?|connaissent?|savent?|sait)",
    r"donnees?\s+non\s+disponible",
    r"information\s+non\s+disponible",
    r"n'existe\s+pas",
    r"non\s+communique",
    r"absence\s+de",
    r"manque\s+",
]

NON_APPLICABLE_PATTERNS = [
    r"il\s+n'?y\s+a\s+pas\s+de",
    r"ne\s+s'applique\s+pas",
    r"sans\s+objet",
    r"non\s+applicable",
]

ZERO_TERMS = {"0", "0.", "00", "000", "zero", "zéro", "néant", "neant",
              "rien", "aucun", "aucune", "0 fcfa", "0fcfa", "0f", "ras", "r.a.s"}

ND_TERMS = {"nd", "n/d", "n.d", "n/a", "n.a"}

PHONE_VAR_PATTERN = re.compile(
    r"^(s09q02|s09q03|s09q04|tel|telephone|phone|contact|numero)",
    re.IGNORECASE
)


def clean_text(s: str) -> str:
    """Normalisation du texte : trim, lowercase, virgule->point."""
    s = (s or "").strip()
    s = s.replace('"', "").replace("“", "").replace("”", "")
    s = s.replace("’", "'").replace(" ", " ")
    s = s.lower()
    # Remplacer seulement la 1ere virgule (decimal francais)
    s = s.replace(",", ".", 1)
    return s


def is_phone_var(variable: str) -> bool:
    return bool(PHONE_VAR_PATTERN.match(variable))


def is_meta_var(variable: str) -> bool:
    return (variable.startswith("@@") or
            variable.lower() in {"interview__key", "interview__id", "key", "id"})


def suggest_from_comment(comment: str, variable: str) -> Optional[dict]:
    """
    Analyse un commentaire et retourne une suggestion de correction.

    Returns:
        dict {action, value, pattern, citation} ou None si non parsable.
        action in {"replace", "missing_a", "missing_b", "skip"}
        value : nombre (pour replace) ou None
        pattern : nom du pattern matche
        citation : fragment du commentaire qui a matche
    """
    if not comment or not comment.strip():
        return None

    # Garde-fous : vars meta ou telephone -> skip systematique
    if is_meta_var(variable):
        return {"action": "skip", "value": None, "pattern": "meta_var",
                "citation": "variable systeme"}
    if is_phone_var(variable):
        return {"action": "skip", "value": None, "pattern": "phone_var",
                "citation": "variable de telephone"}

    cleaned = clean_text(comment)

    # 1. MILLIARDS
    for kw in MILLIARDS_KEYWORDS:
        m = re.search(rf"([0-9]+(\.[0-9]+)?)\s*{kw}", cleaned)
        if m:
            try:
                v = float(m.group(1)) * 1e9
                return {"action": "replace", "value": v, "pattern": "milliards",
                        "citation": m.group(0)}
            except ValueError:
                pass

    # 2. MILLIONS
    for kw in MILLIONS_KEYWORDS:
        m = re.search(rf"([0-9]+(\.[0-9]+)?)\s*{kw}\b", cleaned)
        if m:
            try:
                v = float(m.group(1)) * 1e6
                return {"action": "replace", "value": v, "pattern": "millions",
                        "citation": m.group(0)}
            except ValueError:
                pass

    # 3. TAUX %
    m = re.search(r"([0-9]+(\.[0-9]+)?)\s*%", cleaned)
    if m:
        try:
            v = float(m.group(1))
            return {"action": "replace", "value": v, "pattern": "taux_pct",
                    "citation": m.group(0)}
        except ValueError:
            pass

    # 4. ZERO
    if cleaned in ZERO_TERMS:
        return {"action": "replace", "value": 0, "pattern": "zero",
                "citation": cleaned}

    # 5. VALEUR BRUTE
    if len(cleaned) <= 25 and re.match(r"^[0-9 .,]+$", cleaned):
        digits = re.sub(r"[^0-9]", "", cleaned)
        if len(digits) >= 7:
            try:
                v = float(digits)
                return {"action": "replace", "value": v, "pattern": "valeur_brute",
                        "citation": cleaned}
            except ValueError:
                pass

    # 6. NON DISPONIBLE
    for pat in NON_DISPONIBLE_PATTERNS:
        if re.search(pat, cleaned):
            return {"action": "missing_a", "value": None,
                    "pattern": "non_disponible", "citation": pat}
    if cleaned in ND_TERMS:
        return {"action": "missing_a", "value": None,
                "pattern": "non_disponible", "citation": cleaned}

    # 7. NON APPLICABLE
    for pat in NON_APPLICABLE_PATTERNS:
        if re.search(pat, cleaned):
            return {"action": "missing_b", "value": None,
                    "pattern": "non_applicable", "citation": pat}
    if cleaned == "na":
        return {"action": "missing_b", "value": None,
                "pattern": "non_applicable", "citation": cleaned}

    # Pas de pattern matche
    return None


if __name__ == "__main__":
    # Tests rapides
    tests = [
        ("5 milliards", "s02aq01"),
        ("3,5 millions de FCFA", "s02aq01"),
        ("12,5%", "s03aq01"),
        ("338496262", "s01aq06"),
        ("Donnees non disponibles", "s02aq01"),
        ("non applicable", "s02aq01"),
        ("0", "s02aq01"),
        ("772570035", "s09q02b"),
        ("Texte qualitatif libre", "s02aq01"),
    ]
    for comment, var in tests:
        r = suggest_from_comment(comment, var)
        print(f"{comment!r:<35} {var:<12} -> {r}")
