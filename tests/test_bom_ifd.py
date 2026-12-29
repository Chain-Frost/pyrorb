"""Synthetic BoM Design Rainfall CSV contract tests; no real BoM data checked in."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest
from ryan_hydrology.bom_ifd import BoMIFD, parse_bom_ifd_csv, read_bom_ifd_csv

from pyrorb.arr_data import ARRFormatError
from pyrorb.monte_carlo_plan import BOM2016_EXTENDED_IFD_PROFILE, SamplePlanError, ifd_from_bom


def _csv(*, all_design: bool = False, unit: str = "mm") -> bytes:
    title = "All Design" if all_design else "IFD Design"
    dimension = "Depth" if unit == "mm" else "Intensity"
    columns = "12EY,0.5EY,63.2%,1 in 200" if all_design else "63.2%,50%,1%"
    first = "3.5,4.0,5.0,11.5" if all_design else "5.0,6.0,11.5"
    second = "8.0,9.0,10.0,18.5" if all_design else "10.0,12.0,18.5"
    third = "21.0,28.0,30.0,45.5" if all_design else "30.0,35.0,45.5"
    return (
        "Copyright Commonwealth of Australia 2016 Bureau of Meteorology\r\n"
        "\r\n"
        f"{title} Rainfall {dimension} ({unit})\r\n"
        "Issued:,12 November 2026\r\n"
        "Location Label:,SYNTHETIC EXAMPLE ONLY\r\n"
        "Requested coordinate:,Latitude,-33.5,Longitude,115.25\r\n"
        "Nearest grid cell:,Latitude,33.5125 (S),Longitude,115.2375 (E)\r\n"
        "\r\n"
        ",,Annual Exceedance Probability (AEP)\r\n"
        f"Duration,Duration in min,{columns}\r\n"
        f"1 min,1,{first}\r\n"
        f"1.5 hour,90.0,{second}\r\n"
        f"24 hour,1440,{third}\r\n"
    ).encode()


def test_shared_reader_supplies_monte_carlo_inputs_and_arr_errors(tmp_path: Path) -> None:
    path = tmp_path / "point.csv"
    path.write_bytes(_csv())
    table = read_bom_ifd_csv(path)
    assert isinstance(table, BoMIFD)
    assert table.raw_bytes == path.read_bytes()
    assert ifd_from_bom(table, 1440)["points"] == [
        {"aep": "0.01", "depth_mm": "45.5"},
        {"aep": "0.5", "depth_mm": "35.0"},
        {"aep": "0.632", "depth_mm": "30.0"},
    ]
    with pytest.raises(ARRFormatError):
        parse_bom_ifd_csv(b"invalid")


def test_explicit_extended_bom_probability_profile_retains_ordinary_default() -> None:
    raw = _csv().replace(b"63.2%,50%,1%", b"4EY,2EY,1EY,50%,1%,1 in 2000")
    raw = raw.replace(b"5.0,6.0,11.5", b"3,4,5,6,11.5,20")
    raw = raw.replace(b"10.0,12.0,18.5", b"6,8,10,12,18.5,30")
    raw = raw.replace(b"30.0,35.0,45.5", b"15,20,30,35,45.5,80")
    source = parse_bom_ifd_csv(raw)
    standard = ifd_from_bom(source, 1440)
    assert standard["interpolation"] == "z_linear_depth_v1"
    assert standard["points"] == [{"aep": "0.01", "depth_mm": "45.5"}, {"aep": "0.5", "depth_mm": "35"}]
    extended = ifd_from_bom(source, 1440, extended_probabilities=True)
    assert extended["interpolation"] == BOM2016_EXTENDED_IFD_PROFILE
    points = cast("list[dict[str, str]]", extended["points"])
    assert [float(point["aep"]) for point in points] == pytest.approx(
        [0.0005, 0.01, 0.5, 0.6321205588, 0.8646647168, 0.9816843611]
    )
    assert [point["depth_mm"] for point in points] == ["80", "45.5", "35", "30", "20", "15"]
    assert source.raw_bytes == raw


def test_extended_bom_duplicate_equivalent_ari_and_ey_refused() -> None:
    raw = _csv(all_design=True).replace(b"12EY,0.5EY,63.2%,1 in 200", b"2 year ARI,0.5EY,63.2%,1 in 200")
    source = parse_bom_ifd_csv(raw)
    with pytest.raises(SamplePlanError, match="duplicate coordinates"):
        ifd_from_bom(source, 1440, extended_probabilities=True)
