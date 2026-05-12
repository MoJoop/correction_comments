# Déploiement sur Streamlit Community Cloud

## 1. Prérequis

- Compte GitHub (gratuit)
- Compte [Streamlit Community Cloud](https://streamlit.io/cloud) (gratuit, signup avec GitHub)
- Clé API Anthropic (optionnel, pour le bouton 🤖 Claude API) — obtenue sur https://console.anthropic.com/

## 2. Forker le repo

Si vous n'êtes pas MoJoop :
1. Aller sur https://github.com/MoJoop/correction_comments
2. Cliquer **Fork** en haut à droite
3. Le fork apparaît dans votre compte

## 3. Déployer sur Streamlit Cloud

1. Aller sur https://streamlit.io/cloud
2. Cliquer **New app**
3. Repository : `votre-username/correction_comments`
4. Branch : `main`
5. Main file path : `app.py`
6. Cliquer **Deploy**

L'app démarre en ~2 min. URL : `https://<app-name>-<random>.streamlit.app`

## 4. Configurer Claude API (optionnel)

Dans la console Streamlit Cloud de votre app :
1. **Settings** → **Secrets**
2. Coller :
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-api03-VOTRE_CLE_ICI"
   ```
3. **Save**
4. L'app redémarre automatiquement

## 5. Activer la confidentialité (recommandé pour BCEAO)

Pour limiter l'accès à votre équipe :
1. **Settings** → **Sharing**
2. **Restrict access** → ajouter les emails autorisés (DIOP, FALL)
3. Les autres utilisateurs voient un écran de login Google

## 6. Utiliser l'app déployée

1. Ouvrir l'URL `https://<app>.streamlit.app`
2. Dans la sidebar, charger les 3 fichiers :
   - `plan_corrections_manuelles.csv`
   - `labels_questionnaire.json`
   - `values_by_interview.json`
3. Travailler sur les corrections
4. **Régulièrement** : cliquer ⬇ Télécharger CSV pour récupérer votre travail
   (rien n'est sauvegardé sur le serveur — protection des données BCEAO)

## Alternatives

### Cloudflare Tunnel (local exposé)
Si vous voulez garder l'app en local mais l'exposer temporairement :
```bash
cloudflared tunnel --url http://localhost:8501
```

### Hetzner / Render / Railway
Pour un déploiement permanent avec contrôle total :
- Hetzner VPS CX11 (3.79 €/mois)
- Render free tier (limites)
- Railway $5/mois
- Suivre la doc Streamlit standard sur serveur

## Limites Streamlit Cloud Free

- Memoire : 1 Go par app
- CPU : ressources partagées
- Réveil après inactivité : ~30s lors du premier accès
- Public ou privé (3 viewers max en gratuit)

Pour ~1500 commentaires × 1 user, le free tier suffit largement.

## Coûts Claude API estimés

Sonnet 4.6 : ~$0.005-0.015 par requête
- Si vous utilisez le bouton 🤖 sur 200 commentaires difficiles : ~$2
- Si pour tous les 1500 : ~$10-15

Beaucoup moins cher que la relance manuelle des institutions.
