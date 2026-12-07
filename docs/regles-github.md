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

> Les règles de protection d'un dépôt **privé** demandent une offre payante (GitHub Team pour une
> organisation). Avec l'offre gratuite, elles ne fonctionnent que sur un dépôt public.

## 2. Règles des branches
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

## 3. Réglages généraux conseillés
**Settings → General → Pull Requests** :
- cocher **Automatically delete head branches** (les branches courtes disparaissent après fusion).

**Settings → Code security** :
- activer **Secret scanning** et **Push protection** si l'offre le permet (bloque un push contenant une clé) ;
- activer **Dependabot alerts**.
