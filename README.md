# Auto Directory Submitter

Outil d'auto-soumission de site web aux répertoires de liens gratuits. Il utilise [Playwright](https://playwright.dev/python/) (navigateur headless) pour visiter chaque répertoire, détecter le formulaire de soumission, remplir les champs automatiquement et soumettre votre site.

## Fonctionnalités

- Soumission automatique à **500+ répertoires** de liens gratuits
- Détection intelligente des formulaires (URL, titre, description, mots-clés, email, catégorie)
- Délai aléatoire entre chaque soumission pour éviter le blocage
- Sauvegarde des résultats dans un fichier CSV (`results.csv`)
- Reprise automatique : les répertoires déjà soumis avec succès sont ignorés
- Journalisation complète dans `submission.log`
- Options `--limit` et `--start` pour soumettre par lots

## Prérequis

- Python 3.11+
- pip

## Installation

```bash
# 1. Cloner le dépôt
git clone <url-du-repo>
cd <nom-du-repo>

# 2. Installer les dépendances Python
pip install -r requirements.txt

# 3. Installer les navigateurs Playwright
playwright install chromium
```

## Configuration

Éditez le fichier `config.json` avant de lancer le script :

```json
{
  "site_url": "https://votresite.com",
  "site_title": "Mon Site Web",
  "site_description": "Description courte et pertinente de votre site",
  "site_keywords": "mot-clé1, mot-clé2, mot-clé3",
  "category": "Business",
  "email": "votre@email.com",
  "owner_name": "Votre Nom",
  "submission_delay_min": 3,
  "submission_delay_max": 8,
  "headless": true,
  "timeout": 30,
  "directories_file": "directories.txt",
  "results_file": "results.csv",
  "skip_already_submitted": true
}
```

| Champ | Description |
|---|---|
| `site_url` | URL complète de votre site (obligatoire) |
| `site_title` | Titre de votre site (obligatoire) |
| `site_description` | Description courte, max ~200 caractères (obligatoire) |
| `site_keywords` | Mots-clés séparés par des virgules |
| `email` | Email du propriétaire (obligatoire) |
| `owner_name` | Nom du propriétaire |
| `submission_delay_min/max` | Délai en secondes entre chaque soumission |
| `headless` | `true` = navigateur invisible, `false` = visible |
| `timeout` | Délai max par répertoire en secondes |
| `skip_already_submitted` | Ignorer les répertoires déjà soumis avec succès |

## Utilisation

```bash
# Soumettre à tous les répertoires
python submitter.py

# Soumettre seulement aux 50 premiers
python submitter.py --limit=50

# Reprendre depuis le 100ème (ex: après une interruption)
python submitter.py --start=100

# Combiner : 50 répertoires à partir du 200ème
python submitter.py --start=200 --limit=50
```

## Fichiers de sortie

| Fichier | Description |
|---|---|
| `results.csv` | Résultats détaillés de chaque soumission |
| `submission.log` | Journal complet des opérations |

### Statuts dans results.csv

| Statut | Signification |
|---|---|
| `success` | Confirmation de succès détectée |
| `submitted` | Formulaire soumis (résultat incertain) |
| `skipped` | Déjà soumis précédemment |
| `no_form` | Formulaire de soumission introuvable |
| `no_fields` | Aucun champ URL ou titre trouvé |
| `no_button` | Bouton de soumission introuvable |
| `rejected` | Rejeté par le répertoire (captcha, doublon…) |
| `timeout` | Délai dépassé |
| `error` | Erreur réseau ou autre |

## Soumission multi-sites

Pour soumettre **plusieurs sites en même temps** (ranki.ai, clipmotion.ai, vends-le.fr…) :

```bash
# Lancer pour tous les sites configurés
python3 submit_multi.py all

# Lancer pour des sites spécifiques
python3 submit_multi.py ranki clipmotion

# Limiter à 50 répertoires par site
python3 submit_multi.py all --limit=50

# Voir les sites disponibles
python3 submit_multi.py help
```

Chaque site a sa propre config dans `sites/` :

| Fichier | Site | Liste répertoires |
|---|---|---|
| `sites/ranki.json` | ranki.ai | `directories_ai.txt` |
| `sites/autopilotgeo.json` | autopilotgeo.com | `directories_ai.txt` |
| `sites/clipmotion.json` | clipmotion.ai | `directories_ai.txt` |
| `sites/trust-avis.json` | trust-avis.com | `directories_fr.txt` |
| `sites/vends-le.json` | vends-le.fr | `directories_fr.txt` |

Pour ajouter un nouveau site : copier un fichier JSON existant dans `sites/`, modifier les infos, puis `python3 submit_multi.py mon-site`.

## Listes de répertoires

| Fichier | Contenu | Sites cibles |
|---|---|---|
| `directories.txt` | 687 annuaires généraux | Tous types de sites |
| `directories_ai.txt` | 100+ répertoires AI/SaaS (Futurepedia, Product Hunt…) | Outils IA et SaaS |
| `directories_fr.txt` | 80+ annuaires français (PagesJaunes, Gralon…) | Sites en français |

## Guide soumission manuelle

Certains top-répertoires (Product Hunt, G2, Capterra...) nécessitent une soumission manuelle avec compte et screenshots. Consultez **`MANUAL_GUIDE.md`** pour les instructions détaillées, les taglines prêtes à copier et les newsletters à contacter pour chaque site.

## Comment ça fonctionne techniquement

Le script utilise **Playwright** (navigateur Chromium headless — totalement invisible, 0 fenêtre Chrome ouverte). Pour chaque répertoire :

1. **Navigation** → Visite la page d'accueil du répertoire
2. **Détection** → Trouve la page de soumission (cherche les liens "Submit", "Add URL"…)
3. **Remplissage** → Détecte et remplit les champs URL, Titre, Description, Mots-clés, Email
4. **Soumission** → Clique sur le bouton "Submit"
5. **Log** → Sauvegarde le résultat dans `results.csv`

**Note :** Les sites protégés par Cloudflare ou CAPTCHA sont automatiquement marqués comme "failed" et ignorés — aucune erreur bloquante.

## Structure du projet

```
.
├── submitter.py         # Script principal d'auto-soumission
├── submit_multi.py      # Lanceur multi-sites
├── config.json          # Config exemple (à personnaliser)
├── directories.txt      # 687 annuaires généraux
├── directories_ai.txt   # 100+ répertoires AI/SaaS
├── directories_fr.txt   # 80+ annuaires français
├── MANUAL_GUIDE.md      # Guide soumission manuelle (top répertoires)
├── requirements.txt     # Dépendances Python
├── sites/
│   ├── ranki.json       # Config ranki.ai
│   ├── autopilotgeo.json
│   ├── clipmotion.json
│   ├── trust-avis.json
│   └── vends-le.json
├── results_*.csv        # Résultats par site (générés auto)
└── submission*.log      # Journaux (générés auto)
```

## Remarques

- Certains répertoires peuvent être hors ligne, utiliser des CAPTCHAs ou nécessiter une validation manuelle.
- Il est recommandé de soumettre par lots de 50–100 répertoires par session.
- Ce script est fourni à des fins légitimes de référencement (SEO white-hat).
