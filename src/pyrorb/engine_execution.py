"""Explicit three-engine project dispatch without implicit fallback.

The established run_model and run_project APIs remain Python-only compatibility
interfaces; run_engine_project is the common product API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Literal

from ._engine_warnings import warning_line
from ._output import write_new_file
from .cmd_engine import (
    CMD_PROFILE,
    CmdBoundaryError,
    CmdImplementation,
    PreparedCmdModel,
    cmd_implementation_identity,
    run_cmd_model,
)
from .engine_provenance import identify_implementation, verify_installed_wheel
from .engine_types import (
    EngineDiagnostic,
    EngineDiagnosticFlow,
    EngineHydrograph,
    EngineOutcome,
    EngineSelection,
    EngineStatus,
    bind_observed_output,
)
from .integration import (
    PreparedRoutingSource,
    RunInputError,
    RunResult,
    run_conservative_model,
    run_model,
    run_prepared_rainfall,
)
from .native_cmd import (
    NativeBoundaryError,
    NativeConfiguration,
    guard_native_rainfall,
    run_native_cmd,
    run_native_event,
)
from .preparation_profile import direct_clock_hours, model_clock_hours
from .project_json import LoadedProject, load_project
from .reach_routing import (
    ADAPTIVE_LOCAL_RELATIVE_TOLERANCE,
    ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
    ADAPTIVE_SHAPE_TOLERANCE,
    MAX_ADAPTIVE_SUBSTEPS,
    ReachImplementation,
    ReachImplementationUnavailableError,
    ReachRuntimeIdentity,
)
from .rorb_model import to_json
from .single_storm import (
    ConservativeStormResult,
    LateralChannelTransferDiagnostic,
    Losses,
    PreparedCatchment,
    PreparedRainfallStorm,
)

SelectionSource = Literal["project", "api_override", "cli_override"]


def create_engine_outcome_base(
    loaded: LoadedProject, selection: EngineSelection, source: SelectionSource
) -> EngineOutcome:
    """Report source and effective choices, even for unsuccessful execution."""
    model = loaded.run
    settings: dict[str, str | int] = {
        "timestep_hours": str(model.storm.timestep_hours),
        "calculation_increments": model.storm.calculation_increments,
        "loss_model": model.parameters.loss_model,
        "num_isa": model.parameters.num_isa,
        "num_bursts": model.parameters.num_bursts,
    }
    if selection.adaptive_routing:
        flux_shape = selection.adaptive_routing == "flux-shape"
        settings.update(
            routing_method="conservative-adaptive/2" if flux_shape else "conservative-adaptive/1",
            max_routing_substeps=MAX_ADAPTIVE_SUBSTEPS,
            routing_local_relative_tolerance=str(
                ADAPTIVE_SHAPE_TOLERANCE if flux_shape else ADAPTIVE_LOCAL_RELATIVE_TOLERANCE
            ),
            routing_negligible_flow_ratio=str(ADAPTIVE_NEGLIGIBLE_FLOW_RATIO),
        )
    elif (substeps := selection.conservative_substeps) is not None:
        settings.update(routing_method="conservative-theta/1", routing_substeps=substeps)
    if model.storm.interval_depths_mm:
        settings.update(
            rainfall_representation="uniform_interval_depth_mm",
            rainfall_start_increment=model.storm.start_increment,
            rainfall_finish_increment=model.storm.start_increment + len(model.storm.interval_depths_mm),
        )
    return EngineOutcome(
        project_id=loaded.project.identifier,
        project_sha256=hashlib.sha256(loaded.original_json_bytes).hexdigest(),
        model_sha256=hashlib.sha256(to_json(model).encode("utf-8")).hexdigest(),
        source_file_hashes=loaded.file_hashes,
        stored_selection=loaded.project.engine,
        effective_selection=selection,
        selection_source=source,
        status="invalid_input",
        event_id=loaded.project.identifier,
        rainfall_profile=loaded.project.rainfall_profile,
        requested_print_ids=tuple(site.identifier for site in model.catchment.print_locations),
        control_order=tuple(step.code for step in model.catchment.controls),
        effective_inputs=settings,
    )


def _failure(
    base: EngineOutcome,
    status: EngineStatus,
    code: str,
    message: str,
    *,
    manifest: Path | None = None,
) -> EngineOutcome:
    return replace(
        base,
        status=status,
        diagnostics=(EngineDiagnostic(code, message),),
        capture_manifest_path=str(manifest.absolute()) if manifest is not None else None,
    )


def attribute_engine_outcome(base: EngineOutcome, wheel_artifact: Path | None) -> EngineOutcome:
    """Bind exact package bytes and, when supplied, a source-matched wheel before dispatch."""
    try:
        identity = identify_implementation()
    except (OSError, ValueError) as exc:
        return _failure(base, "invalid_input", "implementation_identity", str(exc))
    attributed = replace(base, implementation_revision=identity.revision, package_version=identity.package_version)
    if wheel_artifact is None:
        return attributed
    try:
        wheel_hash = verify_installed_wheel(wheel_artifact)
    except (OSError, ValueError) as exc:
        return _failure(attributed, "invalid_input", "wheel_identity", str(exc))
    return replace(attributed, verified_wheel_sha256=wheel_hash)


def _python(
    loaded: LoadedProject,
    base: EngineOutcome,
    *,
    prepared: PreparedCatchment | None = None,
    direct_rainfall: tuple[PreparedRainfallStorm, Losses, int] | None = None,
    transfer_source: PreparedRoutingSource | None = None,
    reach_implementation: ReachImplementation = "reference",
) -> EngineOutcome:
    if loaded.project.rainfall_profile == "arr-2026v1":
        return _failure(
            base,
            "unsupported_feature",
            "rainfall_profile",
            "ARR rainfall must be prepared by an independently validated S6 event adapter",
        )
    if any(asset.role != "reference" for asset in loaded.project.assets):
        return _failure(
            base,
            "unsupported_feature",
            "unprepared_rainfall",
            "External rainfall, temporal pattern and curve assets are unprocessed",
        )
    substeps = base.effective_selection.conservative_substeps
    adaptive = base.effective_selection.adaptive_routing
    try:
        if direct_rainfall is None:
            result = (
                run_model(loaded.run, prepared=prepared, reach_implementation=reach_implementation)
                if not adaptive and substeps is None
                else run_conservative_model(
                    loaded.run,
                    routing_substeps=substeps,
                    prepared=prepared,
                    adaptive=adaptive,
                    reach_implementation=reach_implementation,
                )
            )
            horizon = loaded.run.storm.calculation_increments + 1
            clock = model_clock_hours(loaded.run.storm.timestep_hours, horizon)
        else:
            if loaded.run.storm.observations or loaded.run.interstation_boundaries or loaded.run.catchment.storages:
                return _failure(
                    base,
                    "unsupported_feature",
                    "prepared_network",
                    "Gauging and storage require the supplied storm workflow",
                )
            if prepared is None:
                return _failure(
                    base, "invalid_input", "prepared_required", "Direct rainfall requires prepared geometry"
                )
            storm, losses, timestep_min = direct_rainfall
            result = run_prepared_rainfall(
                loaded.run,
                prepared,
                storm,
                losses,
                timestep_min=timestep_min,
                transfer_source=transfer_source,
                routing_substeps=substeps,
                adaptive=adaptive,
                reach_implementation=reach_implementation,
            )
            horizon = storm.calculation_increments + 1
            clock = direct_clock_hours(timestep_min, horizon)
    except ReachImplementationUnavailableError as exc:
        return _failure(base, "unavailable_engine", "reach_implementation_unavailable", str(exc))
    except RunInputError as exc:
        state: EngineStatus = (
            "invalid_input"
            if exc.status == "invalid"
            else "numerical_error"
            if exc.code in ("nonfinite_result", "solver_numerical")
            else "unsupported_feature"
        )
        return _failure(base, state, exc.code, str(exc))
    return _python_outcome(loaded, base, result, clock, horizon)


def _python_translation_flows(
    loaded: LoadedProject, result: RunResult, horizon: int
) -> tuple[EngineDiagnosticFlow, ...] | None:
    """Bind engineering snapshots by computational index, not physical print ID."""
    translation_flows: list[EngineDiagnosticFlow] = []
    expected = tuple(index for index, step in enumerate(loaded.run.catchment.controls, start=1) if step.code == 18)
    if tuple(record.control_index_one_based for record in result.numerical.translations) != expected:
        return None
    for record in result.numerical.translations:
        index = record.control_index_one_based
        if len(record.before) != horizon or len(record.after) != horizon:
            return None
        translation_flows.extend(
            (
                EngineDiagnosticFlow(
                    f"code18:{index}:translation_after_flow", "translation_after_flow", index, None, None, record.after
                ),
                EngineDiagnosticFlow(
                    f"code18:{index}:translation_before_flow",
                    "translation_before_flow",
                    index,
                    None,
                    None,
                    record.before,
                ),
            )
        )
    return tuple(translation_flows)


def _expected_channel_records(loaded: LoadedProject) -> tuple[tuple[int, int | None], ...]:
    """Identify every concentrated operation and every physical lateral reach in order."""
    expected: list[tuple[int, int | None]] = []
    lateral: dict[int, int] = {}
    reach = 0
    controls = loaded.run.catchment.controls
    for index, step in enumerate(controls, 1):
        if step.channel_io_reaches:
            count = len(loaded.run.catchment.reaches)
            end = count if step.channel_io_reaches == -1 else min(count, reach + step.channel_io_reaches)
            lateral.update((number, index) for number in range(reach + 1, end + 1))
        elif step.code in (9, 19):
            expected.append((index, None))
        if step.code in (1, 2, 5):
            reach += 1
            if reach in lateral:
                expected.append((lateral[reach], reach))
    return tuple(expected)


def _conservative_channel_grids(numerical: ConservativeStormResult, horizon: int) -> bool:
    # Actual-flux records follow the local sampled records, not the
    # aggregate code-19 print series. Require exact identities and grids.
    balances = numerical.channel_transfer_balances
    if len(balances) != len(numerical.channel_transfers):
        return False
    for sample, balance in zip(numerical.channel_transfers, balances, strict=True):
        if (
            sample.control_index_one_based != balance.control_index_one_based
            or sample.inflow_to_channel != balance.inflow_to_channel
            or any(
                len(series) != horizon - 1
                for series in (balance.upstream_volume_m3, balance.downstream_volume_m3, balance.transfer_volume_m3)
            )
            or (balance.diverted_storage_change_m3 and len(balance.diverted_storage_change_m3) != horizon - 1)
        ):
            return False
        if isinstance(sample, LateralChannelTransferDiagnostic):
            if (
                sample.reach_index_one_based != balance.reach_index_one_based
                or sample.at_reach_outlet != balance.at_reach_outlet
            ):
                return False
        elif balance.reach_index_one_based is not None or balance.at_reach_outlet is not None:
            return False
    return True


def _python_channel_flows(
    loaded: LoadedProject, result: RunResult, horizon: int
) -> tuple[EngineDiagnosticFlow, ...] | None:
    """Match internal local exchanges and export one code-19 pair per affected reach."""
    numerical = result.numerical
    if isinstance(numerical, ConservativeStormResult) and not _conservative_channel_grids(numerical, horizon):
        return None
    records = iter(numerical.channel_transfers)
    flows: list[EngineDiagnosticFlow] = []
    for index, reach in _expected_channel_records(loaded):
        record = next(records, None)
        if record is None or record.control_index_one_based != index:
            return None
        quantities = (record.upstream, record.requested, record.downstream, record.transfer)
        if any(len(series) != horizon for series in quantities):
            return None
        actual = record.transfer
        downstream = record.downstream
        if reach is not None:
            after = next(records, None)
            if (
                not isinstance(record, LateralChannelTransferDiagnostic)
                or not isinstance(after, LateralChannelTransferDiagnostic)
                or record.reach_index_one_based != reach
                or after.reach_index_one_based != reach
                or record.at_reach_outlet
                or not after.at_reach_outlet
                or after.control_index_one_based != index
                or any(
                    len(series) != horizon
                    for series in (after.upstream, after.requested, after.downstream, after.transfer)
                )
            ):
                return None
            actual = tuple(a + b for a, b in zip(actual, after.transfer, strict=True))
            downstream = after.downstream
        elif isinstance(record, LateralChannelTransferDiagnostic):
            return None
        if loaded.run.catchment.controls[index - 1].code != 19:
            continue
        reach_id = None if reach is None else loaded.run.catchment.reaches[reach - 1].identifier
        prefix = f"code19:{index}" if reach_id is None else f"code19:{index}:{reach_id}"
        flows.extend(
            (
                EngineDiagnosticFlow(
                    f"{prefix}:channel_io_downstream_flow",
                    "channel_io_downstream_flow",
                    index,
                    None,
                    reach_id,
                    downstream,
                ),
                EngineDiagnosticFlow(
                    f"{prefix}:channel_io_transfer_flow",
                    "channel_io_transfer_flow",
                    index,
                    None,
                    reach_id,
                    actual,
                ),
            )
        )
    return tuple(flows) if next(records, None) is None else None


def _python_outcome(
    loaded: LoadedProject, base: EngineOutcome, result: RunResult, clock: tuple[str, ...], horizon: int
) -> EngineOutcome:
    if any(len(point.discharge_m3_s) != horizon for point in result.prints):
        return _failure(base, "incomplete_output", "python_horizon", "Computed hydrograph did not cover full horizon")
    diagnostics = result.numerical.to_diagnostics()
    if loaded.run.catchment.unprinted_outlet_node is not None:
        diagnostics["unprinted_outlet_node"] = loaded.run.catchment.unprinted_outlet_node
    hydrographs = tuple(EngineHydrograph(point.print_id, point.label, point.discharge_m3_s) for point in result.prints)
    if observations := loaded.run.storm.observations:
        pairs = tuple(
            bind_observed_output(observed, calculated, tuple(map(float, observed.discharge_m3_s)))
            for observed, calculated in zip(observations, hydrographs, strict=True)
        )
        hydrographs = tuple(series for graphs, _ in pairs for series in graphs)
        if len(pairs) == 1:
            diagnostics["observed_comparison"] = pairs[0][1]
        else:
            diagnostics["observed_sites"] = tuple({"observed_comparison": comparison} for _, comparison in pairs)
    translation_flows = _python_translation_flows(loaded, result, horizon)
    if translation_flows is None:
        return _failure(
            base, "incomplete_output", "python_translation_grid", "Code-18 diagnostic order or grid differs"
        )
    channel_flows = _python_channel_flows(loaded, result, horizon)
    if channel_flows is None:
        return _failure(
            base, "incomplete_output", "python_channel_grid", "Channel I/O diagnostic order or grid differs"
        )
    storage_flows: list[EngineDiagnosticFlow] = []
    if result.storages:
        diagnostics["fixed_storages"] = tuple(
            {
                "storage_id": source.identifier,
                "control_index_one_based": routed.control_index_one_based,
                "inflow_m3_s": routed.inflow,
                "outflow_m3_s": routed.outflow,
                "storage_m3": routed.volume,
            }
            for source, routed in zip(loaded.run.catchment.storages, result.storages, strict=True)
        )
        for source, routed in zip(loaded.run.catchment.storages, result.storages, strict=True):
            index = routed.control_index_one_based
            if loaded.run.catchment.controls[index - 1].code == 16:
                storage_flows.extend(
                    (
                        EngineDiagnosticFlow(
                            f"{source.identifier}_outflow", "storage_outflow", index, None, None, routed.outflow
                        ),
                        EngineDiagnosticFlow(
                            f"{source.identifier}_inflow", "storage_inflow", index, None, None, routed.inflow
                        ),
                    )
                )
    return replace(
        base,
        status="computed_unvalidated",
        hydrographs=hydrographs,
        diagnostic_flows=translation_flows + tuple(storage_flows) + channel_flows,
        physical_time_hours=clock,
        internal_quantities="python_available",
        python_diagnostics=diagnostics,
        warnings=tuple(
            replace(warning, numerical_profile=base.effective_selection.numerical_profile)
            for warning in result.warnings
        ),
    )


def _python_cmd(
    loaded: LoadedProject,
    base: EngineOutcome,
    native_config: NativeConfiguration | None,
    *,
    prepared: PreparedCmdModel | None = None,
    detailed_diagnostics: bool = True,
    implementation: CmdImplementation = "reference",
) -> EngineOutcome:
    """Run only the selected CMD profile; never reuse the improved engine."""

    if native_config is not None:
        return _failure(base, "invalid_input", "unused_native_config", "Native configuration requires rorb-cmd")
    if base.effective_selection.numerical_profile != CMD_PROFILE:
        return _failure(base, "unavailable_engine", "cmd_profile", "Only the cmd-6.44 Python profile is implemented")
    try:
        computed = run_cmd_model(
            loaded,
            base.implementation_revision or "unattributed",
            prepared=prepared,
            detailed_diagnostics=detailed_diagnostics,
            implementation=implementation,
        )
    except CmdBoundaryError as exc:
        return _failure(base, exc.status, exc.code, str(exc))
    return replace(
        base,
        status="computed_unvalidated",
        hydrographs=computed.hydrographs,
        physical_time_hours=computed.physical_time_hours,
        internal_quantities="python_available",
        python_diagnostics=computed.diagnostics,
        diagnostic_flows=computed.diagnostic_flows,
        raw_rainfall_excess=computed.raw_rainfall_excess,
        warnings=computed.warnings,
    )


def _attribute_cmd_implementation(base: EngineOutcome, implementation: CmdImplementation) -> EngineOutcome:
    if implementation == "reference":
        return base
    attributed = replace(
        base, effective_inputs={**base.effective_inputs, **cmd_implementation_identity(implementation)}
    )
    if not base.diagnostics and base.effective_selection.engine != "python-cmd":
        return _failure(
            attributed, "invalid_input", "unused_cmd_implementation", "Compiled CMD implementation requires python-cmd"
        )
    return attributed


def _attribute_reach_implementation(
    base: EngineOutcome, implementation: ReachImplementation, runtime: ReachRuntimeIdentity | None = None
) -> EngineOutcome:
    if runtime is not None and runtime.implementation != implementation:
        return _failure(base, "invalid_input", "reach_implementation", "Prepared reach runtime selection differs")
    if implementation == "reference":
        return base
    attributed = replace(
        base,
        effective_inputs={**base.effective_inputs, **dict((runtime or ReachRuntimeIdentity(implementation)).entries)},
    )
    if base.diagnostics:
        return attributed
    if implementation != "numba":
        return _failure(attributed, "invalid_input", "reach_implementation", "Unknown engineering reach implementation")
    if base.effective_selection.engine != "python" or base.effective_selection.conservative_substeps is not None:
        return _failure(
            attributed,
            "invalid_input",
            "unused_reach_implementation",
            "Compiled reaches require python/engineering-v1 or python/conservative-adaptive-v1 or v2",
        )
    return attributed


def execute_loaded_engine(
    loaded: LoadedProject,
    base: EngineOutcome,
    *,
    project_path: Path,
    native_config: NativeConfiguration | None = None,
    prepared_python: PreparedCatchment | None = None,
    prepared_cmd: PreparedCmdModel | None = None,
    materialize_native_event: bool = False,
    direct_rainfall: tuple[PreparedRainfallStorm, Losses, int] | None = None,
    transfer_source: PreparedRoutingSource | None = None,
    detailed_cmd_diagnostics: bool = True,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    _reach_runtime: ReachRuntimeIdentity | None = None,
) -> EngineOutcome:
    """Dispatch an already verified, in-memory S1 event using its attributed outcome.

    The caller owns source validation and immutable per-event model construction.
    This is the same dispatcher used by single-project and explicit-batch APIs.
    The native adapter always receives the real original project path.
    """
    base = _attribute_cmd_implementation(base, cmd_implementation)
    base = _attribute_reach_implementation(base, reach_implementation, _reach_runtime)
    if base.diagnostics:
        return base
    effective = base.effective_selection
    if direct_rainfall is not None and effective.engine != "python":
        return _failure(base, "unsupported_feature", "preparation_profile", "Direct float64 rainfall requires python")
    if effective.engine == "python":
        if native_config is not None:
            return _failure(base, "invalid_input", "unused_native_config", "Native configuration requires rorb-cmd")
        return _python(
            loaded,
            base,
            prepared=prepared_python,
            direct_rainfall=direct_rainfall,
            transfer_source=transfer_source,
            reach_implementation=reach_implementation,
        )
    if effective.engine == "python-cmd":
        return _python_cmd(
            loaded,
            base,
            native_config,
            prepared=prepared_cmd,
            detailed_diagnostics=detailed_cmd_diagnostics,
            implementation=cmd_implementation,
        )
    return _native(loaded, base, project_path, native_config, materialize_native_event=materialize_native_event)


def _native(
    loaded: LoadedProject,
    base: EngineOutcome,
    project_path: Path,
    native_config: NativeConfiguration | None,
    *,
    materialize_native_event: bool,
) -> EngineOutcome:
    try:
        guard_native_rainfall(loaded)
    except NativeBoundaryError as exc:
        return _failure(base, exc.status, exc.code, str(exc))
    if native_config is None:
        return _failure(
            base,
            "unavailable_engine",
            "native_config_required",
            "rorb-cmd requires explicit local --native-config with executable SHA-256 and HydNNN mapping",
        )
    if native_config.numerical_profile != base.effective_selection.numerical_profile:
        return _failure(
            base,
            "unavailable_engine",
            "native_profile_mismatch",
            "Selected numerical profile does not match the reviewed executable configuration",
        )
    try:
        observation = (
            run_native_event(loaded, native_config, project_path, event_id=base.event_id)
            if materialize_native_event
            else run_native_cmd(loaded, native_config, project_path)
        )
    except NativeBoundaryError as exc:
        return _failure(base, exc.status, exc.code, str(exc), manifest=exc.manifest)
    except (OSError, ValueError, TypeError) as exc:
        return _failure(base, "native_execution_failed", "native_adapter_error", str(exc))
    observed = loaded.run.storm.observed_hydrograph
    return replace(
        base,
        status="computed_unvalidated",
        hydrographs=observation.hydrographs,
        physical_time_hours=observation.physical_time_hours,
        native_raw_increment_tokens=observation.raw_increment_tokens,
        native_raw_time_tokens=observation.raw_time_tokens,
        native_clock_convention=(
            "cmd-6.44-gauge-table-raw-1-based-physical-0-based"
            if observed is not None or loaded.run.interstation_boundary is not None
            else "cmd-6.44-observed-1-based-no-shift"
        ),
        native_executable_sha256=observation.executable_sha256,
        native_observed_version=observation.observed_version,
        native_output_sha256=observation.output_sha256,
        capture_manifest_path=observation.manifest_path,
        effective_inputs={
            **base.effective_inputs,
            **(
                {
                    "observed_site": observed.label,
                    "observed_start_increment": observed.start_increment,
                    "observed_finish_increment": observed.finish_increment,
                    "comparison_finish_increment": min(
                        observed.finish_increment, loaded.run.storm.calculation_increments
                    ),
                }
                if observed is not None
                else {}
            ),
            **(
                {
                    "native_prepared_package_manifest": observation.prepared_package_manifest,
                    "native_prepared_package_sha256": observation.prepared_package_sha256 or "",
                }
                if observation.prepared_package_manifest is not None
                else {}
            ),
        },
        internal_quantities="native_unavailable",
    )


def run_engine_project(
    project_path: Path,
    *,
    selection: EngineSelection | None = None,
    selection_source: SelectionSource = "api_override",
    native_config: NativeConfiguration | None = None,
    wheel_artifact: Path | None = None,
    cmd_implementation: CmdImplementation = "reference",
    detailed_cmd_diagnostics: bool = True,
    reach_implementation: ReachImplementation = "reference",
) -> EngineOutcome:
    """Verify a project once, then use the shared in-memory event dispatcher.

    An explicit API/CLI selection overrides the stored project choice. The
    original/effective choices remain visible and no engine is substituted.
    """
    loaded = load_project(project_path)
    effective = loaded.project.engine if selection is None else selection
    provenance: SelectionSource = "project" if selection is None else selection_source
    base = attribute_engine_outcome(create_engine_outcome_base(loaded, effective, provenance), wheel_artifact)
    return execute_loaded_engine(
        loaded,
        base,
        project_path=project_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        detailed_cmd_diagnostics=detailed_cmd_diagnostics,
        reach_implementation=reach_implementation,
    )


def write_engine_result(path: Path, outcome: EngineOutcome) -> None:
    """No-clobber project run report, including typed failure details."""
    write_new_file(path, outcome.to_json())


def run_cli(argv: list[str]) -> int:
    """The run subcommand: explicit override precedence and opt-in native execution."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.project_json run")
    parser.add_argument("project", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--engine", choices=("python", "python-cmd", "rorb-cmd"))
    parser.add_argument("--numerical-profile")
    parser.add_argument("--native-config", type=Path)
    parser.add_argument("--wheel-artifact", type=Path)
    try:
        options = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    if options.engine is None and options.numerical_profile is not None:
        print("--numerical-profile requires an explicit --engine (or edit the project)", file=sys.stderr)
        return 2
    if options.result.exists() or options.result.is_symlink():
        print(f"Result already exists: {options.result}", file=sys.stderr)
        return 2
    try:
        chosen = (
            EngineSelection.for_engine(options.engine, options.numerical_profile)
            if options.engine is not None
            else None
        )
        config = NativeConfiguration.from_file(options.native_config) if options.native_config is not None else None
        outcome = run_engine_project(
            options.project,
            selection=chosen,
            selection_source="cli_override",
            native_config=config,
            wheel_artifact=options.wheel_artifact,
        )
        write_engine_result(options.result, outcome)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Project execution failed: {exc}", file=sys.stderr)
        return 2
    for warning in outcome.warnings:
        print(warning_line(warning), file=sys.stderr)
    print(
        json.dumps(
            {
                "status": outcome.status,
                "native_parity_status": outcome.native_parity_status,
                "project_sha256": outcome.project_sha256,
                "model_sha256": outcome.model_sha256,
                "stored_engine": outcome.stored_selection.engine,
                "effective_engine": outcome.effective_selection.engine,
                "implementation_revision": outcome.implementation_revision,
                "verified_wheel_sha256": outcome.verified_wheel_sha256,
                "result": str(options.result),
            },
            sort_keys=True,
        )
    )
    return 0 if outcome.status == "computed_unvalidated" else 2
