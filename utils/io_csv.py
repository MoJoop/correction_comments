"""
io_csv.py
=========

Lecture/ecriture robuste du plan_corrections_manuelles.csv :
  - Auto-detection du separateur (,  ou ;)
  - Conservation des colonnes existantes (y compris `bonne_valeur`
    eventuellement ajoutee par l'utilisateur dans Excel)
  - Backup horodate avant chaque ecriture
  - Encoding utf-8-sig pour compatibilite Excel
"""
from __future__ import annotations
import csv
import datetime as dt
import os
import shutil
import tempfile
from pathlib import Path

import pandas as pd


class FileLockedError(Exception):
    """Le fichier est verrouillé par un autre processus (typiquement Excel)."""
    def __init__(self, path: Path):
        self.path = path
        super().__init__(
            f"Fichier verrouillé : {path}\n"
            f"Il semble ouvert dans Excel ou un autre logiciel.\n"
            f"Fermez-le et réessayez."
        )


def is_writable(path: Path) -> bool:
    """Teste si on peut ecrire dans le fichier (ouvert en mode append)."""
    if not path.exists():
        # Pas encore créé, mais verifier qu'on peut creer dans le parent
        return os.access(path.parent, os.W_OK)
    try:
        with path.open("ab"):
            pass
        return True
    except (PermissionError, OSError):
        return False


REQUIRED_COLS = [
    "interview__id", "interview__key", "roster", "id1", "id2",
    "variable", "action_manuelle", "new_val_manuelle", "reason", "comment",
]

# Colonnes que l'app peut ajouter si absentes
OPTIONAL_COLS = ["bonne_valeur", "notes_correction", "corrige_par", "corrige_le"]


def detect_separator(path: Path) -> str:
    """Detecte le separateur via csv.Sniffer sur les premieres lignes."""
    with path.open(encoding="utf-8-sig", errors="replace") as f:
        sample = "".join(f.readline() for _ in range(5))
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        # Fallback : si premiere ligne contient des ; et peu de , c'est ;
        first_line = sample.split("\n")[0]
        return ";" if first_line.count(";") > first_line.count(",") else ","


def load_plan(path: Path) -> tuple[pd.DataFrame, str]:
    """
    Charge le CSV avec auto-detection du separateur.

    Returns:
        (dataframe, separator_detecte)
    """
    if not path.exists():
        raise FileNotFoundError(f"{path} introuvable")

    sep = detect_separator(path)

    df = pd.read_csv(
        path,
        sep=sep,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",  # tolere BOM si Excel a sauvegarde
        engine="python",       # plus tolerant que C parser
        on_bad_lines="warn",
    )

    # S'assurer des colonnes minimales
    for c in REQUIRED_COLS:
        if c not in df.columns:
            df[c] = ""

    # Garder aussi les colonnes optionnelles existantes
    return df, sep


def save_plan(df: pd.DataFrame, path: Path, sep: str = ";",
              backups_dir: Path | None = None) -> Path | None:
    """
    Sauve le CSV avec backup horodate. Ecriture atomique via tempfile.

    Raises:
        FileLockedError : si le fichier est verrouille par Excel ou autre.

    Returns:
        Chemin du backup, ou None si pas de backup_dir fourni.
    """
    # Pre-check : tester l'ecriture avant d'aller plus loin
    if not is_writable(path):
        raise FileLockedError(path)

    # Backup horodate AVANT la modification
    backup = None
    if backups_dir is not None:
        backups_dir.mkdir(parents=True, exist_ok=True)
        ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = backups_dir / f"plan_corrections_manuelles_{ts}.csv"
        if path.exists():
            try:
                shutil.copy2(path, backup)
            except (PermissionError, OSError) as e:
                # Si le backup echoue, on continue quand meme l'ecriture
                # mais on prevent que le backup n'a pas marche
                backup = None

    # Drop colonnes techniques de Streamlit (_section, _type_inst, _traite)
    df_export = df.drop(
        columns=[c for c in df.columns if c.startswith("_")],
        errors="ignore",
    )

    # Ecriture atomique : .tmp puis remplacement
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        df_export.to_csv(
            tmp_path, sep=sep, index=False, encoding="utf-8-sig",
            quoting=csv.QUOTE_MINIMAL, lineterminator="\n",
        )
        # Remplacement atomique (os.replace est atomique sur Windows et Unix)
        os.replace(tmp_path, path)
    except PermissionError:
        # Si le remplacement final echoue (fichier verrouille pendant l'ecriture),
        # nettoyer le .tmp et relayer l'exception
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise FileLockedError(path)

    return backup
