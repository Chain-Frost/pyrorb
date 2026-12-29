"""Compatibility exports for the canonical Ryan Hydrology BoM CSV reader.

New applications can import directly from ryan_hydrology.bom_ifd.
Existing PyRORB and pickled model references resolve to the same objects.
"""

from ryan_hydrology.bom_ifd import (
    MAX_BOM_CSV_BYTES,
    MAX_BOM_PROBABILITIES,
    MAX_BOM_ROWS,
    ARRFormatError,
    BoMIFD,
    BoMProbability,
    BoMTableKind,
    ProbabilityKind,
    RainfallUnit,
    parse_bom_ifd_csv,
    read_bom_ifd_csv,
)

__all__ = [
    "MAX_BOM_CSV_BYTES",
    "MAX_BOM_PROBABILITIES",
    "MAX_BOM_ROWS",
    "ARRFormatError",
    "BoMIFD",
    "BoMProbability",
    "BoMTableKind",
    "ProbabilityKind",
    "RainfallUnit",
    "parse_bom_ifd_csv",
    "read_bom_ifd_csv",
]
