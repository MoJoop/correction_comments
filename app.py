"""
Streamlit app : interface de correction du plan_corrections_manuelles.csv
=========================================================================

Mini-HQ Survey Solutions pour traiter les commentaires d'enqueteurs CAPI :
pour chaque interview, afficher contexte + commentaires + suggestion auto
(regex + Claude API optionnelle) + champ de saisie. Sauvegarde immediate.

Modes :
  - LOCAL  : utilise les paths absolus de l'env. dev (D:\programme_offre\...)
  - CLOUD  : demande upload des 3 fichiers (CSV + 2 JSON) au demarrage

Lance avec :
    streamlit run app.py
"""
from __future__ import annotations
import datetime as dt
import io
import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from utils.parse_comment import suggest_from_comment             # noqa: E402
from utils.io_csv import load_plan, save_plan, FileLockedError, is_writable  # noqa: E402
from utils.claude_api import ask_claude_for_correction           # noqa: E402

# ===========================================================================
# DETECTION MODE LOCAL vs CLOUD
# ===========================================================================

# Paths du mode LOCAL (machine ANSD-Sénégal)
LOCAL_PLAN_CSV = Path(r"D:\programme_offre\Log\plan_corrections_manuelles.csv")
LOCAL_LABELS_JSON = Path(r"D:\programme_offre\correction_app\data\labels_questionnaire.json")
LOCAL_VALUES_JSON = Path(r"D:\programme_offre\correction_app\data\values_by_interview.json")
LOCAL_BACKUPS_DIR = Path(r"D:\programme_offre\correction_app\data\backups")

IS_LOCAL_MODE = LOCAL_PLAN_CSV.exists()

# Cle Claude API : env var en local, st.secrets en cloud
try:
    CLAUDE_API_KEY = st.secrets.get("ANTHROPIC_API_KEY", "") or os.environ.get("ANTHROPIC_API_KEY", "")
except Exception:
    CLAUDE_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
if CLAUDE_API_KEY:
    os.environ["ANTHROPIC_API_KEY"] = CLAUDE_API_KEY
CLAUDE_API_AVAILABLE = bool(CLAUDE_API_KEY)

# Sections thematiques (heuristique)
SECTION_PREFIXES = {
    "I — Présentation":      ["s01a"],
    "II — Banques/IMF":      ["s01b", "s02", "s03a", "s03b", "s03c", "s03d", "s03e"],
    "III — Assurances":      ["s05"],
    "IV — EME":              ["s04"],
    "V — Qualité":           ["s07"],
    "VI/VII — Refi/Trf IMF": ["s08"],
}
ACTION_OPTIONS = ["", "replace", "missing_a", "missing_b", "skip"]


# ===========================================================================
# CONFIG STREAMLIT
# ===========================================================================

st.set_page_config(
    page_title="Apurement BCEAO — Corrections manuelles",
    page_icon="📝",
    layout="wide",
)

st.markdown(
    """
    <style>
      .question-label { font-size: 14px; font-weight: 600; color: #1F4E78; margin-bottom: 4px; }
      .comment-box { background: #FFF8DC; padding: 8px 12px; border-left: 3px solid #FFA500;
                     margin: 4px 0; border-radius: 3px; }
      .value-box { background: #E8F4F8; padding: 6px 12px; border-left: 3px solid #1F4E78;
                   font-family: Consolas, monospace; border-radius: 3px; }
      .suggestion-box { background: #E7F3FE; padding: 6px 12px; border-left: 3px solid #2196F3;
                        border-radius: 3px; margin: 4px 0; }
      .claude-box { background: #E8F5E9; padding: 6px 12px; border-left: 3px solid #4CAF50;
                    border-radius: 3px; margin: 4px 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📝 Apurement BCEAO — Corrections manuelles")
st.caption("Interface mono-utilisateur pour traiter les commentaires CAPI restants")


# ===========================================================================
# CHARGEMENT DES DONNEES (LOCAL ou CLOUD)
# ===========================================================================

@st.cache_data
def _load_labels_local() -> dict[str, str]:
    if not LOCAL_LABELS_JSON.exists():
        return {}
    return json.loads(LOCAL_LABELS_JSON.read_text(encoding="utf-8"))


@st.cache_data
def _load_values_local() -> dict[str, dict]:
    if not LOCAL_VALUES_JSON.exists():
        return {}
    return json.loads(LOCAL_VALUES_JSON.read_text(encoding="utf-8"))


def _load_plan_local():
    return load_plan(LOCAL_PLAN_CSV)


# Mode CLOUD : utiliser file_uploader
def _load_cloud_data():
    """Demande upload des 3 fichiers et les stocke dans session_state."""
    st.warning(
        "⚠️ **Mode Cloud détecté** : vous devez charger vos 3 fichiers de données. "
        "Ils restent uniquement dans votre session navigateur, jamais enregistrés sur le serveur."
    )

    with st.sidebar:
        st.subheader("📂 Charger les données")
        plan_file = st.file_uploader(
            "1. plan_corrections_manuelles.csv",
            type=["csv"],
            help="Le plan de corrections produit par 02_apply_comments.do dans Stata",
        )
        labels_file = st.file_uploader(
            "2. labels_questionnaire.json",
            type=["json"],
            help="Labels variables (produit par extract_labels.py)",
        )
        values_file = st.file_uploader(
            "3. values_by_interview.json",
            type=["json"],
            help="Valeurs actuelles par interview (produit par extract_labels.py)",
        )

    if not (plan_file and labels_file and values_file):
        st.info(
            "👈 Charger les 3 fichiers dans la sidebar pour démarrer.\n\n"
            "**Comment les obtenir ?**\n"
            "1. Lancer Stata `do 02_apply_comments.do` → produit `plan_corrections_manuelles.csv`\n"
            "2. Lancer Python `extract_labels.py` → produit les 2 JSON\n\n"
            "Voir le [README](https://github.com/MoJoop/correction_comments) pour les détails."
        )
        st.stop()

    # Lecture en memoire (jamais ecrit sur disque)
    plan_bytes = plan_file.read()
    plan_io = io.BytesIO(plan_bytes)
    # Detection du separateur sur les premieres lignes
    head = plan_bytes[:2048].decode("utf-8", errors="replace")
    sep = ";" if head.count(";") > head.count(",") else ","
    df_plan = pd.read_csv(
        io.BytesIO(plan_bytes), sep=sep, dtype=str, keep_default_na=False,
        encoding="utf-8-sig", engine="python", on_bad_lines="warn",
    )
    labels = json.loads(labels_file.read().decode("utf-8"))
    values = json.loads(values_file.read().decode("utf-8"))

    return df_plan, sep, labels, values, plan_bytes


# Chargement effectif
if IS_LOCAL_MODE:
    st.caption(f"🖥️ **Mode LOCAL** : données lues depuis `{LOCAL_PLAN_CSV.parent}`")
    try:
        df, sep = _load_plan_local()
    except FileNotFoundError as e:
        st.error(f"❌ {e}")
        st.stop()
    labels = _load_labels_local()
    values_by_iid = _load_values_local()
    plan_bytes_cloud = None  # pas utilise en local

    if not is_writable(LOCAL_PLAN_CSV):
        st.error(
            "🔒 **CSV verrouillé** (ouvert dans Excel ?). Fermez-le et rafraîchissez (F5)."
        )
else:
    st.caption("☁️ **Mode CLOUD** : chargement par upload")
    df, sep, labels, values_by_iid, plan_bytes_cloud = _load_cloud_data()

st.caption(f"Source : {len(df)} lignes, séparateur `{sep!r}`")

USE_BONNE_VALEUR_COL = "bonne_valeur" in df.columns


# ===========================================================================
# Indicateur Claude API
# ===========================================================================

if CLAUDE_API_AVAILABLE:
    st.success("✅ Claude API disponible — bouton 🤖 actif sur chaque commentaire")
else:
    if IS_LOCAL_MODE:
        st.warning(
            "⚠️ Claude API non disponible. Pour activer : définir `ANTHROPIC_API_KEY` "
            "en variable d'env Windows User."
        )
    else:
        st.warning(
            "⚠️ Claude API non disponible. Pour activer en mode Cloud, ajouter dans "
            "`.streamlit/secrets.toml` : `ANTHROPIC_API_KEY = \"sk-ant-...\"`"
        )


# ===========================================================================
# Helpers metier
# ===========================================================================

def section_of_var(var: str) -> str:
    var = var or ""
    for section, prefixes in SECTION_PREFIXES.items():
        for p in prefixes:
            if var.startswith(p):
                return section
    return "Autre"


def get_user_value(row: pd.Series) -> str:
    bv = str(row.get("bonne_valeur", "") or "").strip()
    nv = str(row.get("new_val_manuelle", "") or "").strip()
    return bv if bv else nv


def is_traite(row: pd.Series) -> bool:
    action = str(row.get("action_manuelle", "") or "").strip().lower()
    if action in {"replace", "missing_a", "missing_b", "skip"}:
        if action == "replace":
            return bool(get_user_value(row))
        return True
    return False


def format_value(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "(missing)"
    if isinstance(v, float):
        if v.is_integer():
            return f"{int(v):,}".replace(",", " ")
        return f"{v:,.2f}".replace(",", " ")
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    return str(v)


def save_dataframe(df_to_save: pd.DataFrame, success_msg: str):
    """Sauvegarde la dataframe selon le mode (local/cloud)."""
    if IS_LOCAL_MODE:
        try:
            backup = save_plan(df_to_save, LOCAL_PLAN_CSV, sep=sep,
                                backups_dir=LOCAL_BACKUPS_DIR)
            msg = success_msg
            if backup:
                msg += f" (backup : `{backup.name}`)"
            st.success(msg)
            return True
        except FileLockedError:
            st.error("🔒 Fichier verrouillé (Excel ?). Fermez-le et réessayez.")
            return False
        except Exception as e:
            st.error(f"❌ Erreur sauvegarde : {type(e).__name__}: {e}")
            return False
    else:
        # En mode cloud : on met a jour le session_state + propose un telechargement
        st.session_state["df_modified"] = df_to_save
        st.success(success_msg + " — Cliquer ⬇ Télécharger pour récupérer le CSV.")
        return True


# ===========================================================================
# Sidebar : filtres
# ===========================================================================

with st.sidebar:
    st.divider()
    st.header("Filtres")

    df["_traite"] = df.apply(is_traite, axis=1)
    n_total = len(df)
    n_traite = int(df["_traite"].sum())

    st.metric("Lignes traitées", f"{n_traite} / {n_total}",
              delta=f"-{n_total - n_traite} restantes",
              delta_color="inverse")
    progress = n_traite / n_total if n_total else 0
    st.progress(progress)

    statut_filter = st.radio("Statut", ["À faire", "Traitées", "Toutes"], index=0)

    df["_section"] = df["variable"].apply(section_of_var)
    sections_available = sorted(df["_section"].unique())
    section_filter = st.multiselect(
        "Section thématique", options=sections_available, default=sections_available,
    )

    iid_to_type = {
        iid: str(values_by_iid.get(iid, {}).get("s01aq01", "")) or "Inconnu"
        for iid in df["interview__key"].unique()
    }
    df["_type_inst"] = df["interview__key"].map(iid_to_type)
    types_available = sorted(set(iid_to_type.values()))
    type_filter = st.multiselect(
        "Type d'institution", options=types_available, default=types_available,
    )


# Application des filtres
mask = pd.Series([True] * len(df), index=df.index)
if statut_filter == "À faire":
    mask &= ~df["_traite"]
elif statut_filter == "Traitées":
    mask &= df["_traite"]
mask &= df["_section"].isin(section_filter)
mask &= df["_type_inst"].isin(type_filter)
df_filtered = df[mask].copy()


# ===========================================================================
# Liste des interviews
# ===========================================================================

st.subheader("📂 Sélection de l'interview")

if df_filtered.empty:
    st.info("Aucune ligne ne correspond aux filtres.")
    st.stop()

groups = df_filtered.groupby("interview__key", as_index=False).agg(
    type_inst=("_type_inst", "first"),
    n_filtered=("variable", "count"),
)
groups["nom"] = groups["interview__key"].apply(
    lambda iid: str(values_by_iid.get(iid, {}).get("s01aq02", ""))[:50]
)
groups["sigle"] = groups["interview__key"].apply(
    lambda iid: str(values_by_iid.get(iid, {}).get("s01aq03", ""))[:15]
)
n_traite_par_iid = df.groupby("interview__key")["_traite"].sum().to_dict()
n_total_par_iid = df.groupby("interview__key").size().to_dict()
groups["statut"] = groups["interview__key"].apply(
    lambda iid: (
        "✅" if n_traite_par_iid.get(iid, 0) >= n_total_par_iid.get(iid, 0)
        else f"🟡 {int(n_traite_par_iid.get(iid, 0))}/{int(n_total_par_iid.get(iid, 0))}"
    )
)
groups = groups.sort_values(["n_filtered", "type_inst", "nom"], ascending=[False, True, True])

st.dataframe(
    groups[["statut", "interview__key", "type_inst", "sigle", "nom", "n_filtered"]],
    use_container_width=True, height=220, hide_index=True,
    column_config={
        "statut": st.column_config.TextColumn("Statut", width="small"),
        "interview__key": st.column_config.TextColumn("Key", width="small"),
        "type_inst": st.column_config.TextColumn("Type", width="medium"),
        "sigle": st.column_config.TextColumn("Sigle", width="small"),
        "nom": st.column_config.TextColumn("Nom institution", width="large"),
        "n_filtered": st.column_config.NumberColumn("Cmts (filtrés)", width="small"),
    },
)

all_iids = groups["interview__key"].tolist()
if "current_iid" not in st.session_state or st.session_state.current_iid not in all_iids:
    st.session_state.current_iid = all_iids[0]


def fmt_iid(iid):
    sig = str(values_by_iid.get(iid, {}).get("s01aq03", ""))[:15]
    nom = str(values_by_iid.get(iid, {}).get("s01aq02", ""))[:40]
    return f"{sig or '(no sigle)'} — {nom or '(no name)'} [{iid}]"


current_idx = all_iids.index(st.session_state.current_iid)
current_iid = st.selectbox(
    "Interview à traiter", options=all_iids, format_func=fmt_iid,
    index=current_idx, key="iid_selector",
)
st.session_state.current_iid = current_iid

col_prev, col_pos, col_next, _ = st.columns([1, 1, 1, 5])
with col_prev:
    if st.button("◀ Précédente", disabled=(current_idx == 0)):
        st.session_state.current_iid = all_iids[max(0, current_idx - 1)]
        st.rerun()
with col_pos:
    st.caption(f"{current_idx + 1} / {len(all_iids)}")
with col_next:
    if st.button("Suivante ▶", disabled=(current_idx >= len(all_iids) - 1)):
        st.session_state.current_iid = all_iids[min(len(all_iids) - 1, current_idx + 1)]
        st.rerun()


# ===========================================================================
# Detail interview
# ===========================================================================

st.divider()

inst_vals = values_by_iid.get(current_iid, {})
inst_nom = str(inst_vals.get("s01aq02", ""))
inst_sigle = str(inst_vals.get("s01aq03", ""))
inst_type = str(inst_vals.get("s01aq01", ""))

col_a, col_b, col_c = st.columns(3)
col_a.metric("Institution", inst_nom[:40] or "(non renseigné)")
col_b.metric("Sigle", inst_sigle or "—")
col_c.metric("Type", inst_type or "—")

rows_iid = df_filtered[df_filtered["interview__key"] == current_iid].reset_index()
n_iid = len(rows_iid)
n_traite_iid = int(rows_iid["_traite"].sum())
st.caption(f"**{n_iid} commentaires à traiter** ({n_traite_iid} déjà traités)")


# ===========================================================================
# Bloc par commentaire
# ===========================================================================

for _, row in rows_iid.iterrows():
    orig_idx = row["index"]
    var = row["variable"]
    comment = row["comment"]
    roster = row.get("roster", "") or ""
    id1 = str(row.get("id1", "") or "")
    id2 = str(row.get("id2", "") or "")
    already_traite = bool(row["_traite"])

    label = labels.get(var, "(label non disponible)")
    val_actuelle = inst_vals.get(var)
    val_actuelle_str = format_value(val_actuelle)

    suggestion = suggest_from_comment(comment, var)
    icon = "✅" if already_traite else "⏳"
    header_label = f"{icon} **{var}** — {label[:90]}{'…' if len(label) > 90 else ''}"

    with st.expander(header_label, expanded=not already_traite):
        st.markdown(f"<div class='question-label'>📋 {label}</div>", unsafe_allow_html=True)
        if roster:
            st.caption(f"Roster : `{roster}` (id1=`{id1}`, id2=`{id2}`)")

        col_left, col_right = st.columns(2)
        with col_left:
            st.markdown(
                f"<div class='value-box'><b>Valeur actuelle base</b><br>{val_actuelle_str}</div>",
                unsafe_allow_html=True,
            )
        with col_right:
            comment_disp = str(comment).replace("<", "&lt;").replace(">", "&gt;")
            st.markdown(
                f"<div class='comment-box'><b>💬 Commentaire enquêteur</b><br>{comment_disp}</div>",
                unsafe_allow_html=True,
            )

        if suggestion:
            sug_action = suggestion["action"]
            sug_value = suggestion["value"]
            sug_pat = suggestion["pattern"]
            disp = format_value(sug_value) if sug_value is not None else "—"
            st.markdown(
                f"<div class='suggestion-box'>🤖 <b>Suggestion regex</b> : "
                f"action=<code>{sug_action}</code>, valeur=<code>{disp}</code> "
                f"(pattern : <i>{sug_pat}</i>)</div>",
                unsafe_allow_html=True,
            )

        # Bouton Claude API
        if CLAUDE_API_AVAILABLE:
            claude_key = f"claude_api_{orig_idx}"
            if st.button("🤖 Demander à Claude API", key=f"btn_{claude_key}"):
                with st.spinner("Claude réfléchit..."):
                    try:
                        result = ask_claude_for_correction(
                            comment=str(comment), variable=var, label=label,
                            institution_nom=inst_nom, institution_sigle=inst_sigle,
                            institution_type=inst_type,
                            valeur_actuelle=val_actuelle_str,
                            roster=str(roster), id1=id1, id2=id2,
                        )
                        st.session_state[claude_key] = result
                    except Exception as e:
                        st.error(f"❌ Erreur Claude API : {type(e).__name__}: {e}")

            if claude_key in st.session_state:
                api_sug = st.session_state[claude_key]
                api_action = api_sug.get("action", "skip")
                api_value = api_sug.get("value")
                api_justif = api_sug.get("justification", "")
                value_disp = format_value(api_value) if api_value is not None else "—"
                st.markdown(
                    f"<div class='claude-box'>🤖 <b>Claude API recommande</b> : "
                    f"action=<code>{api_action}</code>, valeur=<code>{value_disp}</code>"
                    f"<br><i>Justification</i> : {api_justif}</div>",
                    unsafe_allow_html=True,
                )
                if st.button("✅ Appliquer Claude", key=f"apply_{claude_key}", type="secondary"):
                    df.loc[orig_idx, "action_manuelle"] = api_action
                    val_to_write = ""
                    if api_value is not None:
                        val_to_write = (str(int(api_value))
                                        if float(api_value).is_integer()
                                        else str(api_value))
                    if USE_BONNE_VALEUR_COL:
                        df.loc[orig_idx, "bonne_valeur"] = val_to_write
                    else:
                        df.loc[orig_idx, "new_val_manuelle"] = val_to_write
                    if "corrige_le" not in df.columns:
                        df["corrige_le"] = ""
                    df.loc[orig_idx, "corrige_le"] = (
                        dt.datetime.now().strftime("%Y-%m-%d %H:%M") + " (Claude API)"
                    )
                    if save_dataframe(df, "✅ Suggestion Claude appliquée"):
                        del st.session_state[claude_key]
                        st.rerun()

        # Saisie manuelle
        existing_action = str(row.get("action_manuelle", "") or "")
        existing_value = get_user_value(row)
        action_default = existing_action or (suggestion["action"] if suggestion else "")
        value_default = existing_value
        if not value_default and suggestion and suggestion["value"] is not None:
            v = suggestion["value"]
            value_default = str(int(v) if float(v).is_integer() else v)

        action_index = ACTION_OPTIONS.index(action_default) if action_default in ACTION_OPTIONS else 0
        key_prefix = f"corr_{orig_idx}"

        col_a, col_b, col_c = st.columns([2, 3, 1])
        with col_a:
            action = st.selectbox(
                "Action", options=ACTION_OPTIONS, index=action_index,
                key=f"{key_prefix}_action",
                help="replace = nouvelle valeur | missing_a = .a | missing_b = .b | skip = ignorer",
            )
        with col_b:
            target_col = "bonne_valeur" if USE_BONNE_VALEUR_COL else "new_val_manuelle"
            new_val = st.text_input(
                f"Valeur ({target_col})",
                value=value_default if action == "replace" else "",
                key=f"{key_prefix}_val",
                placeholder="Saisir un nombre" if action == "replace" else "(non requis)",
                disabled=(action != "replace"),
            )
        with col_c:
            st.write("")
            st.write("")
            save_clicked = st.button("💾 Sauver", key=f"{key_prefix}_save", type="primary")

        if save_clicked:
            if action == "replace" and not str(new_val).strip():
                st.error("⚠️ action=replace nécessite une valeur.")
            else:
                df.loc[orig_idx, "action_manuelle"] = action
                val_to_write = new_val if action == "replace" else ""
                if USE_BONNE_VALEUR_COL:
                    df.loc[orig_idx, "bonne_valeur"] = val_to_write
                else:
                    df.loc[orig_idx, "new_val_manuelle"] = val_to_write
                if "corrige_le" not in df.columns:
                    df["corrige_le"] = ""
                df.loc[orig_idx, "corrige_le"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
                if save_dataframe(df, "✅ Sauvegardé"):
                    st.rerun()


# ===========================================================================
# Export
# ===========================================================================

st.divider()
st.subheader("📤 Export")

df_export = df.drop(columns=[c for c in df.columns if c.startswith("_")], errors="ignore")
buf = io.StringIO()
df_export.to_csv(buf, sep=sep, index=False, encoding="utf-8-sig")
st.download_button(
    "⬇ Télécharger CSV finalisé",
    data=buf.getvalue().encode("utf-8-sig"),
    file_name="plan_corrections_manuelles_complete.csv",
    mime="text/csv",
)

if IS_LOCAL_MODE:
    st.caption(
        "Mode LOCAL : le CSV est aussi sauvegardé en continu dans "
        f"`{LOCAL_PLAN_CSV}`. Quand toutes les corrections sont saisies, "
        "lancer dans Stata `global RUN_02B 1; do run_all.do`."
    )
else:
    st.caption(
        "Mode CLOUD : aucune sauvegarde sur le serveur. "
        "**Pensez à télécharger régulièrement** vos modifications via le bouton ci-dessus."
    )
