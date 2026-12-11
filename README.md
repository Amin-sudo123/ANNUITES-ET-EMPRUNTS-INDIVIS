# Financial Calculator Desktop App (PySide6)
Application desktop en Python (PySide6) pour l'évaluation d'annuités à taux variables et la génération de tableaux d'amortissement d'emprunts indivis, avec sauvegarde et chargement complet au format JSON.
## Fonctionnalités
* **Annuités (`annuitie`)** :
  * Gestion des flux financiers (`amount`, `date`) et des changements de taux (`rate`, `date`) avec taux global et base annuelle.
  * Calcul de la valeur actuelle / résultante et du gain net.
* **Emprunt indivis (`emprunt_indivis`)** :
  * Modes d'amortissement : annuité constante (`m=0`), amortissement constant (`m=1`), in fine (`m=2`), et cas général / libre (`m=3`) avec saisie manuelle des amortissements.
  * Gestion des périodes de différé (`differe`, `periode_differe`, `type_differe`) et validation via exceptions `ValueError`.
* **Persistance JSON** :
  * Sauvegarde et chargement de l'état complet du projet (annuités, emprunt, flux, taux et tableaux) via `.json`.

## Structure du projet

```text
.
├── engine.py     # Logique métier : annuitie, emprunt_indivis et sérialisation JSON
├── interface.py  # Interface PySide6, synchronisation UI <-> moteur et boîtes de dialogue
├── ui.ui         # Interface conçue dans Qt Designer
└── README.md
```

## Installation et exécution

```bash
pip install PySide6
python interface.py
```

### Compilation en exécutable standalone (optionnel)

```bash
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed --name "FinanceApp" --add-data "ui.ui;." interface.py
```