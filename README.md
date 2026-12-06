ANNUITES & EMPRUNTS INDIVIS (PySide6)
Guide d'utilisation à l'intention du professeur

============================================================
1. DEMARRAGE RAPIDE
============================================================

Option A : Executable standalone (Windows)
1. Ouvrir le dossier contenant AnnuitesEmprunts.exe.
2. Double-cliquer sur AnnuitesEmprunts.exe (aucune installation Python n'est requise).

Option B : Execution depuis les sources Python
1. Installer PySide6 si necessaire :
   pip install PySide6
2. Lancer l'application depuis la racine du projet :
   python app.py
3. (Optionnel) Lancer les tests unitaires :
   python -m unittest discover -s validation -v

============================================================
2. ORGANISATION DU PROJET
============================================================

- app.py                  : Interface graphique PySide6 (deux modules, mise a jour en temps reel, sauvegarde/chargement JSON).
- finance_engine.py       : Moteur de calcul financier et validation des donnees (sans dependance a Qt).
- validation/test_finance.py : Suite de tests unitaires du moteur financier.

============================================================
3. BARRE SUPERIEURE (COMMUNE AUX DEUX MODULES)
============================================================

- Module : permet de passer de "Annuites" a "Emprunts indivis".
- Enregistrer sous... : sauvegarde l'etat du projet (module actif, parametres et flux des annuites, parametres d'emprunt) dans un fichier .json.
- Charger un fichier... : recharge un projet .json precedemment enregistre.

============================================================
4. MODULE 1 : ANNUITES
============================================================

Ce module calcule :
- La valeur actuelle V0 (a t = 0)
- La valeur acquise Vn (capitalisee a la date d'evaluation T)
- Le gain d'interets net (Vn - somme nominale des flux)
- Le taux reel selon l'equation de Fisher : (1 + r_reel) = (1 + r_nom) / (1 + inflation)

Parametres globaux et options :
- Taux annuel global (%) : taux nominal annuel par defaut.
- Inflation annuelle (%) : taux d'inflation utilise pour le calcul du taux reel.
- Base annuelle : 360 (Commerciale) ou 365 (Civile).
- Date d'evaluation Vn (annees) : horizon T auquel est calculee la valeur acquise Vn.
- Timing : "Fin de periode" (terme echu) ou "Debut de periode" (terme a echoir).
- Appliquer le taux global aux lignes modifiees : si coche, la modification du taux global met a jour les taux des lignes.
- Appliquer duree commune a toutes les lignes : applique la duree et l'unite de la premiere ligne a toutes les lignes.

Conversion : Taux sur n jours -> Taux annuel equivalent :
- Renseigner "Taux sur n jours (%)" et "Nombre de jours n", puis cliquer sur "Convertir et appliquer le taux annuel".
- Formule : r_annuel = (1 + r_n_jours) ** (base / n) - 1.

Gestion des flux dans le tableau :
- + Ajouter une ligne : ajoute un flux avec numero et duree incrementes automatiquement.
- - Supprimer la ligne selectionnee : supprime la ligne selectionnee et met a jour les resultats.
- Colonnes modifiables :
  * Libelle : nom du flux
  * Montant : valeur nominale du flux
  * Duree : duree (>= 0)
  * Unite (years/months/days) : "years", "months" ou "days"
  * Taux ligne % : taux annuel specifique a la ligne (laisser vide pour utiliser le taux annuel global)

Note : Si les flux forment une suite constante reguliere de n periodes annuelles a taux unique et que T = n, le moteur utilise les formules fermees optimisees ; sinon, il evalue chaque flux individuellement.

============================================================
5. MODULE 2 : EMPRUNTS INDIVIS
============================================================

Ce module genere le tableau d'amortissement (Periode, Echeance, Capital debut, Interet Ip, Amortissement mp, Annuite ap, Dette amortie, Capital restant du) ainsi qu'une synthese.

Parametres :
- Capital emprunte C0 (> 0)
- Taux de periode (%)
- Nombre de periodes n (>= 1)
- Inflation de periode (%) : utilisee pour calculer le taux reel par periode.
- Mode d'amortissement :
  1. Annuites constantes : annuite constante sur la phase d'amortissement.
  2. Amortissements constants : amortissement du capital constant par periode.
  3. In fine : interets periodiques et remboursement du capital en totalite a la derniere periode.
  4. Cas general : active les options suivantes :
     * Differe (periodes) : nombre de periodes initiales de differe (0 <= differe < n).
     * Type de differe :
       - Interets seuls (differe partiel) : les interets sont payes (ap = Ip), l'amortissement est nul (mp = 0) et le capital restant du reste inchange.
       - Differe total : aucun versement n'est effectue pendant la periode (ap = 0, mp = 0) et les interets sont capitalises dans le capital restant du.
     * Debut & pas (jours) : date de debut et duree d'une periode en jours (> 0 pour afficher les dates d'echeance).

Cliquer sur "Generer le tableau" pour calculer et afficher le tableau et la synthese.
