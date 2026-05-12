# Correction Comments — App d'apurement BCEAO

Interface Streamlit mono-utilisateur pour traiter les commentaires CAPI
(Survey Solutions) d'une enquête BCEAO/UEMOA, avec suggestions automatiques
(parser regex + Claude API).

> **Contexte** : enquête BCEAO sur l'offre de services financiers UEMOA,
> volet OFFRE-Sénégal (SN2). L'app permet de corriger les ~1500 commentaires
> d'enquêteurs qui n'ont pas pu être traités automatiquement par le pipeline
> Stata.

## Démo en ligne

🌐 Déployable gratuitement sur [Streamlit Community Cloud](https://streamlit.io/cloud) :
voir [DEPLOY.md](DEPLOY.md).

## Fonctionnalités

- **Vue par interview** : groupage des commentaires par institution
- **Contexte complet** : label de la question, valeur actuelle, commentaire enquêteur
- **Suggestions automatiques** :
  - 🤖 Parser regex local (milliards, millions, %, valeurs brutes, non disponible…)
  - 🤖 Claude API (Sonnet 4.6) — appel direct depuis l'app, justification courte
- **Sauvegarde immédiate** avec backup horodaté (mode local) ou téléchargement
  (mode cloud)
- **Filtres** : statut, section thématique, type d'institution
- **Export CSV** finalisé compatible avec le pipeline Stata aval

## Modes de fonctionnement

L'app détecte automatiquement son environnement :

### Mode LOCAL
Si elle tourne sur la machine de développement (paths absolus présents) :
- Lit `D:\programme_offre\Log\plan_corrections_manuelles.csv` directement
- Sauvegarde en continu dans le même fichier
- Backups horodatés dans `D:\programme_offre\correction_app\data\backups\`

### Mode CLOUD
Sinon (Streamlit Community Cloud, autre machine) :
- L'utilisateur charge 3 fichiers via la sidebar :
  1. `plan_corrections_manuelles.csv`
  2. `labels_questionnaire.json`
  3. `values_by_interview.json`
- Les données restent en mémoire (jamais écrites sur disque serveur)
- L'utilisateur télécharge le CSV mis à jour avec le bouton ⬇

## Lancement local

```bash
pip install -r requirements.txt
streamlit run app.py
```

Optionnel : pour activer Claude API, définir la clé :
- **Windows** : variable d'env utilisateur `ANTHROPIC_API_KEY`
- **Linux/Mac** : `export ANTHROPIC_API_KEY=sk-ant-...`
- **Streamlit Cloud** : Settings → Secrets → coller le contenu de
  `.streamlit/secrets.toml.example` en remplaçant la clé

## Structure du projet

```
correction_comments/
├── app.py                       # interface Streamlit (mode LOCAL ou CLOUD auto)
├── utils/
│   ├── parse_comment.py        # parser regex (milliards, %, etc.)
│   ├── io_csv.py               # lecture/ecriture CSV robuste
│   └── claude_api.py           # wrapper Anthropic API
├── requirements.txt
├── .streamlit/
│   └── secrets.toml.example    # template pour Streamlit Cloud
├── .gitignore                   # exclut données confidentielles
├── DEPLOY.md                    # instructions deploiement
└── README.md
```

## Sécurité

- ✅ Aucune donnée BCEAO confidentielle dans le repo (cf. `.gitignore`)
- ✅ Pas de sauvegarde serveur en mode cloud — les données restent dans
  la session utilisateur
- ⚠️ L'app n'a **pas d'authentification** native. Pour Streamlit Cloud :
  - Activer le **mode privé** (visible uniquement aux invités)
  - Ou utiliser **Streamlit Community Cloud Authentication**
  - Voir [DEPLOY.md](DEPLOY.md) pour les détails

## Pipeline en amont

Cette app est l'avant-dernière étape d'un pipeline Stata plus large
(décompression Survey Solutions → append → reshape → analyse). Elle traite
le CSV `plan_corrections_manuelles.csv` produit par `02_apply_comments.do`.

Après l'app, le CSV finalisé alimente `02b_apply_comments_manuels.do` qui
injecte les corrections dans la base.

## Licence

Usage interne ANSD-Sénégal / BCEAO. Code redistribuable selon les termes du
projet UEMOA.
