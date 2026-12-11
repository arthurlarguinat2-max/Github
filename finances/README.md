# Mes Finances 💶✍️

App iPad et iPhone (SwiftUI) pour gérer ses finances. Elle se contrôle aussi à l'**Apple Pencil**.

- **Journal** : dépenses et revenus du mois, regroupés par jour. Le bouton **✍️ Écrire**
  ouvre la saisie au crayon : écris « Boulangerie 4,20 » ou « + Salaire 1850 », et l'app
  lit le montant, la note et devine la catégorie.
- **Budgets** : une limite mensuelle par catégorie, une barre de progression et un repère
  « où je devrais en être aujourd'hui ».
- **Bilan** : revenus, dépenses, solde, taux d'épargne, répartition en anneau,
  6 derniers mois et évolution du solde.
- **Réglages** : catégories (emoji, couleur, budget) et export CSV pour Excel ou Numbers.

Tout reste sur l'appareil (SwiftData), sans compte ni connexion. L'écriture est
reconnue sur l'appareil (Vision), hors ligne. Il faut iPadOS / iOS 17 ou plus.

## Installer sur l'iPad (gratuit, avec SideStore)

SideStore doit déjà être installé (voir [INSTALL_SIDESTORE.md](../INSTALL_SIDESTORE.md),
partie A). Un compte Apple gratuit permet **3 apps**, SideStore compris.

1. SideStore → **Sources** → **+** → colle :
   ```
   https://github.com/arthurlarguinat2-max/Github/releases/download/finances/source.json
   ```
2. **Browse** → **Mes Finances** → **Get** (LocalDevVPN connecté, en Wi‑Fi).
3. Pour les mises à jour : **My Apps** → **Mes Finances** → **Update**. Tes données sont conservées.

Si la source ne marche pas : télécharge `MesFinances.ipa` depuis la dernière release
`finances-build-…` puis SideStore → **My Apps** → **+**.

## Fabrication

`.github/workflows/finances-ios.yml` compile l'app sur un Mac de GitHub Actions
(XcodeGen + xcodebuild, sans signature), puis publie l'IPA et la source SideStore.
Il se lance à chaque modification du dossier `finances/`.

```
finances/
  project.yml        Projet Xcode (XcodeGen)
  Sources/           Code SwiftUI
    Models.swift       Données (SwiftData) et catégories par défaut
    Money.swift        Montants en euros, lecture de l'écriture, devinette de catégorie
    Ink.swift          Zone d'écriture PencilKit et reconnaissance Vision
    *View.swift        Écrans
  Resources/         Icône et couleurs
  ci/                Scripts de build et de publication
```
