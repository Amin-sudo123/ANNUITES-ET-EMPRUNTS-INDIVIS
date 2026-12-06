"""Interface PySide6 pour Annuités et Emprunts Indivis."""

from __future__ import annotations

from datetime import date
import sys
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from finance_engine import (
    AmortizationMode,
    AnnuityFlow,
    AnnuityProjectState,
    DayBasis,
    FinanceValidationError,
    GeneralLoanConfig,
    GraceMode,
    TimingType,
    annual_rate_from_n_days_rate,
    apply_duration_to_flows,
    apply_rate_to_flows,
    build_amortization_schedule,
    build_general_loan_schedule,
    evaluate_annuities,
    load_project_json,
    save_project_json,
)

RESULT_BOX_STYLE = """
QLabel {
    background-color: palette(base);
    color: palette(text);
    border: 1px solid palette(mid);
    border-radius: 6px;
    padding: 10px 14px;
}
"""

RESULT_ERROR_STYLE = """
QLabel {
    background-color: palette(base);
    color: #B91C1C;
    border: 1px solid #DC2626;
    border-radius: 6px;
    padding: 10px 14px;
    font-weight: 600;
}
"""


def _qdate_to_py_date(qdate: QDate) -> date:
    return date(qdate.year(), qdate.month(), qdate.day())


class FinanceWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Annuités & Emprunts Indivis")
        self.resize(1060, 720)
        self._updating_table = False
        self.state = AnnuityProjectState(
            global_annual_rate=0.05,
            inflation_rate=0.0,
            day_basis=360,
            horizon_years=3.0,
            flows=[
                AnnuityFlow("Flux 1", 1000.0, 1.0, "years", 360, "fin", None),
                AnnuityFlow("Flux 2", 1000.0, 2.0, "years", 360, "fin", None),
                AnnuityFlow("Flux 3", 1000.0, 3.0, "years", 360, "fin", None),
            ],
        )
        self._next_flow_number: int = len(self.state.flows) + 1
        self._build_ui()
        self._sync_state_to_annuity_ui()
        self._recalculate_annuities()
        self._on_loan_mode_changed(self.combo_loan_mode.currentIndex())

    def _show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    def _show_warning(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        # Barre supérieure : Choix du module + Sauvegarder / Charger
        top_grid = QGridLayout()
        top_grid.addWidget(QLabel("Module :"), 0, 0)
        self.combo_module = QComboBox()
        self.combo_module.addItems(["Annuités", "Emprunts indivis"])
        self.combo_module.currentIndexChanged.connect(self._on_module_changed)
        top_grid.addWidget(self.combo_module, 0, 1)

        self.btn_save = QPushButton("Enregistrer sous...")
        self.btn_save.clicked.connect(self._on_save)
        top_grid.addWidget(self.btn_save, 0, 2)

        self.btn_load = QPushButton("Charger un fichier...")
        self.btn_load.clicked.connect(self._on_load)
        top_grid.addWidget(self.btn_load, 0, 3)

        top_grid.setColumnStretch(4, 1)
        root_layout.addLayout(top_grid)

        # Stack principal : Page 0 = Annuités, Page 1 = Emprunts indivis
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_annuities_page())
        self.stack.addWidget(self._build_loans_page())
        root_layout.addWidget(self.stack, stretch=1)

    # ------------------------------------------
    # PAGE 1 : ANNUITÉS
    # ------------------------------------------
    def _build_annuities_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        # Grille paramètres globaux & taux réel (taux annuels par défaut)
        params_group = QGroupBox("Paramètres globaux (taux annuels) & Taux réel")
        grid = QGridLayout(params_group)

        grid.addWidget(QLabel("Taux annuel global (%) :"), 0, 0)
        self.spin_global_rate = QDoubleSpinBox()
        self.spin_global_rate.setRange(-99.0, 1000.0)
        self.spin_global_rate.setDecimals(4)
        self.spin_global_rate.valueChanged.connect(self._on_global_rate_changed)
        grid.addWidget(self.spin_global_rate, 0, 1)

        grid.addWidget(QLabel("Inflation annuelle (%) :"), 0, 2)
        self.spin_inflation = QDoubleSpinBox()
        self.spin_inflation.setRange(-99.0, 1000.0)
        self.spin_inflation.setDecimals(4)
        self.spin_inflation.setValue(0.0)
        self.spin_inflation.valueChanged.connect(self._recalculate_annuities)
        grid.addWidget(self.spin_inflation, 0, 3)

        grid.addWidget(QLabel("Base annuelle :"), 0, 4)
        self.combo_basis = QComboBox()
        self.combo_basis.addItems(["360 (Commerciale)", "365 (Civile)"])
        self.combo_basis.currentIndexChanged.connect(self._on_basis_changed)
        grid.addWidget(self.combo_basis, 0, 5)

        grid.addWidget(QLabel("Date d'évaluation Vn (années) :"), 1, 0)
        self.spin_horizon = QDoubleSpinBox()
        self.spin_horizon.setRange(0.0, 200.0)
        self.spin_horizon.setDecimals(4)
        self.spin_horizon.valueChanged.connect(self._recalculate_annuities)
        grid.addWidget(self.spin_horizon, 1, 1)

        grid.addWidget(QLabel("Timing :"), 1, 2)
        self.combo_timing = QComboBox()
        self.combo_timing.addItems(["Fin de période", "Début de période"])
        self.combo_timing.currentIndexChanged.connect(self._on_timing_changed)
        grid.addWidget(self.combo_timing, 1, 3)

        self.chk_overwrite_rate = QCheckBox("Appliquer le taux global aux lignes modifiées")
        self.chk_overwrite_rate.setChecked(True)
        grid.addWidget(self.chk_overwrite_rate, 1, 4, 1, 2)

        self.btn_apply_duration = QPushButton("Appliquer durée commune à toutes les lignes")
        self.btn_apply_duration.clicked.connect(self._on_apply_common_duration)
        grid.addWidget(self.btn_apply_duration, 2, 0, 1, 2)

        layout.addWidget(params_group)

        # Grille convertisseur : taux sur n jours -> taux annuel équivalent
        conv_group = QGroupBox("Conversion : Taux sur n jours -> Taux annuel équivalent")
        cgrid = QGridLayout(conv_group)
        cgrid.addWidget(QLabel("Taux sur n jours (%) :"), 0, 0)
        self.spin_ndays_rate = QDoubleSpinBox()
        self.spin_ndays_rate.setRange(-99.0, 1000.0)
        self.spin_ndays_rate.setDecimals(6)
        self.spin_ndays_rate.setValue(1.5)
        cgrid.addWidget(self.spin_ndays_rate, 0, 1)

        cgrid.addWidget(QLabel("Nombre de jours n :"), 0, 2)
        self.spin_ndays = QDoubleSpinBox()
        self.spin_ndays.setRange(1.0, 36500.0)
        self.spin_ndays.setDecimals(2)
        self.spin_ndays.setValue(90.0)
        cgrid.addWidget(self.spin_ndays, 0, 3)

        self.btn_convert_rate = QPushButton("Convertir et appliquer le taux annuel")
        self.btn_convert_rate.clicked.connect(self._on_convert_ndays_rate)
        cgrid.addWidget(self.btn_convert_rate, 0, 4)

        layout.addWidget(conv_group)

        # Boutons de gestion des lignes (mise à jour automatique à chaque modification)
        btn_row = QHBoxLayout()
        self.btn_add_flow = QPushButton("+ Ajouter une ligne")
        self.btn_add_flow.clicked.connect(self._on_add_flow)
        btn_row.addWidget(self.btn_add_flow)

        self.btn_remove_flow = QPushButton("- Supprimer la ligne sélectionnée")
        self.btn_remove_flow.clicked.connect(self._on_remove_flow)
        btn_row.addWidget(self.btn_remove_flow)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Tableau modifiable des flux (base & timing gérés globalement en haut)
        self.table_flows = QTableWidget(0, 5)
        headers = [
            "Libellé",
            "Montant",
            "Durée",
            "Unité (years/months/days)",
            "Taux ligne %",
        ]
        self.table_flows.setHorizontalHeaderLabels(headers)
        rate_header = self.table_flows.horizontalHeaderItem(4)
        if rate_header is not None:
            rate_header.setToolTip(
                "Taux annuel spécifique à la ligne en % ; laisser vide pour utiliser le taux annuel global."
            )
        self.table_flows.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_flows.itemChanged.connect(self._on_flow_cell_changed)
        layout.addWidget(self.table_flows, stretch=1)

        # Résultats
        res_group = QGroupBox("Résultats des annuités (mise à jour automatique)")
        res_layout = QVBoxLayout(res_group)
        self.lbl_annuity_result = QLabel("Résultats : —")
        self.lbl_annuity_result.setStyleSheet(RESULT_BOX_STYLE)
        self.lbl_annuity_result.setWordWrap(True)
        res_layout.addWidget(self.lbl_annuity_result)
        layout.addWidget(res_group)

        return page

    # ------------------------------------------
    # PAGE 2 : EMPRUNTS INDIVIS
    # ------------------------------------------
    
    def _build_loans_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        group = QGroupBox("Paramètres de l'emprunt indivis (taux par période)")
        grid = QGridLayout(group)

        grid.addWidget(QLabel("Capital emprunté C0 :"), 0, 0)
        self.spin_loan_capital = QDoubleSpinBox()
        self.spin_loan_capital.setRange(0.01, 1e12)
        self.spin_loan_capital.setDecimals(2)
        self.spin_loan_capital.setValue(100000.0)
        grid.addWidget(self.spin_loan_capital, 0, 1)

        grid.addWidget(QLabel("Taux de période (%) :"), 0, 2)
        self.spin_loan_rate = QDoubleSpinBox()
        self.spin_loan_rate.setRange(-99.0, 1000.0)
        self.spin_loan_rate.setDecimals(4)
        self.spin_loan_rate.setValue(6.0)
        grid.addWidget(self.spin_loan_rate, 0, 3)

        grid.addWidget(QLabel("Nombre de périodes n :"), 0, 4)
        self.spin_loan_periods = QSpinBox()
        self.spin_loan_periods.setRange(1, 1000)
        self.spin_loan_periods.setValue(5)
        grid.addWidget(self.spin_loan_periods, 0, 5)

        grid.addWidget(QLabel("Mode d'amortissement :"), 1, 0)
        self.combo_loan_mode = QComboBox()
        self.combo_loan_mode.addItems(
            [
                "Annuités constantes",
                "Amortissements constants",
                "In fine",
                "Cas général",
            ]
        )
        self.combo_loan_mode.currentIndexChanged.connect(self._on_loan_mode_changed)
        grid.addWidget(self.combo_loan_mode, 1, 1)

        grid.addWidget(QLabel("Inflation de période (%) :"), 1, 2)
        self.spin_loan_inflation = QDoubleSpinBox()
        self.spin_loan_inflation.setRange(-99.0, 1000.0)
        self.spin_loan_inflation.setDecimals(4)
        self.spin_loan_inflation.setValue(0.0)
        grid.addWidget(self.spin_loan_inflation, 1, 3)

        self.btn_calc_loan = QPushButton("Générer le tableau")
        self.btn_calc_loan.clicked.connect(self._recalculate_loan)
        grid.addWidget(self.btn_calc_loan, 1, 4, 1, 2)

        # Options spécifiques au "Cas général"
        grid.addWidget(QLabel("Différé (périodes) :"), 2, 0)
        self.spin_grace_periods = QSpinBox()
        self.spin_grace_periods.setRange(0, 999)
        self.spin_grace_periods.setValue(0)
        grid.addWidget(self.spin_grace_periods, 2, 1)

        grid.addWidget(QLabel("Type de différé :"), 2, 2)
        self.combo_grace_mode = QComboBox()
        self.combo_grace_mode.addItems(["Intérêts seuls", "Différé total"])
        grid.addWidget(self.combo_grace_mode, 2, 3)

        grid.addWidget(QLabel("Début & pas (jours) :"), 2, 4)
        date_row = QHBoxLayout()
        self.date_loan_start = QDateEdit()
        self.date_loan_start.setCalendarPopup(True)
        self.date_loan_start.setDisplayFormat("dd/MM/yyyy")
        self.date_loan_start.setDate(QDate.currentDate())
        date_row.addWidget(self.date_loan_start)

        self.spin_loan_period_days = QSpinBox()
        self.spin_loan_period_days.setRange(0, 3650)
        self.spin_loan_period_days.setValue(0)
        self.spin_loan_period_days.setToolTip("0 = pas de date calculée ; >0 = durée d'une période en jours")
        date_row.addWidget(self.spin_loan_period_days)
        grid.addLayout(date_row, 2, 5)

        layout.addWidget(group)

        self.table_schedule = QTableWidget(0, 8)
        self.table_schedule.setHorizontalHeaderLabels(
            [
                "Période",
                "Échéance",
                "Capital début",
                "Intérêt Ip",
                "Amortissement mp",
                "Annuité ap",
                "Dette amortie",
                "Capital restant dû",
            ]
        )
        self.table_schedule.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table_schedule, stretch=1)

        sum_group = QGroupBox("Synthèse de l'emprunt indivis")
        sum_layout = QVBoxLayout(sum_group)
        self.lbl_loan_summary = QLabel("Synthèse : —")
        self.lbl_loan_summary.setStyleSheet(RESULT_BOX_STYLE)
        self.lbl_loan_summary.setWordWrap(True)
        sum_layout.addWidget(self.lbl_loan_summary)
        layout.addWidget(sum_group)

        return page

    # ------------------------------------------
    # SYNCHRONISATION & ACTIONS ANNUITÉS
    # ------------------------------------------
    def _current_basis(self) -> DayBasis:
        return 360 if self.combo_basis.currentIndex() == 0 else 365

    def _current_timing(self) -> TimingType:
        return "fin" if self.combo_timing.currentIndex() == 0 else "debut"

    def _sync_state_to_annuity_ui(self) -> None:
        self._updating_table = True
        try:
            self.spin_global_rate.setValue(self.state.global_annual_rate * 100.0)
            self.spin_inflation.setValue(self.state.inflation_rate * 100.0)
            self.combo_basis.setCurrentIndex(0 if self.state.day_basis == 360 else 1)
            self.spin_horizon.setValue(self.state.horizon_years)

            first_timing = self.state.flows[0].timing if self.state.flows else "fin"
            self.combo_timing.setCurrentIndex(0 if first_timing == "fin" else 1)

            self.table_flows.setRowCount(len(self.state.flows))
            for r_idx, flow in enumerate(self.state.flows):
                self.table_flows.setItem(r_idx, 0, QTableWidgetItem(flow.label))
                self.table_flows.setItem(r_idx, 1, QTableWidgetItem(f"{flow.amount:.4f}"))
                self.table_flows.setItem(r_idx, 2, QTableWidgetItem(f"{flow.duration_value:.4f}"))
                self.table_flows.setItem(r_idx, 3, QTableWidgetItem(flow.duration_unit))
                rate_str = "" if flow.rate_override is None else f"{flow.rate_override * 100.0:.4f}"
                self.table_flows.setItem(r_idx, 4, QTableWidgetItem(rate_str))
        finally:
            self._updating_table = False

    def _on_global_rate_changed(self, pct_value: float) -> None:
        if self._updating_table:
            return
        self.state.global_annual_rate = pct_value / 100.0
        if self.chk_overwrite_rate.isChecked():
            try:
                apply_rate_to_flows(
                    self.state.flows,
                    self.state.global_annual_rate,
                    overwrite_overrides=True,
                )
                self._sync_state_to_annuity_ui()
            except FinanceValidationError as err:
                self._show_warning("Taux invalide", str(err))
                return
        self._recalculate_annuities()

    def _on_basis_changed(self, _index: int) -> None:
        if self._updating_table:
            return
        basis = self._current_basis()
        self.state.day_basis = basis
        for flow in self.state.flows:
            flow.day_basis = basis
        self._recalculate_annuities()

    def _on_timing_changed(self, _index: int) -> None:
        if self._updating_table:
            return
        timing = self._current_timing()
        for flow in self.state.flows:
            flow.timing = timing
        self._recalculate_annuities()

    def _on_apply_common_duration(self) -> None:
        if not self.state.flows:
            self._show_warning(
                "Aucune ligne",
                "Ajoutez au moins une ligne avant d'appliquer une durée commune.",
            )
            return
        first = self.state.flows[0]
        try:
            apply_duration_to_flows(
                self.state.flows,
                first.duration_value,
                first.duration_unit,
                self._current_basis(),
            )
            self._sync_state_to_annuity_ui()
            self._recalculate_annuities()
        except FinanceValidationError as err:
            self._show_warning("Validation", str(err))

    def _on_convert_ndays_rate(self) -> None:
        try:
            r_ndays = self.spin_ndays_rate.value() / 100.0
            days = self.spin_ndays.value()
            basis = self._current_basis()
            annual_dec = annual_rate_from_n_days_rate(r_ndays, days, basis)
            self.state.global_annual_rate = annual_dec
            if self.chk_overwrite_rate.isChecked():
                apply_rate_to_flows(self.state.flows, annual_dec, overwrite_overrides=True)
            self._sync_state_to_annuity_ui()
            self._recalculate_annuities()
        except FinanceValidationError as err:
            self._show_error("Erreur de conversion de taux", str(err))

    def _on_add_flow(self) -> None:
        flow_num = self._next_flow_number
        self._next_flow_number += 1

        if self.state.flows:
            last_flow = self.state.flows[-1]
            default_amt = last_flow.amount
            next_duration = last_flow.duration_value + 1.0
            default_unit = last_flow.duration_unit
        else:
            default_amt = 1000.0
            next_duration = 1.0
            default_unit = "years"

        self.state.flows.append(
            AnnuityFlow(
                label=f"Flux {flow_num}",
                amount=default_amt,
                duration_value=next_duration,
                duration_unit=default_unit,
                day_basis=self._current_basis(),
                timing=self._current_timing(),
                rate_override=None,
            )
        )
        self._sync_state_to_annuity_ui()
        self._recalculate_annuities()

    def _on_remove_flow(self) -> None:
        row = self.table_flows.currentRow()
        if row < 0 or row >= len(self.state.flows):
            self._show_warning("Sélection requise", "Sélectionnez une ligne à supprimer.")
            return
        self.state.flows.pop(row)
        self._sync_state_to_annuity_ui()
        self._recalculate_annuities()

    def _on_flow_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        r = item.row()
        c = item.column()
        if r < 0 or r >= len(self.state.flows):
            return
        flow = self.state.flows[r]
        text = item.text().strip()
        try:
            if c == 0:
                flow.label = text or f"Flux {r + 1}"
            elif c == 1:
                flow.amount = float(text.replace(",", "."))
            elif c == 2:
                val = float(text.replace(",", "."))
                if val < 0:
                    raise FinanceValidationError("La durée ne peut pas être négative.")
                flow.duration_value = val
            elif c == 3:
                unit = text.lower()
                if unit not in ("years", "months", "days"):
                    raise FinanceValidationError("L'unité doit être 'years', 'months' ou 'days'.")
                flow.duration_unit = unit  # type: ignore[assignment]
            elif c == 4:
                if text == "":
                    flow.rate_override = None
                else:
                    flow.rate_override = float(text.replace(",", ".")) / 100.0
            self._recalculate_annuities()
        except (ValueError, FinanceValidationError) as err:
            self._show_warning("Valeur invalide", str(err))
            self._sync_state_to_annuity_ui()

    def _recalculate_annuities(self) -> None:
        if self._updating_table:
            return
        basis = self._current_basis()
        timing = self._current_timing()
        self.state.global_annual_rate = self.spin_global_rate.value() / 100.0
        self.state.inflation_rate = self.spin_inflation.value() / 100.0
        self.state.day_basis = basis
        self.state.horizon_years = self.spin_horizon.value()
        for flow in self.state.flows:
            flow.day_basis = basis
            flow.timing = timing

        try:
            res = evaluate_annuities(self.state)
            horizon_t = self.state.horizon_years
            timing_label = self.combo_timing.currentText()
            self.lbl_annuity_result.setStyleSheet(RESULT_BOX_STYLE)
            self.lbl_annuity_result.setText(
                f"Mode de calcul : {res['method']}  ({timing_label}, base {basis})\n"
                f"Valeur actuelle V₀ (à t = 0) : {res['v0']:,.4f}    |    "
                f"Valeur acquise Vₙ (capitalisée à l'horizon T = {horizon_t:g} an(s)) : {res['vn']:,.4f}\n"
                f"Gain d'intérêts net (Vₙ − somme nominale) : {res['interest_gain']:,.4f}    |    "
                f"Taux réel annuel (Fisher) : {float(res['real_rate']) * 100.0:.4f}%"
            )
        except FinanceValidationError as err:
            self.lbl_annuity_result.setStyleSheet(RESULT_ERROR_STYLE)
            self.lbl_annuity_result.setText(f"Calcul suspendu : {err}")

    # ------------------------------------------
    # EMPRUNTS INDIVIS
    # ------------------------------------------
    def _is_general_loan_mode(self) -> bool:
        return self.combo_loan_mode.currentIndex() == 3

    def _selected_loan_mode(self) -> AmortizationMode:
        idx = self.combo_loan_mode.currentIndex()
        if idx == 0:
            return "annuites_constantes"
        if idx == 1:
            return "amortissements_constants"
        if idx == 2:
            return "in_fine"
        return "annuites_constantes"

    def _on_loan_mode_changed(self, index: int) -> None:
        is_general = index == 3
        self.spin_grace_periods.setEnabled(is_general)
        self.combo_grace_mode.setEnabled(is_general)
        self.date_loan_start.setEnabled(is_general)
        self.spin_loan_period_days.setEnabled(is_general)

    def _recalculate_loan(self) -> None:
        try:
            capital = self.spin_loan_capital.value()
            rate = self.spin_loan_rate.value() / 100.0
            periods = self.spin_loan_periods.value()
            inflation = self.spin_loan_inflation.value() / 100.0

            if self._is_general_loan_mode():
                grace_mode: GraceMode = (
                    "total_deferral" if self.combo_grace_mode.currentIndex() == 1 else "interest_only"
                )
                period_days = self.spin_loan_period_days.value()
                cfg = GeneralLoanConfig(
                    capital=capital,
                    periods=periods,
                    default_rate=rate,
                    mode="annuites_constantes",
                    grace_periods=self.spin_grace_periods.value(),
                    default_grace_mode=grace_mode,
                    inflation_rate=inflation,
                    start_date=_qdate_to_py_date(self.date_loan_start.date()),
                    period_days=period_days if period_days > 0 else None,
                )
                out = build_general_loan_schedule(cfg)
                mode_label = f"Cas général ({grace_mode}, différé={self.spin_grace_periods.value()})"
            else:
                mode = self._selected_loan_mode()
                out = build_amortization_schedule(
                    capital=capital,
                    rate=rate,
                    periods=periods,
                    mode=mode,
                    inflation_rate=inflation,
                )
                mode_label = self.combo_loan_mode.currentText()

            sched = out["result"]
            due_dates = out.get("due_dates", [])
            real_rate_pct = float(out["real_rate"]) * 100.0

            self.table_schedule.setRowCount(len(sched.rows))
            for idx, row in enumerate(sched.rows):
                due_str = "—"
                if isinstance(due_dates, list) and idx < len(due_dates) and due_dates[idx] is not None:
                    due_str = due_dates[idx].strftime("%d/%m/%Y")

                vals = [
                    str(row.period),
                    due_str,
                    f"{row.beginning_capital:,.2f}",
                    f"{row.interest:,.2f}",
                    f"{row.amortization:,.2f}",
                    f"{row.annuity:,.2f}",
                    f"{row.amortized_debt:,.2f}",
                    f"{row.remaining_capital:,.2f}",
                ]
                for col, v in enumerate(vals):
                    item = QTableWidgetItem(v)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table_schedule.setItem(idx, col, item)

            final_rem = sched.rows[-1].remaining_capital if sched.rows else 0.0
            self.lbl_loan_summary.setStyleSheet(RESULT_BOX_STYLE)
            self.lbl_loan_summary.setText(
                f"Mode : {mode_label}\n"
                f"Total intérêts : {sched.total_interest:,.2f}    |    "
                f"Total amortissements : {sched.total_amortization:,.2f}    |    "
                f"Total annuités : {sched.total_annuity:,.2f}\n"
                f"Taux réel par période : {real_rate_pct:.4f}%    |    "
                f"Capital restant final : {final_rem:,.2f}"
            )
        except FinanceValidationError as err:
            self.lbl_loan_summary.setStyleSheet(RESULT_ERROR_STYLE)
            self.lbl_loan_summary.setText(f"Erreur de calcul : {err}")
            self._show_error("Erreur de calcul d'emprunt", str(err))

    # ------------------------------------------
    # MODULE SWITCH & SAVE / LOAD
    # ------------------------------------------
    def _on_module_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index == 0:
            self._recalculate_annuities()
        else:
            self._recalculate_loan()

    def _on_save(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le projet",
            "projet_finance.json",
            "Fichiers JSON (*.json);;Tous les fichiers (*)",
        )
        if not path_str:
            return
        try:
            self._recalculate_annuities()
            payload = {
                "active_module": "annuities" if self.combo_module.currentIndex() == 0 else "loans",
                "annuities": self.state.to_dict(),
                "loan": {
                    "capital": self.spin_loan_capital.value(),
                    "rate_pct": self.spin_loan_rate.value(),
                    "periods": self.spin_loan_periods.value(),
                    "mode_index": self.combo_loan_mode.currentIndex(),
                    "mode": self._selected_loan_mode(),
                    "inflation_pct": self.spin_loan_inflation.value(),
                    "grace_periods": self.spin_grace_periods.value(),
                    "grace_mode_index": self.combo_grace_mode.currentIndex(),
                    "start_date": self.date_loan_start.date().toString("yyyy-MM-dd"),
                    "period_days": self.spin_loan_period_days.value(),
                },
            }
            save_project_json(payload, path_str)
            QMessageBox.information(
                self,
                "Enregistrement réussi",
                f"Projet enregistré dans :\n{path_str}",
            )
        except FinanceValidationError as err:
            self._show_error("Erreur d'enregistrement", str(err))

    def _on_load(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Charger un projet",
            "",
            "Fichiers JSON (*.json);;Tous les fichiers (*)",
        )
        if not path_str:
            return
        try:
            data = load_project_json(path_str)
            if "annuities" in data:
                self.state = AnnuityProjectState.from_dict(data["annuities"])
                max_flux_num = len(self.state.flows)
                for flow in self.state.flows:
                    parts = flow.label.strip().split()
                    if len(parts) == 2 and parts[0].lower() == "flux" and parts[1].isdigit():
                        max_flux_num = max(max_flux_num, int(parts[1]))
                self._next_flow_number = max_flux_num + 1
                self._sync_state_to_annuity_ui()
                self._recalculate_annuities()
            if "loan" in data and isinstance(data["loan"], dict):
                loan = data["loan"]
                self.spin_loan_capital.setValue(float(loan.get("capital", 100000.0)))
                self.spin_loan_rate.setValue(float(loan.get("rate_pct", 6.0)))
                self.spin_loan_periods.setValue(int(loan.get("periods", 5)))
                self.spin_loan_inflation.setValue(float(loan.get("inflation_pct", 0.0)))
                self.spin_grace_periods.setValue(int(loan.get("grace_periods", 0)))
                self.combo_grace_mode.setCurrentIndex(int(loan.get("grace_mode_index", 0)))
                self.spin_loan_period_days.setValue(int(loan.get("period_days", 0)))

                start_iso = str(loan.get("start_date", ""))
                if start_iso:
                    parsed_qdate = QDate.fromString(start_iso, "yyyy-MM-dd")
                    if parsed_qdate.isValid():
                        self.date_loan_start.setDate(parsed_qdate)

                if "mode_index" in loan:
                    mode_idx = int(loan["mode_index"])
                else:
                    mode_map = {
                        "annuites_constantes": 0,
                        "amortissements_constants": 1,
                        "in_fine": 2,
                        "general": 3,
                    }
                    mode_idx = mode_map.get(str(loan.get("mode", "")), 0)
                self.combo_loan_mode.setCurrentIndex(max(0, min(3, mode_idx)))
                self._on_loan_mode_changed(self.combo_loan_mode.currentIndex())
                self._recalculate_loan()

            if data.get("active_module") == "loans":
                self.combo_module.setCurrentIndex(1)
            else:
                self.combo_module.setCurrentIndex(0)

            QMessageBox.information(self, "Chargement réussi", "Projet chargé avec succès.")
        except FinanceValidationError as err:
            self._show_error("Erreur de chargement", str(err))


def main() -> int:
    app = QApplication(sys.argv)
    window = FinanceWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())