"""Parser for CrysAlisPro ``.dcunwarp`` layer-list files.

A ``.dcunwarp`` file describes the reciprocal-space layers produced by ``dc
unwarp``.  Each data row defines one layer image::

    "name"  Osx Osy Osz  L1x L1y L1z  L2x L2y L2z  res  iscartesian lauecode

or, in the longer variant::

    "name"  Osx Osy Osz  Oex Oey Oez  L1x L1y L1z  L2x L2y L2z  res  intunits iscartesian lauecode

where ``Os`` is the layer origin in HKL (its out-of-plane component is the
constant Miller index of the slice), ``L1`` is the reciprocal direction mapped to
image **X** and ``L2`` the reciprocal direction mapped to image **Y**.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np

__all__ = ["UnwarpLayer", "read_dcunwarp", "find_layer", "match_image_layer"]

_NAME_RE = re.compile(r'"([^"]*)"')
_FLOAT_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


@dataclass(frozen=True)
class UnwarpLayer:
    """One reciprocal-space layer definition from a ``.dcunwarp`` file."""

    name: str
    Os: np.ndarray  # origin in HKL (3,)
    L1: np.ndarray  # reciprocal direction along image X (3,)
    L2: np.ndarray  # reciprocal direction along image Y (3,)
    res: float
    iscartesian: int
    lauecode: int
    Oe: Optional[np.ndarray] = None  # end origin, long variant only


def read_dcunwarp(path: str | Path) -> List[UnwarpLayer]:
    """Parse a ``.dcunwarp`` file into a list of :class:`UnwarpLayer`."""

    path = Path(path)
    layers: List[UnwarpLayer] = []
    for raw in path.read_text(encoding="latin-1", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name_match = _NAME_RE.search(line)
        if name_match is None:
            continue
        name = name_match.group(1)
        nums = [float(x) for x in _FLOAT_RE.findall(line[name_match.end():])]
        layers.append(_layer_from_numbers(name, nums))
    return layers


def _layer_from_numbers(name: str, nums: List[float]) -> UnwarpLayer:
    # Long variant carries Oe(3) + intunits, so it has >= 16 numeric fields;
    # the short variant has 12 (plus up to 2 optional mirror/inversion flags).
    if len(nums) >= 16:
        Os = np.array(nums[0:3], dtype=np.float64)
        Oe = np.array(nums[3:6], dtype=np.float64)
        L1 = np.array(nums[6:9], dtype=np.float64)
        L2 = np.array(nums[9:12], dtype=np.float64)
        res = nums[12]
        iscart = int(round(nums[14]))
        laue = int(round(nums[15]))
        return UnwarpLayer(name, Os, L1, L2, res, iscart, laue, Oe=Oe)
    if len(nums) >= 12:
        Os = np.array(nums[0:3], dtype=np.float64)
        L1 = np.array(nums[3:6], dtype=np.float64)
        L2 = np.array(nums[6:9], dtype=np.float64)
        res = nums[9]
        iscart = int(round(nums[10]))
        laue = int(round(nums[11]))
        return UnwarpLayer(name, Os, L1, L2, res, iscart, laue)
    raise ValueError(f"Malformed .dcunwarp row for layer {name!r}: {nums!r}")


def find_layer(layers: List[UnwarpLayer], name: str) -> Optional[UnwarpLayer]:
    """Return the layer with an exact ``name`` match, if any."""

    for layer in layers:
        if layer.name == name:
            return layer
    return None


def match_image_layer(layers: List[UnwarpLayer], image_stem: str) -> Optional[UnwarpLayer]:
    """Match an unwarp image filename stem to its layer.

    Layer names appear as the trailing token of the image stem, e.g.
    ``TaSe2_1_6K_0003_h_k_0`` -> layer ``h_k_0``.  When several layer names are
    suffixes of the stem, the longest match wins (so ``h_k_0`` is preferred over
    ``0``).
    """

    best: Optional[UnwarpLayer] = None
    for layer in layers:
        if image_stem == layer.name or image_stem.endswith("_" + layer.name):
            if best is None or len(layer.name) > len(best.name):
                best = layer
    return best
