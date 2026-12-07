# Règles GitHub du dépôt

Réglages à faire par l'administrateur. Ils appliquent la décision
[0002](decisions/0002-branche-dev-et-validations.md).

## 1. Organisation et équipes
Les équipes GitHub n'existent que dans une **organisation**.

1. github.com → « + » en haut à droite → **New organization**.
2. Dans l'organisation : **Teams → New team**, trois équipes :
   `equipe-web`, `equipe-data`, `equipe-ia`. Y ajouter les personnes (une fois qu'elles ont accepté
   l'invitation dans l'organisation).
3. Transférer le dépôt dans l'organisation : dépôt → **Settings → General → Danger Zone → Transfer**.
   Les anciens liens sont redirigés.
4. Donner aux trois équipes l'accès **Write** au dépôt : **Settings → Collaborators and teams**.
5. Dans `.github/CODEOWNERS`, remplacer les propriétaires par `@<organisation>/equipe-…` (gardés en
   commentaire dans le fichier).

## 2. Dépôt public
Le dépôt est **public** : c'est ce qui permet d'avoir les règles de protection avec l'offre gratuite
(sur un dépôt privé, elles demandent une offre payante).

Dépôt → **Settings → General → Danger Zone → Change repository visibility → Public**.

Tout le monde peut alors lire le code et tout l'historique. Ne jamais commiter :
- de secret (`.env`, clé, mot de passe) ;
- de livre, de texte extrait, d'audio ni de poids de modèle (droits d'auteur, taille) ;
- de donnée personnelle (adhérents des bibliothèques, adresses…).

Sans licence, le code reste « tous droits réservés » : on peut le lire mais pas le réutiliser.

## 3. Règles des branches
Dépôt → **Settings → Rules → Rulesets → New branch ruleset**. Deux règles :

### Règle « dev »
- Enforcement status : **Active**
- Bypass list : **Repository admin** (l'administrateur peut passer outre en cas de besoin)
- Target branches : `dev`
- Cocher :
  - **Restrict deletions**
  - **Block force pushes**
  - **Require a pull request before merging**
    - Required approvals : **1**
    - **Dismiss stale pull request approvals when new commits are pushed**
    - **Require review from Code Owners**
    - **Require approval of the most recent reviewable push**
  - **Require status checks to pass**
    - **Require branches to be up to date before merging**
    - Add checks → **Résultat du CI** (il n'apparaît qu'après un premier passage du CI)

### Règle « main »
- Enforcement status : **Active**
- Bypass list : **Repository admin**
- Target branches : `main` (ou « Include default branch »)
- Cocher :
  - **Restrict deletions**
  - **Block force pushes**
  - **Require a pull request before merging**
    - Required approvals : **2**
    - **Dismiss stale pull request approvals when new commits are pushed**
    - **Require approval of the most recent reviewable push**
  - **Require status checks to pass**
    - **Require branches to be up to date before merging**
    - Add checks → **Résultat du CI** (il n'apparaît qu'après un premier passage du CI)

## 4. Réglages généraux conseillés
**Settings → General → Pull Requests** :
- laisser **Automatically delete head branches** **décoché** : sinon GitHub efface `dev` après chaque PR de
  `dev` vers `main` (la règle « Restrict deletions » ne l'empêche pas quand un admin fusionne).
  Les branches de tâche se suppriment à la main, avec le bouton **Delete branch** de la PR fusionnée ;
- ne garder que **Allow merge commits** (décocher squash et rebase) : une fusion « Squash » de `dev`
  vers `main` donnerait deux historiques différents.

**Settings → Security and quality → Advanced Security** :
- **Dependency graph**, **Dependabot alerts** et **Malware alerts** : activés ;
- **Secret Protection** et **Push protection** : activés (gratuits pour un dépôt public : bloquent un
  push contenant une clé connue) ;
- **Dependabot security updates** et **Grouped security updates** : désactivés pour l'instant. Ils
  ouvrent des PR depuis des branches `dependabot/…` vers `main`, que le CI refuse ; à revoir quand il y
  aura du code.
