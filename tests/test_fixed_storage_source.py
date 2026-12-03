"""Source-only contract for the bounded fixed S-Q profile."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import CatgWriterLossError, RorbFormatError, original_bytes, parse_catg, serialize_catg
from pyrorb.rorb_model import ControlCode, RunModel, from_json, to_json

_SOURCE = """Storage source check
C RORB_GE 002
C #NODES
C 0
C #REACHES
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,2,-99,Sub-area A
16,Fixed storage
Detention basin
1,0,3
0 0 100 2
100,10,-99,End S-Q table
0,-99,No H-S data
7
Outlet
0
2,-99
0,-99
"""


@pytest.mark.parametrize("code", [6, 16])
def test_storage_round_trips_in_native_order(code: Literal[6, 16]) -> None:
    raw = _SOURCE.replace("16,Fixed", f"{code},Fixed").replace("\n", "\r\n").encode()
    document = parse_catg(raw)
    catchment = document.model
    assert tuple(step.code for step in catchment.controls) == (ControlCode.SOURCE, code, ControlCode.PRINT)
    (storage,) = catchment.storages
    assert storage.identifier == catchment.controls[1].storage_id == "storage_1"
    assert storage.label == "Detention basin"
    assert storage.storage_discharge == (
        (Decimal(0), Decimal(0)),
        (Decimal(100), Decimal(2)),
        (Decimal(100), Decimal(10)),
    )
    assert original_bytes(document) == raw
    assert from_json(to_json(catchment)) == catchment
    with pytest.raises(CatgWriterLossError, match="Edited storage"):
        serialize_catg(catchment)


@pytest.mark.parametrize(
    ("old", "new", "status"),
    [
        ("1,0,3", "1,0,4", "invalid"),
        ("0 0 100 2", "0 1 100 2", "invalid"),
        ("100,10,-99", "99,10,-99", "invalid"),
        ("100,10,-99", "100,2,-99", "invalid"),
        ("0,-99,No H-S", "0,1,No H-S", "invalid"),
        ("1,0,3", "0,0,3", "unsupported"),
        ("1,0,3", "1,-2,3", "unsupported"),
        ("0,-99,No H-S", "1,-99,No H-S", "unsupported"),
        ("#STORAGES\nC 0", "#STORAGES\nC 1", "unsupported"),
        ("1,2,-99,Sub-area A\n", "", "invalid"),
    ],
)
def test_uncharacterised_or_invalid_storage_is_explicit(old: str, new: str, status: str) -> None:
    with pytest.raises(RorbFormatError) as error:
        parse_catg(_SOURCE.replace(old, new).encode())
    assert error.value.status == status


def test_python_cmd_refuses_storage_before_computation(tmp_path: Path) -> None:
    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    run = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    catchment = parse_catg(_SOURCE.encode()).model
    assert len(run.catchment.subareas) == len(catchment.subareas)
    project = Project("storage", "legacy-rorb", EmbeddedRun(replace(run, catchment=catchment)))
    path = tmp_path / "storage.json"
    write_project(path, project)
    result = run_engine_project(path)
    assert result.status == "unsupported_feature"
    assert not result.hydrographs
    assert result.diagnostics[0].code == "cmd_storages"
