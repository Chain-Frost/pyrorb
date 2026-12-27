"""Evidence-backed, nonfatal advisories shared by the typed engine boundaries."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .engine_types import EngineKind, EngineWarning

if TYPE_CHECKING:
    from .engine_types import EngineId
    from .rorb_model import CatchmentModel

_FORMULA_MESSAGE = (
    "Formula channel transfers can be sensitive to routing timestep, threshold crossings and withdrawal clipping. "
    "For one retained clipped-withdrawal witness, refined conservative python differed from python-cmd by about "
    "28% of the peak residual flow, but converged to an independent continuous-storage solution under stated "
    "piecewise-linear inflow assumptions. This is not a general error bound or proof of a native defect. "
    "Check timestep sensitivity, residual flow and transferred volumes; see ENG8 (#103, #116, PR #502)."
)


def formula_transfer_warnings(
    catchment: CatchmentModel, engine: EngineId | EngineKind, numerical_profile: str
) -> tuple[EngineWarning, ...]:
    """Report once per model/run, regardless of code-19 diagnostic visibility."""
    indices = catchment.formula_control_indices_one_based
    if engine == "rorb-cmd" or not indices:
        return ()
    action = (
        "CMD-compatible computation is retained; no conservative correction or engine substitution was made."
        if engine == "python-cmd"
        else (
            "Selected conservative within-step flux integration is retained; no general correction or native equivalence is implied."
            if numerical_profile.startswith("conservative")
            else "Selected ordinary independent routing method is retained; no conservative correction or native equivalence is implied."
        )
    )
    return (
        EngineWarning(
            "formula_transfer_timestep_sensitivity",
            _FORMULA_MESSAGE,
            indices,
            "2026-12-27-eng8-formula-divergence",
            EngineKind(engine),
            numerical_profile,
            action,
        ),
    )


def warning_line(warning: EngineWarning) -> str:
    indices = ", ".join(map(str, warning.control_indices_one_based))
    return (
        f"Warning [{warning.code}] ({warning.engine}/{warning.numerical_profile}, controls {indices}): "
        f"{warning.message} {warning.action}"
    )
