"""Tests de validation du moteur financier (sans dépendance à Qt)."""

from __future__ import annotations

from datetime import date
import unittest

from finance_engine import (
    AnnuityFlow,
    AnnuityProjectState,
    FinanceValidationError,
    GeneralLoanConfig,
    LoanPeriodOverride,
    annual_rate_from_n_days_rate,
    apply_duration_to_flows,
    apply_rate_to_flows,
    build_amortization_schedule,
    build_general_loan_schedule,
    compute_real_rate,
    evaluate_annuities,
    value_annuities_at_time,
)


class TestFinanceEngine(unittest.TestCase):
    def test_rate_conversions_and_real_rate(self) -> None:
        # 90 jours à 1.5% sur base 360 -> (1.015) ** (360 / 90) - 1
        r_360 = annual_rate_from_n_days_rate(0.015, days=90, day_basis=360)
        self.assertAlmostEqual(r_360, (1.015 ** 4.0) - 1.0, places=10)

        # Même taux sur base civile 365
        r_365 = annual_rate_from_n_days_rate(0.015, days=90, day_basis=365)
        self.assertAlmostEqual(r_365, (1.015 ** (365.0 / 90.0)) - 1.0, places=10)

        # Équation de Fisher : (1 + r_nom) / (1 + pi) - 1
        real = compute_real_rate(0.08, 0.03)
        self.assertAlmostEqual(real, (1.08 / 1.03) - 1.0, places=10)

    def test_annuity_general_matches_closed_form_when_uniform(self) -> None:
        a = 1000.0
        i = 0.05
        n = 4

        state = AnnuityProjectState(
            global_annual_rate=i,
            inflation_rate=0.02,
            day_basis=365,
            horizon_years=float(n),
            flows=[
                AnnuityFlow(f"F{k}", a, float(k), "years", 365, "fin", None)
                for k in range(1, n + 1)
            ],
        )
        res = evaluate_annuities(state)
        self.assertEqual(res["method"], "Optimisé (formules fermées)")

        expected_v0 = a * ((1.0 - ((1.0 + i) ** (-n))) / i)
        expected_vn = a * ((((1.0 + i) ** n) - 1.0) / i)
        self.assertAlmostEqual(float(res["v0"]), expected_v0, places=8)
        self.assertAlmostEqual(float(res["vn"]), expected_vn, places=8)

        # Modification d'une ligne -> bascule automatiquement vers le mode général
        state.flows[1].amount = 1500.0
        res_var = evaluate_annuities(state)
        self.assertEqual(res_var["method"], "Général (flux par flux)")

    def test_fractional_years_and_target_time_evaluation(self) -> None:
        state = AnnuityProjectState(
            global_annual_rate=0.06,
            inflation_rate=0.0,
            day_basis=365,
            horizon_years=2.5,
            flows=[
                AnnuityFlow("Semestre 1", 500.0, 0.5, "years", 365, "fin", None),
                AnnuityFlow("90 jours", 750.0, 90.0, "days", 365, "fin", None),
            ],
        )
        v_at_1_5 = value_annuities_at_time(state, target_years=1.5)
        expected = (
            500.0 * ((1.06) ** (1.5 - 0.5))
            + 750.0 * ((1.06) ** (1.5 - (90.0 / 365.0)))
        )
        self.assertAlmostEqual(v_at_1_5, expected, places=8)

        # Mise à jour groupée de taux et de durée
        apply_rate_to_flows(state.flows, 0.04)
        apply_duration_to_flows(state.flows, 1.25, "years", 365)
        for f in state.flows:
            self.assertAlmostEqual(f.rate_override or 0.0, 0.04)
            self.assertAlmostEqual(f.duration_in_years(), 1.25)

    def test_standard_and_in_fine_loans(self) -> None:
        # In fine : capital remboursé en totalité à la dernière période
        out_fine = build_amortization_schedule(
            capital=50000.0,
            rate=0.05,
            periods=4,
            mode="in_fine",
            inflation_rate=0.02,
        )
        sched = out_fine["result"]
        self.assertEqual(len(sched.rows), 4)
        for row in sched.rows[:-1]:
            self.assertAlmostEqual(row.amortization, 0.0, places=8)
            self.assertAlmostEqual(row.interest, 2500.0, places=8)
            self.assertAlmostEqual(row.remaining_capital, 50000.0, places=8)

        last_row = sched.rows[-1]
        self.assertAlmostEqual(last_row.amortization, 50000.0, places=8)
        self.assertAlmostEqual(last_row.annuity, 52500.0, places=8)
        self.assertAlmostEqual(last_row.remaining_capital, 0.0, places=8)

        # Annuités constantes
        out_const = build_amortization_schedule(10000.0, 0.05, 3, "annuites_constantes")
        self.assertAlmostEqual(out_const["result"].rows[-1].remaining_capital, 0.0, places=8)

    def test_general_loan_grace_periods_and_overrides(self) -> None:
        # Différé partiel (2 périodes d'intérêts seuls) puis amortissements constants sur 3 périodes
        cfg_partial = GeneralLoanConfig(
            capital=30000.0,
            periods=5,
            default_rate=0.04,
            mode="amortissements_constants",
            grace_periods=2,
            default_grace_mode="interest_only",
            start_date=date(2026, 1, 1),
            period_days=365,
        )
        res_partial = build_general_loan_schedule(cfg_partial)
        rows_p = res_partial["result"].rows
        self.assertAlmostEqual(rows_p[0].annuity, 1200.0, places=8)
        self.assertAlmostEqual(rows_p[1].annuity, 1200.0, places=8)
        self.assertAlmostEqual(rows_p[2].amortization, 10000.0, places=8)
        self.assertAlmostEqual(rows_p[-1].remaining_capital, 0.0, places=8)
        self.assertEqual(res_partial["due_dates"][0], date(2027, 1, 1))

        # Différé total (1 période de capitalisation des intérêts) + taux modifié période 3
        cfg_total = GeneralLoanConfig(
            capital=20000.0,
            periods=3,
            default_rate=0.05,
            mode="in_fine",
            grace_periods=1,
            default_grace_mode="total_deferral",
            overrides={3: LoanPeriodOverride(period=3, rate_override=0.06)},
        )
        res_total = build_general_loan_schedule(cfg_total)
        rows_t = res_total["result"].rows
        self.assertAlmostEqual(rows_t[0].annuity, 0.0, places=8)
        self.assertAlmostEqual(rows_t[0].remaining_capital, 21000.0, places=8)
        self.assertAlmostEqual(rows_t[-1].remaining_capital, 0.0, places=8)

    def test_validation_errors(self) -> None:
        with self.assertRaises(FinanceValidationError):
            annual_rate_from_n_days_rate(0.01, days=0, day_basis=365)

        with self.assertRaises(FinanceValidationError):
            build_amortization_schedule(capital=0.0, rate=0.05, periods=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)