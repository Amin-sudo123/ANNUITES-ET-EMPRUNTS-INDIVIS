"""
Moteur financier : Annuités (générales -> optimisées si régulières)
et Emprunts Indivis (annuités constantes, amortissements constants, in fine,
et cas général avec différé / dates / personnalisations).
Sans dépendance à Qt.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
import json
from pathlib import Path
from typing import Literal

DayBasis = Literal[360, 365]
DurationUnit = Literal["years", "months", "days"]
TimingType = Literal["fin", "debut"]
AmortizationMode = Literal["annuites_constantes", "amortissements_constants", "in_fine"]
GraceMode = Literal["none", "interest_only", "total_deferral"]


class FinanceValidationError(ValueError):
    """Erreur métier propre affichée à l'utilisateur dans l'interface."""


def validate_basis(day_basis: int) -> DayBasis:
    if day_basis not in (360, 365):
        raise FinanceValidationError("La base annuelle doit être 360 ou 365.")
    return day_basis  # type: ignore[return-value]


def annual_rate_from_n_days_rate(n_days_rate: float, days: float, day_basis: DayBasis = 360) -> float:
    """yearly_rate = (1 + n_days_rate) ** (day_basis / days) - 1."""
    validate_basis(day_basis)
    if days <= 0:
        raise FinanceValidationError("Le nombre de jours n doit être strictement positif.")
    if n_days_rate <= -1.0:
        raise FinanceValidationError("Le taux sur n jours doit être supérieur à -100%.")
    return ((1.0 + n_days_rate) ** (float(day_basis) / float(days))) - 1.0


def compute_real_rate(nominal_rate: float, inflation_rate: float) -> float:
    """Équation : (1 + r_reel) = (1 + r_nom) / (1 + inflation)."""
    if nominal_rate <= -1.0:
        raise FinanceValidationError("Le taux nominal doit être supérieur à -100%.")
    if inflation_rate <= -1.0:
        raise FinanceValidationError("Le taux d'inflation doit être supérieur à -100%.")
    return ((1.0 + nominal_rate) / (1.0 + inflation_rate)) - 1.0


@dataclass
class AnnuityFlow:
    label: str = "Flux"
    amount: float = 0.0
    duration_value: float = 1.0
    duration_unit: DurationUnit = "years"
    day_basis: DayBasis = 360
    timing: TimingType = "fin"
    rate_override: float | None = None  # Décimal annuel si défini, sinon taux global

    def duration_in_years(self) -> float:
        if self.duration_value < 0:
            raise FinanceValidationError(f"La durée de '{self.label}' ne peut pas être négative.")
        if self.duration_unit == "years":
            return float(self.duration_value)
        if self.duration_unit == "months":
            return float(self.duration_value) / 12.0
        return float(self.duration_value) / float(self.day_basis)


@dataclass
class AnnuityProjectState:
    global_annual_rate: float = 0.05
    inflation_rate: float = 0.0
    day_basis: DayBasis = 360
    horizon_years: float = 1.0
    flows: list[AnnuityFlow] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "module": "annuities",
            "global_annual_rate": self.global_annual_rate,
            "inflation_rate": self.inflation_rate,
            "day_basis": self.day_basis,
            "horizon_years": self.horizon_years,
            "flows": [asdict(f) for f in self.flows],
        }

    @classmethod
    def from_dict(cls, data: dict) -> AnnuityProjectState:
        if not isinstance(data, dict) or "flows" not in data:
            raise FinanceValidationError("Fichier JSON invalide : clé 'flows' manquante.")
        try:
            g_basis = int(data.get("day_basis", 360))
            if g_basis not in (360, 365):
                raise FinanceValidationError(f"Base annuelle globale invalide : {g_basis}")

            flows: list[AnnuityFlow] = []
            for idx, item in enumerate(data["flows"]):
                unit = item.get("duration_unit", "years")
                if unit not in ("years", "months", "days"):
                    raise FinanceValidationError(f"Unité de durée invalide ligne {idx + 1} : {unit}")
                basis = int(item.get("day_basis", g_basis))
                if basis not in (360, 365):
                    raise FinanceValidationError(f"Base annuelle invalide ligne {idx + 1} : {basis}")
                timing = item.get("timing", "fin")
                if timing not in ("fin", "debut"):
                    raise FinanceValidationError(f"Timing invalide ligne {idx + 1} : {timing}")
                override_raw = item.get("rate_override")
                flows.append(
                    AnnuityFlow(
                        label=str(item.get("label", f"Flux {idx + 1}")),
                        amount=float(item["amount"]),
                        duration_value=float(item["duration_value"]),
                        duration_unit=unit,
                        day_basis=basis,
                        timing=timing,
                        rate_override=(None if override_raw is None else float(override_raw)),
                    )
                )

            return cls(
                global_annual_rate=float(data.get("global_annual_rate", 0.0)),
                inflation_rate=float(data.get("inflation_rate", 0.0)),
                day_basis=g_basis,
                horizon_years=float(data.get("horizon_years", 1.0)),
                flows=flows,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise FinanceValidationError(f"Données de projet corrompues : {exc}") from exc


def apply_rate_to_flows(
    flows: list[AnnuityFlow],
    annual_rate: float,
    overwrite_overrides: bool = True,
) -> None:
    if annual_rate <= -1.0:
        raise FinanceValidationError("Le taux annuel doit être supérieur à -100%.")
    for flow in flows:
        if overwrite_overrides or flow.rate_override is None:
            flow.rate_override = annual_rate


def apply_duration_to_flows(
    flows: list[AnnuityFlow],
    duration_value: float,
    duration_unit: DurationUnit,
    day_basis: DayBasis,
) -> None:
    if duration_value < 0:
        raise FinanceValidationError("La durée ne peut pas être négative.")
    validate_basis(day_basis)
    for flow in flows:
        flow.duration_value = duration_value
        flow.duration_unit = duration_unit
        flow.day_basis = day_basis


def _detect_uniform_schedule(state: AnnuityProjectState) -> tuple[bool, float, float, int, TimingType]:
    """
    Vérifie si les flux forment une suite constante régulière de n périodes annuelles
    (durées 1..n en années, montants égaux, taux identique, même timing) pour activer
    les formules fermées optimisées.
    """
    n = len(state.flows)
    if n < 2:
        return (False, 0.0, 0.0, n, "fin")

    first = state.flows[0]
    for idx, flow in enumerate(state.flows, start=1):
        rate_i = state.global_annual_rate if flow.rate_override is None else flow.rate_override
        if abs(rate_i - state.global_annual_rate) > 1e-12:
            return (False, 0.0, 0.0, n, first.timing)
        if flow.duration_unit != "years" or abs(flow.duration_value - idx) > 1e-9:
            return (False, 0.0, 0.0, n, first.timing)
        if abs(flow.amount - first.amount) > 1e-9 or flow.timing != first.timing:
            return (False, 0.0, 0.0, n, first.timing)

    return (True, first.amount, state.global_annual_rate, n, first.timing)


def value_annuities_at_time(
    state: AnnuityProjectState,
    target_years: float,
) -> float:
    """
    Évalue toutes les annuités à une date/horizon cible exprimé en années (fractionnaires possibles) :
    - Si target_years == 0 -> valeur actuelle V0
    - Si target_years == state.horizon_years -> valeur acquise à l'horizon
    """
    if not state.flows:
        raise FinanceValidationError("Ajoutez au moins un flux avant l'évaluation.")
    if state.global_annual_rate <= -1.0:
        raise FinanceValidationError("Le taux annuel global doit être supérieur à -100%.")
    if target_years < 0:
        raise FinanceValidationError("L'horizon cible en années ne peut pas être négatif.")

    total = 0.0
    for flow in state.flows:
        r = state.global_annual_rate if flow.rate_override is None else flow.rate_override
        if r <= -1.0:
            raise FinanceValidationError(f"Taux invalide sur '{flow.label}'.")
        t_years = flow.duration_in_years()
        eff_t = (t_years - 1.0) if (flow.timing == "debut" and flow.duration_unit == "years") else t_years
        total += flow.amount * ((1.0 + r) ** (target_years - eff_t))
    return total


def evaluate_annuities(state: AnnuityProjectState) -> dict[str, float | str | int]:
    if not state.flows:
        raise FinanceValidationError("Ajoutez au moins un flux avant de calculer.")
    if state.global_annual_rate <= -1.0:
        raise FinanceValidationError("Le taux annuel global doit être supérieur à -100%.")
    if state.horizon_years < 0:
        raise FinanceValidationError("L'horizon en années ne peut pas être négatif.")

    is_uniform, term_a, rate_i, n_periods, timing = _detect_uniform_schedule(state)

    if is_uniform and abs(state.horizon_years - n_periods) <= 1e-9:
        method = "Optimisé (formules fermées)"
        if abs(rate_i) < 1e-15:
            v0 = term_a * n_periods
            vn = term_a * n_periods
        else:
            v0 = term_a * ((1.0 - ((1.0 + rate_i) ** (-n_periods))) / rate_i)
            vn = term_a * ((((1.0 + rate_i) ** n_periods) - 1.0) / rate_i)
            if timing == "debut":
                v0 *= 1.0 + rate_i
                vn *= 1.0 + rate_i
    else:
        method = "Général (flux par flux)"
        v0 = 0.0
        vn = 0.0
        for flow in state.flows:
            r = state.global_annual_rate if flow.rate_override is None else flow.rate_override
            if r <= -1.0:
                raise FinanceValidationError(f"Taux invalide sur '{flow.label}'.")
            t_years = flow.duration_in_years()
            eff_t = (t_years - 1.0) if (flow.timing == "debut" and flow.duration_unit == "years") else t_years
            v0 += flow.amount * ((1.0 + r) ** (-eff_t))
            vn += flow.amount * ((1.0 + r) ** (state.horizon_years - eff_t))

    total_nominal = sum(f.amount for f in state.flows)
    real_rate = compute_real_rate(state.global_annual_rate, state.inflation_rate)

    return {
        "method": method,
        "count": len(state.flows),
        "total_nominal": total_nominal,
        "v0": v0,
        "vn": vn,
        "interest_gain": vn - total_nominal,
        "real_rate": real_rate,
    }


@dataclass
class ScheduleRow:
    period: int
    beginning_capital: float
    interest: float
    amortization: float
    annuity: float
    amortized_debt: float
    remaining_capital: float


@dataclass
class AmortizationResult:
    capital: float
    rate: float
    periods: int
    mode: AmortizationMode
    rows: list[ScheduleRow]
    total_interest: float
    total_amortization: float
    total_annuity: float


@dataclass
class LoanPeriodOverride:
    """Optionnel : personnalise une période p (1..n) dans un emprunt général."""

    period: int
    rate_override: float | None = None
    grace_mode: GraceMode | None = None
    amortization_override: float | None = None
    annuity_override: float | None = None
    due_date: date | None = None


@dataclass
class GeneralLoanConfig:
    """Configuration générale d'un emprunt indivis (standard ou personnalisé)."""

    capital: float
    periods: int
    default_rate: float
    mode: AmortizationMode = "annuites_constantes"
    grace_periods: int = 0
    default_grace_mode: GraceMode = "interest_only"
    inflation_rate: float = 0.0
    start_date: date | None = None
    period_days: int | None = None  # Si défini, calcule les dates d'échéance automatiquement
    overrides: dict[int, LoanPeriodOverride] = field(default_factory=dict)


def calculate_annuity_from_capital(capital: float, rate: float, periods: int) -> float:
    if capital <= 0:
        raise FinanceValidationError("Le capital C0 doit être strictement positif.")
    if periods <= 0:
        raise FinanceValidationError("Le nombre de périodes n doit être strictement positif.")
    if rate <= -1.0:
        raise FinanceValidationError("Le taux d'intérêt doit être supérieur à -100%.")
    if abs(rate) < 1e-15:
        return capital / periods
    return capital * rate / (1.0 - ((1.0 + rate) ** (-periods)))


def build_amortization_schedule(
    capital: float,
    rate: float,
    periods: int,
    mode: AmortizationMode = "annuites_constantes",
    inflation_rate: float = 0.0,
) -> dict[str, AmortizationResult | float]:
    if capital <= 0:
        raise FinanceValidationError("Le capital C0 doit être strictement positif.")
    if periods <= 0:
        raise FinanceValidationError("Le nombre de périodes n doit être strictement positif.")
    if rate <= -1.0:
        raise FinanceValidationError("Le taux d'intérêt doit être supérieur à -100%.")

    rows: list[ScheduleRow] = []
    remaining = capital
    amortized_cum = 0.0

    fixed_annuity = (
        calculate_annuity_from_capital(capital, rate, periods)
        if mode == "annuites_constantes"
        else None
    )
    const_amort = capital / periods if mode == "amortissements_constants" else None

    for p in range(1, periods + 1):
        beg_cap = remaining
        interest = beg_cap * rate

        if mode == "annuites_constantes":
            assert fixed_annuity is not None
            annuity = fixed_annuity
            amortization = annuity - interest
        elif mode == "amortissements_constants":
            assert const_amort is not None
            amortization = const_amort
            annuity = interest + amortization
        elif mode == "in_fine":
            amortization = capital if p == periods else 0.0
            annuity = interest + amortization
        else:
            raise FinanceValidationError(f"Mode inconnu : {mode}")

        if p == periods:
            amortization = beg_cap
            annuity = interest + amortization
            end_cap = 0.0
            amortized_cum = capital
        else:
            end_cap = max(0.0, beg_cap - amortization)
            amortized_cum += amortization

        rows.append(
            ScheduleRow(
                period=p,
                beginning_capital=beg_cap,
                interest=interest,
                amortization=amortization,
                annuity=annuity,
                amortized_debt=amortized_cum,
                remaining_capital=end_cap,
            )
        )
        remaining = end_cap

    result = AmortizationResult(
        capital=capital,
        rate=rate,
        periods=periods,
        mode=mode,
        rows=rows,
        total_interest=sum(r.interest for r in rows),
        total_amortization=sum(r.amortization for r in rows),
        total_annuity=sum(r.annuity for r in rows),
    )
    return {
        "result": result,
        "real_rate": compute_real_rate(rate, inflation_rate),
    }


def build_general_loan_schedule(
    config: GeneralLoanConfig,
) -> dict[str, AmortizationResult | float | list[date | None]]:
    """
    Construit un tableau d'amortissement général :
    - Supporte différé partiel ('interest_only') et différé total ('total_deferral')
    - Supporte taux variables par période, amortissements/annuités imposés sur certaines périodes,
      et calcul optionnel des dates d'échéance.
    """
    if config.capital <= 0:
        raise FinanceValidationError("Le capital emprunté C0 doit être strictement positif.")
    if config.periods <= 0:
        raise FinanceValidationError("Le nombre de périodes n doit être strictement positif.")
    if config.default_rate <= -1.0:
        raise FinanceValidationError("Le taux par défaut doit être supérieur à -100%.")
    if config.grace_periods < 0 or config.grace_periods >= config.periods:
        raise FinanceValidationError(
            "Le nombre de périodes de différé doit être compris entre 0 et n - 1."
        )
    if config.period_days is not None and config.period_days <= 0:
        raise FinanceValidationError("La durée d'une période en jours doit être strictement positive.")

    rows: list[ScheduleRow] = []
    due_dates: list[date | None] = []
    remaining = float(config.capital)
    amortized_cum = 0.0

    active_periods = config.periods - config.grace_periods
    active_constant_annuity: float | None = None
    last_active_rate: float | None = None
    has_custom_amort = any(
        ov.amortization_override is not None or ov.annuity_override is not None
        for ov in config.overrides.values()
    )

    for p in range(1, config.periods + 1):
        ov = config.overrides.get(p)
        rate_p = config.default_rate if (ov is None or ov.rate_override is None) else ov.rate_override
        if rate_p <= -1.0:
            raise FinanceValidationError(f"Taux invalide à la période {p}.")

        grace_mode_p: GraceMode = (
            config.default_grace_mode if (ov is None or ov.grace_mode is None) else ov.grace_mode
        )
        in_grace = p <= config.grace_periods

        if ov is not None and ov.due_date is not None:
            due_dates.append(ov.due_date)
        elif config.start_date is not None and config.period_days is not None:
            due_dates.append(config.start_date + timedelta(days=config.period_days * p))
        else:
            due_dates.append(None)

        beg_cap = remaining

        if in_grace and grace_mode_p == "total_deferral":
            interest = beg_cap * rate_p
            amortization = 0.0
            annuity = 0.0
            end_cap = beg_cap + interest
        elif in_grace and grace_mode_p == "interest_only":
            interest = beg_cap * rate_p
            amortization = 0.0
            annuity = interest
            end_cap = beg_cap
        else:
            interest = beg_cap * rate_p
            rem_periods = config.periods - p + 1
            if ov is not None and ov.amortization_override is not None:
                amortization = ov.amortization_override
                annuity = interest + amortization
            elif ov is not None and ov.annuity_override is not None:
                annuity = ov.annuity_override
                amortization = annuity - interest
            elif has_custom_amort:
                amortization = beg_cap / rem_periods
                annuity = interest + amortization
            else:
                if config.mode == "annuites_constantes":
                    if active_constant_annuity is None or rate_p != last_active_rate:
                        active_constant_annuity = calculate_annuity_from_capital(
                            beg_cap, rate_p, rem_periods
                        )
                        last_active_rate = rate_p
                    annuity = active_constant_annuity
                    amortization = annuity - interest
                elif config.mode == "amortissements_constants":
                    amortization = beg_cap / active_periods
                    annuity = interest + amortization
                elif config.mode == "in_fine":
                    amortization = beg_cap if p == config.periods else 0.0
                    annuity = interest + amortization
                else:
                    raise FinanceValidationError(f"Mode d'amortissement inconnu : {config.mode}")

            if p == config.periods:
                amortization = beg_cap
                annuity = interest + amortization
                end_cap = 0.0
            else:
                if amortization > beg_cap + 1e-9:
                    raise FinanceValidationError(
                        f"L'amortissement ({amortization:.2f}) dépasse le capital restant ({beg_cap:.2f}) à la période {p}."
                    )
                end_cap = max(0.0, beg_cap - amortization)

        if grace_mode_p != "total_deferral" or not in_grace:
            amortized_cum += amortization

        rows.append(
            ScheduleRow(
                period=p,
                beginning_capital=beg_cap,
                interest=interest,
                amortization=amortization,
                annuity=annuity,
                amortized_debt=amortized_cum,
                remaining_capital=end_cap,
            )
        )
        remaining = end_cap

    result = AmortizationResult(
        capital=config.capital,
        rate=config.default_rate,
        periods=config.periods,
        mode=config.mode,
        rows=rows,
        total_interest=sum(r.interest for r in rows),
        total_amortization=sum(r.amortization for r in rows),
        total_annuity=sum(r.annuity for r in rows),
    )
    return {
        "result": result,
        "due_dates": due_dates,
        "real_rate": compute_real_rate(config.default_rate, config.inflation_rate),
    }


def save_project_json(payload: dict, file_path: str | Path) -> None:
    target = Path(file_path)
    try:
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise FinanceValidationError(f"Échec de l'enregistrement vers '{target.name}' : {exc}") from exc


def load_project_json(file_path: str | Path) -> dict:
    target = Path(file_path)
    if not target.exists():
        raise FinanceValidationError(f"Fichier introuvable : '{target.name}'.")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FinanceValidationError(f"Impossible de lire '{target.name}' : {exc}") from exc
    if not isinstance(data, dict):
        raise FinanceValidationError("Le fichier JSON doit contenir un objet racine.")
    return data