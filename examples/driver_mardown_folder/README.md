# driver_markdown_folder — Manuel

**Type** : `script` · **Tier minimum** : Pro  
**SDK** : Kno v1.9+ · **Dépendances** : aucune (stdlib Python uniquement)

---

## Table des matières

1. [Description](#1-description)
2. [Installation](#2-installation)
3. [Paramètres](#3-paramètres)
4. [Comportement détaillé](#4-comportement-détaillé)
5. [Exemples de configuration](#5-exemples-de-configuration)
6. [Format des chunks produits](#6-format-des-chunks-produits)
7. [Cas limites et gestion des erreurs](#7-cas-limites-et-gestion-des-erreurs)
8. [Tester le driver](#8-tester-le-driver)
9. [Compiler avant livraison](#9-compiler-avant-livraison)
10. [FAQ](#10-faq)

---

## 1. Description

`driver_markdown_folder` indexe tous les fichiers `.md` présents dans un dossier local. Il produit **un chunk par fichier**, ce qui est adapté aux bases de connaissances, documentations techniques, wikis internes ou notes exportées depuis Obsidian, Notion, MkDocs, etc.

**Ce que fait le driver :**
- Scanne un dossier (récursivement ou non)
- Lit chaque fichier `.md` en UTF-8
- Extrait et supprime optionnellement le frontmatter YAML (`--- ... ---`)
- Construit un titre intelligent (frontmatter → heading → nom de fichier)
- Ignore les fichiers trop courts
- Retourne un chunk Kno par fichier avec les métadonnées de chemin

**Ce que le driver ne fait pas :**
- Il ne **découpe pas** les fichiers longs en sous-chunks — un fichier = un chunk. Pour des fichiers de plusieurs milliers de mots, Kno gère lui-même la fenêtre de contexte lors de la recherche.
- Il ne **surveille pas** les modifications en temps réel — relancer l'indexation manuellement pour prendre en compte les nouveaux fichiers.
- Il ne lit pas les fichiers `.mdx`, `.rst` ou `.txt` — uniquement `.md`.

---

## 2. Installation

### Depuis le SDK

```bash
# Cloner le repo SDK
git clone https://github.com/kno-by-Fdevelopment-LTD/kno-sdk.git

# Copier le driver dans le dossier plugins de votre installation Kno
cp -r kno-sdk/examples/driver_markdown_folder  /chemin/vers/kno/plugins/
```

### Manuellement

1. Créer le dossier `plugins/driver_markdown_folder/` à côté du binaire Kno
2. Y déposer `manifest.json` et `driver.py` (ou `driver.pyc`)
3. Ouvrir l'interface admin Kno → **Sources** — le driver apparaît immédiatement

> ✅ Aucun redémarrage nécessaire. Kno rescanne `plugins/` à chaque ouverture du panneau Sources.

### Structure attendue

```
kno/                          ← dossier racine de Kno
├── kno.exe  (ou ./kno)
└── plugins/
    └── driver_markdown_folder/
        ├── manifest.json
        └── driver.py         ← ou driver.pyc
```

---

## 3. Paramètres

Les paramètres sont saisis dans l'interface admin Kno lors de la création d'une source.

| Paramètre | Type | Obligatoire | Défaut | Description |
|---|---|:---:|---|---|
| `folder_path` | `text` | **Oui** | — | Chemin absolu vers le dossier contenant les fichiers `.md` |
| `recursive` | `select` | Non | `yes` | `yes` — scanner tous les sous-dossiers récursivement · `no` — dossier racine uniquement |
| `strip_frontmatter` | `select` | Non | `yes` | `yes` — supprimer le bloc `--- ... ---` avant indexation · `no` — conserver le frontmatter dans le contenu |
| `min_length` | `number` | Non | `50` | Longueur minimale du contenu (en caractères) après nettoyage. Les fichiers en dessous de ce seuil sont ignorés. |

### `folder_path` — chemins valides

| OS | Exemple |
|---|---|
| Linux / macOS | `/home/user/docs` ou `/data/wiki` |
| Windows | `C:\Users\user\Documents\Notes` |
| Chemin réseau (monté) | `/mnt/nas/documentation` |

> ⚠️ Le chemin doit être **absolu**. Les chemins relatifs ne sont pas supportés.  
> ⚠️ Kno doit avoir les droits de **lecture** sur le dossier et ses sous-dossiers.

---

## 4. Comportement détaillé

### 4.1 Collecte des fichiers

Le driver liste tous les fichiers dont l'extension est `.md` (insensible à la casse — `.MD` fonctionne aussi). Les fichiers sont triés par chemin alphabétique avant traitement, ce qui garantit un ordre d'indexation reproductible.

En mode **récursif** (`recursive=yes`), tous les sous-dossiers imbriqués sont parcourus :

```
docs/
├── intro.md              ✓ indexé
├── guide/
│   ├── installation.md   ✓ indexé
│   └── config.md         ✓ indexé
├── api/
│   └── reference.md      ✓ indexé
└── images/
    └── schema.png        ✗ ignoré (pas .md)
```

En mode **non-récursif** (`recursive=no`), seul le dossier racine est scanné :

```
docs/
├── intro.md              ✓ indexé
├── guide/
│   └── installation.md   ✗ ignoré (sous-dossier)
└── api/
    └── reference.md      ✗ ignoré (sous-dossier)
```

### 4.2 Strip du frontmatter YAML

Quand `strip_frontmatter=yes`, le driver détecte et supprime les blocs de métadonnées YAML en début de fichier :

```markdown
---
title: Mon document
author: Jean Dupont
date: 2025-03-01
tags: [kno, sdk, documentation]
---

# Contenu réel du document

Le texte indexé commence ici...
```

Devient dans le chunk :

```
title   → "Mon document"  (extrait du frontmatter)
content → "# Contenu réel du document\n\nLe texte indexé commence ici..."
metadata → { "title": "Mon document", "author": "Jean Dupont", "date": "2025-03-01", ... }
```

> ℹ️ Seuls les champs `clé: valeur` simples sont extraits du frontmatter. Les valeurs imbriquées (listes YAML, objets) sont ignorées mais le bloc est quand même supprimé du contenu.

### 4.3 Construction du titre

Le titre du chunk est résolu selon cette priorité :

```
1. Champ "title" dans le frontmatter YAML     → "Mon document"
        ↓ absent
2. Premier heading # dans le contenu          → "Mon document"
        ↓ absent
3. Nom de fichier humanisé                    → "mon-document.md" → "Mon document"
```

Exemples de transformation du nom de fichier :

| Nom de fichier | Titre généré |
|---|---|
| `getting-started.md` | `Getting started` |
| `api_reference_v2.md` | `Api reference v2` |
| `README.md` | `Readme` |
| `2025-03-01-release-notes.md` | `2025 03 01 release notes` |

### 4.4 Filtre de longueur minimale

Les fichiers dont le contenu (après strip du frontmatter et `.strip()`) est inférieur à `min_length` caractères sont **silencieusement ignorés** — ils n'apparaissent pas dans les chunks retournés et ne génèrent pas d'erreur.

Ce filtre est utile pour ignorer les fichiers vides, les placeholders (`# TODO`) ou les index de navigation qui ne contiennent pas de contenu substantiel.

---

## 5. Exemples de configuration

### Documentation technique (MkDocs, Docusaurus)

```
folder_path       : /srv/docs/site/docs
recursive         : yes
strip_frontmatter : yes
min_length        : 100
```

### Notes Obsidian

```
folder_path       : /Users/alice/Obsidian Vault/Notes
recursive         : yes
strip_frontmatter : yes
min_length        : 50
```

> Les notes Obsidian utilisent souvent du frontmatter YAML (`tags`, `aliases`, `created`). Activer `strip_frontmatter` évite d'indexer ces métadonnées dans le contenu.

### Wiki interne (dossier réseau monté)

```
folder_path       : /mnt/nas/wiki/pages
recursive         : yes
strip_frontmatter : no
min_length        : 30
```

### Dossier racine uniquement (changelog, release notes)

```
folder_path       : /app/releases
recursive         : no
strip_frontmatter : no
min_length        : 50
```

---

## 6. Format des chunks produits

Chaque fichier `.md` valide produit un chunk avec la structure suivante :

```python
{
    "title":   "Titre du document",        # str — voir section 4.3
    "content": "Contenu markdown brut...", # str — texte complet après nettoyage
    "source":  "driver_markdown_folder",   # str — identifiant fixe du driver
    "metadata": {
        "path":     "guide/installation.md",  # chemin relatif au dossier source
        "filename": "installation.md",         # nom de fichier seul
        "size":     4821,                      # taille du fichier original en octets
        # + tous les champs extraits du frontmatter YAML (si strip_frontmatter=yes) :
        "title":    "Installation Guide",     # ex. champ frontmatter
        "author":   "Jean Dupont",            # ex. champ frontmatter
        "date":     "2025-03-01",             # ex. champ frontmatter
    }
}
```

### Utilisation des métadonnées dans Kno

Le champ `metadata.path` permet de retrouver l'emplacement original d'un fichier dans les résultats de recherche. Kno affiche les métadonnées dans le panneau de sources lors d'une réponse.

---

## 7. Cas limites et gestion des erreurs

| Situation | Comportement |
|---|---|
| `folder_path` vide ou absent | Lève `ValueError` avec message explicite |
| Dossier inexistant | Lève `FileNotFoundError` avec le chemin concerné |
| Aucun fichier `.md` trouvé | Retourne une liste vide `[]` sans erreur |
| Fichier non lisible (permissions) | Fichier **ignoré silencieusement** — les autres fichiers continuent d'être indexés |
| Fichier avec encodage invalide | Lu avec `errors="replace"` — les caractères invalides sont remplacés par `?` |
| Contenu trop court après strip | Fichier **ignoré silencieusement** (filtre `min_length`) |
| Frontmatter mal formé | Le bloc `---` est supprimé, aucun champ n'est extrait des métadonnées |
| Fichier `.MD` (majuscules) | ✅ Pris en compte — la détection de l'extension est insensible à la casse |

---

## 8. Tester le driver

### Test intégré (sans Kno)

Le fichier `test_driver.py` inclut une suite de 5 tests automatisés avec des fichiers `.md` d'exemple générés en mémoire :

```bash
cd plugins/driver_markdown_folder
python test_driver.py
```

Output attendu :
```
────────────────────────────────────────────────────────────
 driver_markdown_folder — test suite
────────────────────────────────────────────────────────────

[TEST 1] Built-in sample folder (recursive, strip frontmatter)
  → scan: 5 file(s) to process
  → [1/5] drivers/api-driver.md
  ...
  ✓ 4 chunks returned (empty-file.md skipped correctly)

[TEST 2] Non-recursive (top-level only)
  ✓ 2 chunks (subfolders correctly excluded)

[TEST 3] Frontmatter NOT stripped
  ✓ Frontmatter present in content as expected

[TEST 4] Invalid folder path
  ✓ FileNotFoundError raised correctly

[TEST 5] Missing folder_path param
  ✓ ValueError raised correctly

 ✓ All tests passed.
```

### Test sur un vrai dossier

```bash
python test_driver.py --folder /chemin/vers/votre/dossier
```

### Test via le test harness SDK

```bash
python tools/test_harness.py plugins/driver_markdown_folder \
  --param folder_path=/chemin/vers/votre/dossier \
  --param recursive=yes \
  --param strip_frontmatter=yes \
  --param min_length=50
```

### Validation du manifest

```bash
python tools/validate_manifest.py plugins/driver_markdown_folder/manifest.json
```

---

## 9. Compiler avant livraison

Le driver n'a aucune dépendance tierce — la compilation en `.pyc` est suffisante.

```bash
# Compiler
python3 -m py_compile driver.py
cp __pycache__/driver.cpython-*.pyc driver.pyc

# Mettre à jour le manifest
# "entry": "driver.pyc"

# Supprimer la source
rm driver.py

# Packager
python tools/build_driver.py plugins/driver_markdown_folder --output dist/
# → dist/driver_markdown_folder_v1.0.0.zip
```

---

## 10. FAQ

**Q : Puis-je indexer des fichiers `.txt` ou `.rst` avec ce driver ?**  
Non — seuls les fichiers `.md` sont pris en compte. Pour d'autres formats, créez un driver dédié en vous basant sur ce template et en modifiant le filtre d'extension dans `_collect_files()`.

**Q : Mes fichiers contiennent des images Markdown (`![alt](path)`). Est-ce un problème ?**  
Non — les balises d'image sont indexées comme du texte. Kno n'interprète pas les images référencées — seul le texte alt et la balise sont présents dans le contenu.

**Q : Mes notes font plusieurs milliers de mots. Faut-il les découper ?**  
Non — Kno gère la fenêtre de contexte lors de la recherche. Un fichier long produit un chunk long, et Kno en extrait les passages les plus pertinents pour répondre à la question.

**Q : Le driver gère-t-il les symlinks ?**  
`os.walk()` suit les symlinks vers des dossiers par défaut sous Linux/macOS. Les symlinks vers des fichiers sont traités comme des fichiers normaux.

**Q : Dois-je relancer l'indexation quand j'ajoute de nouveaux fichiers ?**  
Oui — le driver lit le dossier au moment de l'indexation uniquement. Pour garder Kno à jour, relancer l'indexation manuellement depuis **Admin → Sources** après ajout ou modification de fichiers.

**Q : Que se passe-t-il si deux fichiers ont le même nom dans des sous-dossiers différents ?**  
Ils sont tous deux indexés. Le champ `metadata.path` contient le chemin relatif complet (`guide/intro.md`, `api/intro.md`) ce qui les distingue dans les résultats.

---

*driver_markdown_folder v1.0.0 · Kno SDK v1.9 · [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk)*