# Kno SDK — Guide de développement de drivers

**v1.9 · Fdevelopment LTD**  
📦 [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk)  
📧 contact@fdevelopment.eu  

> 🔒 **Kno est 100% local** — aucune donnée ne quitte votre infrastructure. Les drivers opèrent dans le même environnement isolé.

---

## Table des matières

1. [Introduction](#1-introduction)
2. [Structure d'un driver](#2-structure-dun-driver)
3. [Contrat d'interface Python](#3-contrat-dinterface-python)
4. [Exemple](#4-exemple)
5. [Protection et distribution](#5-protection-et-distribution)
6. [Installation et test](#6-installation-et-test)
7. [Référence rapide](#7-référence-rapide)

---

## 1. Introduction

Depuis la version 1.9.0, Kno intègre un système de sources de données pluggables. Ce mécanisme permet d'alimenter l'index FAISS d'une collection Kno à partir de sources personnalisées : APIs internes, bases de données SQL, stockages BLOB, ou scripts Python sur mesure.

Les drivers sont développés et distribués séparément du binaire Kno principal. Ils s'installent en copiant un dossier dans le répertoire `plugins/` et sont détectés automatiquement au démarrage.

### 1.1 Principe de fonctionnement

Le cycle de vie d'un driver est le suivant :

1. **Détection** — au démarrage, Kno scanne `plugins/` et lit chaque `manifest.json`
2. **UI auto** — le formulaire de configuration est généré automatiquement depuis les `params` du manifest
3. **Paramétrage** — l'administrateur saisit les valeurs (URL, credentials, requête…) dans l'interface
4. **Indexation** — Kno appelle `run(params)` — le driver retourne une liste de chunks
5. **FAISS** — les chunks sont transformés en embeddings et indexés dans la collection cible

### 1.2 Droits par tier de licence

| Type de driver | Étudiant | Solo | Pro | Business |
|---|:---:|:---:|:---:|:---:|
| API REST | — | — | ✓ | ✓ |
| Script Python | — | — | ✓ | ✓ |
| SQL (MySQL, PG, Oracle…) | — | — | — | ✓ |
| BLOB (S3, Azure, FS…) | — | — | — | ✓ |

---

## 2. Structure d'un driver

Un driver est un dossier autonome placé dans `plugins/`. Il contient deux fichiers obligatoires :

```
plugins/
└── driver_mon_connecteur/
    ├── manifest.json      ← métadonnées & définition des paramètres UI
    └── driver.py          ← logique d'import (ou .pyc / .so compilé)
```

> ✅ Le nom du dossier est libre mais doit être unique. Utiliser un préfixe `driver_` est une convention recommandée.

### 2.1 manifest.json

Le manifest décrit le driver et définit les paramètres affichés dans l'interface d'administration.

```json
{
  "id":              "driver_mon_connecteur",
  "name":            "Mon Connecteur",
  "type":            "script",
  "version":         "1.0.0",
  "author":          "Votre Nom",
  "description":     "Description courte de ce que fait le driver.",
  "entry":           "driver.py",
  "kno_sdk_version": "1.9",
  "params": [
    {
      "key":         "source_path",
      "label":       "Chemin source",
      "type":        "text",
      "placeholder": "/data/documents",
      "hint":        "D'où le driver doit-il récupérer les données."
    },
    {
      "key":   "secret_token",
      "label": "Token secret",
      "type":  "password",
      "hint":  "Stocké chiffré — jamais affiché après la sauvegarde."
    },
    {
      "key":     "max_items",
      "label":   "Nombre max d'éléments",
      "type":    "number",
      "default": "100"
    },
    {
      "key":     "mode",
      "label":   "Mode de récupération",
      "type":    "select",
      "default": "full",
      "options": [
        { "value": "full",        "label": "Complet — récupérer tous les éléments" },
        { "value": "incremental", "label": "Incrémental — nouveaux éléments uniquement" }
      ]
    }
  ]
}
```

#### Champs du manifest

| Champ | Obligatoire | Description |
|---|:---:|---|
| `id` | **Oui** | Identifiant unique — doit correspondre exactement au nom du dossier |
| `name` | **Oui** | Nom affiché dans l'interface d'administration |
| `type` | **Oui** | `api` \| `sql` \| `blob` \| `script` |
| `version` | Non | Version sémantique (ex : `1.0.0`) |
| `author` | Non | Auteur ou société |
| `description` | Non | Description courte affichée dans la liste (max 120 caractères) |
| `entry` | **Oui** | Nom du fichier d'entrée (`.py`, `.pyc`, `.so`, `.pyd`) |
| `kno_sdk_version` | Non | Version SDK cible (ex : `"1.9"`) — recommandé pour la compatibilité |
| `params` | Non | Tableau de définitions de paramètres — génère le formulaire UI automatiquement |

#### Types de paramètres (`params[].type`)

| Type | Élément UI | Notes |
|---|---|---|
| `text` | Champ texte | Par défaut pour la plupart des paramètres |
| `password` | Champ masqué | Stocké chiffré dans `config.json` — jamais affiché après la sauvegarde |
| `number` | Champ numérique | Valeur passée en chaîne — caster avec `int()` ou `float()` dans `run()` |
| `textarea` | Zone multiligne | Idéal pour les requêtes ou la configuration multiligne |
| `select` | Liste déroulante | Nécessite un champ `options: [{"value": ..., "label": ...}]` |

---

## 3. Contrat d'interface Python

Le fichier d'entrée doit exposer une **unique fonction `run()`**. C'est le seul point de contact entre Kno et le driver.

### 3.1 Signature

```python
def run(params: dict, progress_callback=None) -> list[dict]:
    ...
```

| Paramètre | Type | Description |
|---|---|---|
| `params` | `dict` | Valeurs saisies par l'admin — clés = `manifest.params[].key` |
| `progress_callback` | `callable \| None` | Fonction optionnelle pour remonter des événements en temps réel vers l'UI Kno |
| **retour** | `list[dict]` | Liste de chunks au format Kno (voir section 3.2) |

> ⚠️ Toutes les valeurs de `params` sont des **chaînes de caractères**, telles que saisies dans le formulaire admin. Toujours caster explicitement :
> ```python
> max_items = int(params.get("max_items", "100"))
> ```

### 3.2 Format d'un chunk

Chaque élément retourné par `run()` doit respecter cette structure :

```python
{
    "title":    str,   # Titre du document ou de l'entrée   [obligatoire]
    "content":  str,   # Texte brut indexable               [obligatoire]
    "source":   str,   # Identifiant du driver              [obligatoire]
    "metadata": dict,  # Données arbitraires (id, url…)    [optionnel]
}
```

> ⚠️ Les champs `title`, `content` et `source` sont **obligatoires**. Un chunk avec un `content` vide sera silencieusement ignoré par le moteur d'indexation.

### 3.3 Progress callback

Le `progress_callback` envoie des événements en temps réel à la barre de progression Kno. Son usage est optionnel mais fortement recommandé pour les imports volumineux.

```python
# Annoncer le nombre total d'éléments — appeler une fois, au départ
progress_callback({"type": "scan", "total": 250})

# Signaler chaque élément au moment de son traitement
progress_callback({
    "type":  "loading",
    "file":  "Article #42",   # label affiché dans la barre de progression
    "index": 42,              # position courante (base 1)
    "total": 250,
})
```

| Type d'événement | Quand l'appeler |
|---|---|
| `scan` | Une fois, après avoir récupéré la liste des éléments — annonce le total |
| `loading` | Une fois par élément, juste avant de le traiter |

---

## 4. Exemple

Le template ci-dessous montre la **structure minimale** que tout driver doit implémenter. Remplissez `_fetch()` et `_to_chunk()` avec votre propre logique.

Pour des connecteurs prêts à l'emploi vers les systèmes courants (APIs REST, bases de données SQL, stockage BLOB), consultez le **[Kno Driver Store](https://kno.fdevelopment.eu/store)**.

```python
# driver.py — Kno SDK v1.9 template
# Remplacez _fetch() et _to_chunk() par votre propre logique.

DRIVER_ID = "driver_mon_connecteur"   # doit correspondre à "id" dans manifest.json


def run(params: dict, progress_callback=None) -> list[dict]:
    """Point d'entrée appelé par Kno quand l'utilisateur déclenche l'indexation."""

    # 1. Lire et valider les paramètres
    source = params.get("source_path", "").strip()
    if not source:
        raise ValueError("Le paramètre 'source_path' est obligatoire.")

    # 2. Récupérer les données brutes depuis votre source
    items = _fetch(params)

    # 3. Annoncer le total à la barre de progression
    if progress_callback:
        progress_callback({"type": "scan", "total": len(items)})

    # 4. Convertir en chunks Kno
    chunks = []
    for i, item in enumerate(items):
        if progress_callback:
            progress_callback({
                "type":  "loading",
                "file":  _label(item, i),
                "index": i + 1,
                "total": len(items),
            })
        chunk = _to_chunk(item, i)
        if chunk.get("content"):          # ignorer les chunks sans contenu
            chunks.append(chunk)

    return chunks


def _fetch(params: dict) -> list:
    """
    Récupère les données brutes depuis votre source.
    Remplacez cette fonction par votre implémentation :
      - lire des fichiers depuis un répertoire
      - appeler un service interne
      - interroger un système propriétaire
      - parser un format personnalisé
    """
    raise NotImplementedError("Implémentez _fetch() avec votre logique de récupération de données.")


def _to_chunk(item, index: int) -> dict:
    """Convertit un élément brut en chunk compatible Kno."""
    return {
        "title":    str(item.get("title",   f"Élément {index + 1}")),
        "content":  str(item.get("content", "")),
        "source":   DRIVER_ID,
        "metadata": {
            # "id":  item.get("id"),
            # "url": item.get("url"),
        },
    }


def _label(item, index: int) -> str:
    """Retourne un libellé lisible pour la barre de progression."""
    if isinstance(item, dict):
        return str(item.get("title") or item.get("name") or item.get("id") or f"Élément {index + 1}")
    return f"Élément {index + 1}"
```

> 💡 **Besoin d'un connecteur pour une API REST, MySQL, PostgreSQL, SQL Server, Oracle ou Azure Blob ?**  
> Des drivers certifiés et prêts à déployer sont disponibles sur le **[Kno Driver Store](https://kno.fdevelopment.eu/store)**.  
> Le développement de drivers sur mesure est également disponible sur devis — contact@fdevelopment.eu

---

## 5. Protection et distribution

Les drivers sont distribués séparément du binaire Kno. Le code source peut être protégé avant livraison selon le niveau de confidentialité souhaité.

### 5.1 Compilation .pyc (standard)

La compilation en bytecode Python est la méthode la plus simple. Elle suffit pour la grande majorité des cas.

```bash
# Compiler le script
python3 -m py_compile driver.py

# Le .pyc est généré dans __pycache__/ — copier et renommer
cp __pycache__/driver.cpython-312.pyc driver_mon_connecteur/driver.pyc

# Supprimer le fichier source du dossier de livraison
rm driver_mon_connecteur/driver.py
```

Mettre à jour `entry` dans `manifest.json` :
```json
"entry": "driver.pyc"
```

> ℹ️ `importlib.util.spec_from_file_location`, utilisé par Kno pour charger les drivers, supporte nativement les fichiers `.pyc`.

> ⚠️ Les fichiers `.pyc` sont du bytecode, pas des binaires natifs. Ils peuvent être décompilés avec des outils comme `uncompyle6`. Pour une logique sensible, utiliser Cython.

### 5.2 Compilation Cython (protection maximale)

Cython compile le script en code natif (`.so` sur Linux/macOS, `.pyd` sur Windows). Le résultat est un binaire opaque — ni décompilable, ni lisible.

```bash
# Installer Cython
pip install cython

# Compiler vers .so (Linux / macOS)
cython --embed driver.py -o driver.c
gcc -shared -fPIC -o driver.so driver.c \
    $(python3-config --includes --ldflags)

# Sur Windows (via MSVC ou MinGW) → génère driver.pyd
```

Mettre à jour `entry` dans `manifest.json` :
```json
"entry": "driver.so"
```

> ⚠️ Les binaires Cython sont **spécifiques à la plateforme** (OS + architecture CPU). Il faut compiler séparément pour chaque cible :

| Cible | Extension | Compiler sur |
|---|---|---|
| Linux x64 | `.so` | Machine Linux x64 ou Docker |
| macOS Intel | `.so` | macOS Intel (x86_64) |
| macOS Apple Silicon | `.so` | macOS ARM (M1/M2/M3) |
| Windows x64 | `.pyd` | Windows x64 avec MSVC ou MinGW |

### 5.3 Contenu de livraison recommandé

| Fichier | Visible client | Contenu |
|---|:---:|---|
| `manifest.json` | ✅ Oui (voulu) | Métadonnées et définition du formulaire UI |
| `driver.pyc` / `driver.so` | ❌ Non (bytecode) | Logique driver compilée — source non visible |
| `README.txt` (optionnel) | ✅ Oui | Instructions d'installation et paramètres attendus |

---

## 6. Installation et test

### 6.1 Installation côté client

1. Copier le dossier du driver dans `plugins/`
2. Ouvrir l'interface d'administration Kno
3. Aller dans **Admin → Sources** — le driver apparaît immédiatement dans la liste
4. Créer une nouvelle source, saisir les paramètres, choisir la collection cible
5. Cliquer sur **Indexer** — la progression s'affiche en temps réel

> ✅ Kno rescanne `plugins/` à chaque ouverture du panneau Sources — **pas de redémarrage nécessaire** pour un nouveau driver.

### 6.2 Tester son driver en isolation

Utilisez le test harness du SDK pour valider votre driver sans l'installer dans Kno :

```bash
python tools/test_harness.py plugins/driver_mon_connecteur \
  --param source_path=/data/documents \
  --param max_items=5
```

Ou écrivez votre propre script de test avec le même chargeur que Kno utilise en interne :

```python
# test_driver.py
import importlib.util

spec   = importlib.util.spec_from_file_location(
    "driver", "plugins/driver_mon_connecteur/driver.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def progress(e): print(e)

chunks = module.run(
    params={"source_path": "/data/test", "max_items": "5"},
    progress_callback=progress
)
print(f"{len(chunks)} chunks retournés")
for c in chunks[:2]:
    print(c["title"], "---", c["content"][:80])
```

### 6.3 Erreurs courantes

| Symptôme | Cause / Solution |
|---|---|
| Driver absent de la liste | `manifest.json` manquant ou JSON invalide — lancer `python tools/validate_manifest.py` |
| Erreur 403 à l'indexation | Tier de licence insuffisant — vérifier les droits `data_sources_api` / `data_sources_sql` |
| 0 chunks retournés | `content` vide ou `None` sur tous les éléments — ajouter un log dans `_fetch()` |
| `ModuleNotFoundError` | Dépendance Python absente — l'embarquer dans le driver ou la documenter comme prérequis |
| Paramètre vide dans `run()` | Clé absente des `params` du manifest — vérifier que `key` correspond exactement |
| Driver chargé mais plante | Tester en isolation d'abord avec `test_harness.py` pour voir la traceback complète |

---

## 7. Référence rapide

### Checklist driver

- [ ] Dossier `plugins/driver_xxx/` créé — nom correspond au `"id"` du `manifest.json`
- [ ] `manifest.json` valide (`id`, `name`, `type`, `entry`, `params`)
- [ ] `run(params, progress_callback)` retourne `list[dict]`
- [ ] Chaque dict contient `title`, `content`, `source`
- [ ] `progress_callback` appelé avec `scan` puis `loading`
- [ ] Script compilé en `.pyc` ou `.so` avant livraison
- [ ] `"entry"` du `manifest.json` mis à jour vers le fichier compilé
- [ ] Testé avec le fichier compilé (pas uniquement la source)
- [ ] Validé avec `python tools/validate_manifest.py`

### Outils SDK

| Outil | Usage |
|---|---|
| `tools/validate_manifest.py <driver_dir>` | Lint et validation du `manifest.json` |
| `tools/test_harness.py <driver_dir> --param k=v` | Exécuter et valider le driver localement |
| `tools/build_driver.py <driver_dir> --output dist/` | Compiler + packager en zip déployable |

### Types de drivers

| `type` | Usage typique | Tier minimum |
|---|---|:---:|
| `api` | API REST interne, flux JSON, webhooks | Pro |
| `script` | Parsing de fichiers, logique custom, systèmes propriétaires | Pro |
| `sql` | MySQL, PostgreSQL, Oracle, SQL Server | Business |
| `blob` | S3-compatible, Azure Blob, système de fichiers réseau | Business |

### Drivers certifiés disponibles

Des drivers prêts à déployer pour les systèmes courants sont disponibles sur le **[Kno Driver Store](https://kno.fdevelopment.eu/store)** :

| Driver | Type | Tier |
|---|---|:---:|
| REST API Connector | `api` | Pro |
| MySQL / MariaDB | `sql` | Business |
| PostgreSQL | `sql` | Business |
| SQL Server | `sql` | Business |
| Oracle Database | `sql` | Business |
| JSON Folder | `script` | *(gratuit)* |

> Pour le développement de drivers sur mesure, contactez **contact@fdevelopment.eu**

---

## Ressources

- 📦 Repo SDK : [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk)
- 🛒 Driver store : [kno.fdevelopment.eu/store](https://kno.fdevelopment.eu/store)
- 📖 Référence manifest : [docs/manifest-schema.md](manifest-schema.md)
- 🧪 Guide de test : [docs/testing.md](testing.md)
- 📧 Contact : contact@fdevelopment.eu

---

*Kno SDK v1.9 — © 2025 Fdevelopment LTD — Licence MIT (SDK uniquement)*  
*L'application Kno est un logiciel propriétaire — voir [kno.fdevelopment.eu](https://kno.fdevelopment.eu) pour la licence.*