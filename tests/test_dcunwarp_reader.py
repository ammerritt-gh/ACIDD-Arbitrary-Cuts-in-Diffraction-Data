"""Tests for the .dcunwarp layer-list reader."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from arby_cut.models.dcunwarp_reader import (
    match_image_layer,
    read_dcunwarp,
)

SAMPLE = """# OD layer list for dc unwarp Thu Nov 13 10:55:26 2025
#name   Osx Osy Osz Oex Oey Oez L1x L1y L1z L2x L2y L2z res  intunits iscartsian lauecode [islayermirror islayerinversion]
#name   Osx Osy Osz L1x L1y L1z L2x L2y L2z res  iscartsian lauecode [islayermirror islayerinversion]
"-1_k_l"  -1.000000   0.000000   0.000000     0.000000   1.000000   0.000000     0.000000   0.000000   1.000000        0.800000       0       0
"0_k_l"   0.000000   0.000000   0.000000     0.000000   1.000000   0.000000     0.000000   0.000000   1.000000        0.800000       0       0
"1_k_l"   1.000000   0.000000   0.000000     0.000000   1.000000   0.000000     0.000000   0.000000   1.000000        0.800000       0       0
"h_k_0"   0.000000   0.000000   0.000000     1.000000   0.000000   0.000000     0.000000   1.000000   0.000000        0.800000       0       0
"h_k_-1"   0.000000   0.000000  -1.000000     1.000000   0.000000   0.000000     0.000000   1.000000   0.000000        0.800000       0       0
"""


class TestDcunwarpReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".dcunwarp", delete=False, encoding="latin-1"
        )
        self.tmp.write(SAMPLE)
        self.tmp.close()
        self.path = Path(self.tmp.name)
        self.layers = read_dcunwarp(self.path)

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def test_layer_count_and_names(self):
        names = [l.name for l in self.layers]
        self.assertEqual(names, ["-1_k_l", "0_k_l", "1_k_l", "h_k_0", "h_k_-1"])

    def test_h_k_0_vectors(self):
        layer = next(l for l in self.layers if l.name == "h_k_0")
        np.testing.assert_allclose(layer.Os, [0, 0, 0])
        np.testing.assert_allclose(layer.L1, [1, 0, 0])
        np.testing.assert_allclose(layer.L2, [0, 1, 0])
        self.assertEqual(layer.res, 0.8)
        self.assertEqual(layer.iscartesian, 0)
        self.assertEqual(layer.lauecode, 0)

    def test_out_of_plane_origin(self):
        layer = next(l for l in self.layers if l.name == "1_k_l")
        np.testing.assert_allclose(layer.Os, [1, 0, 0])
        layer = next(l for l in self.layers if l.name == "h_k_-1")
        np.testing.assert_allclose(layer.Os, [0, 0, -1])

    def test_match_image_layer_longest_suffix(self):
        # "..._h_k_0" should match h_k_0, not 0_k_l.
        m = match_image_layer(self.layers, "TaSe2_1_6K_0003_h_k_0")
        self.assertIsNotNone(m)
        self.assertEqual(m.name, "h_k_0")
        m2 = match_image_layer(self.layers, "TaSe2_1_6K_0003_1_k_l")
        self.assertEqual(m2.name, "1_k_l")


if __name__ == "__main__":
    unittest.main()
