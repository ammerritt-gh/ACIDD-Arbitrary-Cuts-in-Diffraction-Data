# Converting CrysAlisPro Detector Pixels to Reciprocal-Space HKL: Conventions and Code References

## TL;DR
- **Your diagnosis is correct.** The missing ingredient is the goniometer rotation. The implementable relation is **h = (UB)⁻¹ · R(ω,κ,φ)⁻¹ · Q_lab**, with **R = R_ω · R_κ · R_φ** (omega outermost). At ID15B with ω ≈ 29.5–30.0°, treating the angles as zero rotates every HKL by ~30° about the omega axis — exactly your symptom.
- **The authoritative, reverse-engineered source of the exact CrysAlisPro/Oxford-Diffraction conventions is dxtbx's `FormatROD.py`** (cctbx/dxtbx, BSD-3, by David Waterman & Takanori Nakane). It documents the lab frame (e1 along the beam toward the source, e3 along the omega axis pointing up, e2 completing a right-handed set), the per-axis rotation signs, the κ-axis tilt construction with α = 50°, and the flat-detector model. Treat it as ground truth.
- **meerkat does NOT read CrysAlisPro `.par` files** — it is XDS-only (requires `XPARM.XDS`/`GXPARM.XDS`; its geometry module is `det2lab_xds.py`; API parameter `path_to_XPARM`; dependencies only fabio/h5py/numpy; MIT license). It is a good rebinning template, but for a `.par`-driven pipeline either port the geometry from `FormatROD.py` or export XDS from CrysAlisPro and feed meerkat.

## Key Findings

1. **The bug is the omitted sample rotation.** Building Q = k_f − k_i and applying HKL = (UB)⁻¹·Q assumes the crystal sits at the zero goniometer datum. CrysAlisPro's UB is defined at that zero datum, so at a real setting the lab scattering vector is Q_lab = R·UB·h. Inverting gives **h = (UB)⁻¹·R⁻¹·Q_lab**. With omega ≈ 29.5–30.0° and κ = φ = 0 on this frame, the entire ~30° HKL rotation is accounted for by R_ω alone.

2. **CrysAlisPro lab frame (Oxford-Diffraction "e-frame").** From `FormatROD.py`: e1 is along the beam from the crystal toward the source; e3 is parallel to the OMEGA (and THETA) axis, pointing up; e2 completes the right-handed system. The file states verbatim: *"positive THETA, OMEGA, PHI rotations are CLOCKWISE looking down from the ceiling, while positive CHI=KAPPA rotation is CLOCKWISE looking from the detector at OMEGA=0, THETA=0"* (dxtbx `src/dxtbx/format/FormatROD.py`, copyright "2018-2023 United Kingdom Research and Innovation & 2022-2023 Takanori Nakane"; see specifications in dxtbx issue #11). This is right-handed but with several axes "negative" relative to a naive +Y-up convention — which is exactly why hand-derived signs so often go wrong.

3. **UB units and meaning.** CrysAlisPro's CRYSTALLOGRAPHY UB follows the Busing & Levy (1967) definition with **no 2π factor**: Q = UB·h with |UB·h| = 1/d = 2 sinθ/λ in Å⁻¹. For your hexagonal-like cell, a* ≈ 0.336 Å⁻¹ and c* ≈ 0.0795 Å⁻¹, so UB component magnitudes of ~1e-2 to ~3e-1 Å⁻¹ are consistent with reciprocal-Ångström units. Reference: W. R. Busing & H. A. Levy, "Angle calculations for 3- and 4-circle X-ray and neutron diffractometers," *Acta Cryst.* (1967) **22**(4), 457–464, DOI 10.1107/S0365110X67000970.

4. **The κ-geometry rotation with α = 50°.** In the OD frame at the zero datum, `FormatROD.py` sets the three sample axes (in order PHI, KAPPA=CHI, OMEGA) to: omega axis = (0, −1, 0); kappa axis = (0, −cos 50°, sin 50°); phi axis = (0, −1, 0). The total sample rotation is the product of right-handed rotations about these *fixed* axis vectors, omega outermost.

5. **"unwarp" is ambiguous and must be disambiguated empirically.** Your header (single 0.5° omega range 29.5–30.0°, detector distance, beam center, Sapphire/KM4CCD container) is consistent with a **spatially-distortion-corrected detector frame still in angle space** — case (a), needing the full goniometer+UB+detector math. CrysAlisPro *also* uses "unwarp" for **reconstructed precession / reciprocal-space layers** — case (b), where pixel↔HKL is a precomputed affine map. The single 0.5° omega range is the decisive clue that this particular file is a detector frame, not a multi-frame reciprocal-space section.

6. **meerkat is XDS-only.** Its README states: *"The reciprocal space reconstruction is based on the orientation matrix determined by XDS. Thus, in order to run the reconstruction, in addition to the diffraction frames, meerkat requires either XPARM.XDS or GXPARM.XDS."* Its geometry file is `det2lab_xds.py`, its public API is `reconstruct_data(..., path_to_XPARM=...)`, `setup.py` lists `install_requires=['fabio','h5py','numpy']` (authors Arkadiy Simonov & Dmitry Logvinovich), and the current release is 0.3.9 on PyPI. There is no `.par` parser anywhere in it.

## Details

### A. The exact pixel→HKL pipeline

Work entirely in the Oxford-Diffraction lab frame (e1, e2, e3) of Key Finding 2. Constants for this experiment: psize = 0.075 mm, distance D = 159.941 mm, beam center (xb, yb) = (1633.96, 1678.64) px, λ = 0.4098 Å so |k| = 1/λ ≈ 2.4402 Å⁻¹.

**Step 1 — pixel to lab direction (detector model).** After CrysAlisPro spatial correction the detector is a flat pinhole plane, so a pixel (i, j) maps to a detector-plane position and is then rotated by the detector orientation. Build the detector orientation matrix exactly as `FormatROD.py` does:
- `rot_e1` = rotation about e1 (the beam axis) by DETECTOR ROTATION X1 (clockwise sense in the code: axis [0,0,1] in dxtbx's Z=e1 mapping);
- `rot_e2` = rotation about e2 by X2 (anticlockwise sense, i.e. about −e2 with +X2);
- `rot_theta` = rotation about the vertical e3 axis by the THETA arm angle (anticlockwise about −e3); here THETA = 0 (but see the offsetdeg caveat below);
- `detector_axes = rot_theta · rot_e2 · rot_e1`.

Then the lab position of pixel (i, j) is
`p_lab = detector_axes · [ (i − xb)·psize , (j − yb)·psize , −D ]`
(the −D places the detector opposite the source; this sign must stay internally consistent with k_i below). The scattered wavevector is **k_f = (1/λ)·p_lab/|p_lab|**.

**Step 2 — incident beam.** Nominally k_i points from source to crystal (along −e1), with |k_i| = 1/λ. Apply the small X-RAY BEAM ORIENTATION tilts X2 = −0.02633°, X3 = 0 as rotations of the nominal beam direction about e2 and e3 (~0.03° corrections). dxtbx models the beam as `sample_to_source = (0,0,1)` in its own frame.

**Step 3 — scattering vector.** **Q_lab = k_f − k_i**, with |Q_lab| = 2 sinθ/λ.

**Step 4 — goniometer rotation.** Construct **R = R_ω(ω)·R_κ(κ)·R_φ(φ)** using right-handed rotations about the fixed axes of Key Finding 4, with the CrysAlisPro angle signs (clockwise-from-ceiling for ω/φ; clockwise-from-detector for κ). Apply the software zero corrections additively to each nominal angle (OMEGA +0.00126°, THETA −0.01260°, KAPPA 0, PHI 0) before building R. For this frame κ = φ = 0; use the mid-point omega (≈ 29.75°) for a 0.5° frame, or integrate across the slice.

**Step 5 — invert to HKL.** **h = (UB)⁻¹ · R⁻¹ · Q_lab.**

### B. Busing & Levy (1967) formalism (implementable)

The B matrix maps hkl to a Cartesian crystal frame (a* along x, b* in the x–y plane):

```
B = [[a*,  b*cosγ*,  c*cosβ*       ],
     [0,   b*sinγ*, -c*sinβ*cosα   ],
     [0,   0,        1/c           ]]
```

with cosα = (cosβ*cosγ* − cosα*)/(sinβ*sinγ*). Then UB = U·B, where U is the orthogonal orientation matrix. The forward diffraction equation is Q_lab = R·U·B·h, |Q| = 1/d_hkl; the inverse used for pixel→HKL is h = (UB)⁻¹·R⁻¹·Q_lab. In CrysAlisPro the UB is supplied directly in the `.par` file, so you do not need to rebuild B unless cross-checking it against the reported cell. (Reference as in Key Finding 3. xrayutilities and Mantid both implement exactly this B-matrix convention.)

### C. Detector rotation parameters X1/X2/X3 and offsetdeg

In `FormatROD.py` the three DETECTOR ROTATION values are rotations about e1, e2, e3 respectively (beam axis; horizontal; vertical), composed as `detector_axes = rot_theta · rot_e2 · rot_e1`. Your X1 = −0.06569°, X2 = −0.05603°, X3 = 0 are small flat-panel misalignment tilts. The "two-theta"/detector-swing is a *separate* rotation about the vertical e3 axis carried by the THETA arm (= 0 in your frame). The detector "offsetdeg" = 17.0 is a fixed detector-arm swing offset typical of an offset large-area detector at a synchrotron; if known Bragg peaks fail to index, it is the prime suspect — apply it as an additional rotation of `detector_axes` about the vertical (theta-like) axis and check whether peaks snap to integers. Its exact composition with THETA is not publicly documented; treat it empirically.

### D. The "unwarp" question, resolved

Two distinct CrysAlisPro operations share the word "unwarp":
- **(a) Spatial-distortion correction** of the raw detector image → a corrected detector frame still in detector/angle space. A flat pinhole projection [x, y, −D] (plus the small tilts) is appropriate, and the full goniometer+UB pipeline above is required.
- **(b) "Unwarping – Precession images"** (command `dc unwarp`) → reconstructed simulated-precession sections through reciprocal space, assembled from many frames. CrysAlisPro's own documentation calls these *"reconstructed precession images (also called unwarped images) [that] allow you to create any plane of reciprocal space,"* and *"a two dimensional plane through reciprocal space with pixels generated from real measured intensities."* Here pixel↔HKL is a fixed affine map defined by the chosen plane (two reciprocal axes spanning the image, plus a layer offset and thickness along the third axis). The "3 0.8" syntax means 3 planes, thickness 0.8 r.l.u.

Your filename token "_unwarp_1_030_0p8" superficially matches the precession-layer naming (set / layer index / thickness 0.8). **However**, the header for this file carries a single 0.5° omega range (29.5–30.0°), a detector distance, and a beam center — metadata a multi-frame reciprocal-space section would not meaningfully possess. The most likely interpretation is therefore **(a): a single distortion-corrected detector frame** whose conversion needs the goniometer+UB pipeline.

**Disambiguate empirically:** (i) open the file in CrysAlisPro and use the information cursor — if it reports HKL directly, it is a precession layer; if it reports detector angles/intensity, it is a detector frame; (ii) check whether intensity features move frame-to-frame as omega advances (detector frame) or stay at static reciprocal-space coordinates (precession layer); (iii) inspect whether a companion set of evenly spaced layer files exists with constant geometry (precession) versus a sequential omega scan (detector).

### E. Existing open-source code to reuse

- **dxtbx `FormatROD.py`** (github.com/cctbx/dxtbx → `src/dxtbx/format/FormatROD.py`; David Waterman & Takanori Nakane; BSD-3): the definitive reverse-engineered reader for the Rigaku/Oxford-Diffraction "ROD"/Esperanto/Sapphire format CrysAlisPro writes. It parses the binary header (start/end angle steps, `step_to_rad`, `detector_rotns`, `origin_px`, `distance_mm`, the α/β κ-tilt angles, pixel sizes), builds a dxtbx multi-axis goniometer (axes ordered PHI, KAPPA=CHI, OMEGA; scan axis selected automatically), a polarized beam (`sample_to_source = (0,0,1)`), and a flat detector via `detector_axes = rot_theta·rot_e2·rot_e1`. **This is the single most valuable reference for your exact conventions.** The underlying format specifications (`CrysAlisImageFormat01-07-2003.zip` and `CAP_image_format2016.zip`) were contributed by Dr. Mathias Meyer of Rigaku Oxford Diffraction and are attached to dxtbx issue #11.
- **DIALS / dxtbx geometry models**: once a `FormatROD` ImageSet is loaded, dxtbx's beam/detector/goniometer/scan models expose `get_s0()`, `panel.get_pixel_lab_coord()`, `goniometer.get_setting_rotation()/get_fixed_rotation()/get_rotation_axis()`, letting you reproduce h = (UB)⁻¹·R⁻¹·Q without hand-coding any frame. Note `FormatROD.py` also documents that CrysAlisPro's *exported* `XDS.INP` uses the Kabsch frame (Z from source to crystal, Y down) — opposite of dxtbx's Y/Z — so be careful mixing conventions.
- **meerkat** (github.com/aglie/meerkat; Arkadiy Simonov & Dmitry Logvinovich; MIT; v0.3.9 on PyPI): a clean, minimal reciprocal-space reconstruction/rebinning engine, but XDS-only — it reads `XPARM.XDS`/`GXPARM.XDS` (geometry in `det2lab_xds.py`), reads frames via fabio, and rebins into HDF5. It performs reconstruction in crystallographic (non-orthonormal) coordinates by default, which is ideal for symmetry-averaging diffuse scattering and for downstream Yell modeling. To use it with CrysAlisPro data, export `XDS.INP`/frames from CrysAlisPro, run XDS to get `XPARM.XDS`, then point meerkat at it.
- **xrayutilities** (D. Kriegner, E. Wintersberger & J. Stangl, "xrayutilities: a versatile tool for reciprocal space conversion of scattering data recorded with linear and area detectors," *J. Appl. Cryst.* (2013) **46**(4), 1162–1170, DOI 10.1107/S0021889813017214): a general area-detector Q/HKL conversion library whose algorithms follow You (1999) and the Busing–Levy (1967) B-matrix. Its `QConversion`/`Ang2Q.init_area` API (center channels, pixel widths, distance, detrot, tilt; goniometer specified as axis+sense strings such as `('z-','x-','y+')`) builds R and Q for you — excellent for an independent cross-check.
- **Yell** (Simonov group): downstream diffuse-scattering modeling tool that consumes meerkat-style reconstructions in crystallographic coordinates; relevant for the modeling stage after reconstruction.
- **Nebula** (A. Reiten, D. Chernyshov & R. H. Mathiesen, "Nebula: reconstruction and visualization of scattering data in reciprocal space," *J. Appl. Cryst.* (2015) **48**(2), 604–607, DOI 10.1107/S1600576715001788; NTNU Trondheim & SNBL/ESRF) and various ESRF in-house scripts: multiple ESRF diffuse-scattering papers (e.g. the ID15B HgBa₂CuO₄₊δ study at 30 keV with an EIGER2 X CdTe 9M; SNBL/ID23 chalcogenide CDW studies; the 1T-TaS₂ ID09 work that used CrysAlisPro + numpy/matplotlib/fabio) state they refined the orientation matrix in CrysAlisPro and reconstructed reciprocal space with locally developed software. This confirms your workflow is standard, but that the reconstruction code is usually in-house rather than packaged — so `FormatROD.py` + your own rebinner (or meerkat-via-XDS) is the pragmatic path.

### F. Validation strategy

- **Origin check:** the direct-beam pixel (near 1633.96, 1678.64) gives k_f ≈ k_i, so Q ≈ 0 and HKL ≈ (0,0,0).
- **Bragg integer check:** pick several strong spots on the frame; the corrected pipeline should map them to integers consistent with the TaSe₂ cell. If they are integers but rotated → R is wrong; if non-integer and uniformly scaled → a units/2π or UB issue; if integers but globally offset → suspect the 17° offsetdeg or a beam-center error.
- **|Q| consistency:** |Q| from HKL via the reciprocal metric tensor (|Q|² = hᵀG*h, G* built from a*,b*,c*,α*,β*,γ*) must equal 2 sinθ/λ computed from that pixel's detector geometry.
- **Lattice spacing:** spacing between adjacent reconstructed Bragg peaks should equal the reciprocal cell edges (a* ≈ 0.336, c* ≈ 0.0795 Å⁻¹). CDW superlattice satellites should then appear at the expected incommensurate fractions.
- **Cross-check UB vs cell:** confirm (UB)⁻¹ rows reproduce the real-space cell vectors; |UB·(1,0,0)| should equal a*.
- **Independent engine:** feed the same UB, geometry and angles to xrayutilities (or build a dxtbx Experiment from `FormatROD`) and confirm identical HKL.

## Recommendations

1. **Immediately implement** h = (UB)⁻¹·R⁻¹·Q_lab with R = R_ω·R_κ·R_φ, using the OD frame and axis vectors from `FormatROD.py` (omega = (0,−1,0), kappa = (0,−cos 50°, sin 50°), phi = (0,−1,0)). For this single frame κ = φ = 0, so only R_ω matters; use ω ≈ 29.75°. This alone should remove the ~30° error.
2. **Lift the geometry verbatim from `FormatROD.py`** rather than re-deriving signs — port its `_goniometer`, `_beam`, and `_detector` methods, or simply load the frame through dxtbx and call the model accessors. Apply the X1/X2 detector tilts and the X2 beam tilt; apply the software zero corrections additively.
3. **Resolve the unwarp ambiguity first** (Section D tests). If CrysAlisPro's info cursor reports HKL directly for this file, it is a precession layer and you need only the affine plane map — do not run the goniometer math at all.
4. **Validate** with the origin test and 3–5 strong Bragg peaks before trusting diffuse-scattering cuts. If peaks are integer but globally shifted, apply the detector offsetdeg = 17.0 as a vertical-axis detector rotation and re-test.
5. **For production reconstruction**, choose between (a) porting meerkat's rebinning with your own `.par`-based geometry, or (b) exporting to XDS from CrysAlisPro and using meerkat as-is. Option (b) reaches a working result fastest and inherits XDS's well-tested geometry; option (a) keeps you in CrysAlisPro conventions end-to-end.

**Thresholds that change the plan:** if strong Bragg peaks land on integers after adding R → proceed to diffuse cuts. If they remain non-integer by a constant scale → re-examine UB units (2π) and pixel/distance. If rotated by a residual constant angle → suspect a sign error in one rotation axis or the omega zero. If the info cursor shows HKL on the file directly → switch entirely to the affine precession-layer interpretation.

## Caveats
- CrysAlisPro's `.par`/`.img` formats are partly proprietary; the conventions above come from reverse-engineered code (dxtbx `FormatROD.py`, the RIGAKU format specs contributed to dxtbx issue #11) and standard Busing–Levy / kappa-geometry literature, not an official public spec. Treat exact signs as "most-likely" and confirm against known Bragg peaks.
- I could not retrieve meerkat's interior source lines to quote its exact rotation multiplication order and Q sign; its XDS-only nature and `det2lab_xds.py` module are confirmed from README, `setup.py`, the `path_to_XPARM` API and dependency list, but the literal mapping code is unconfirmed (to read it, `pip download meerkat` and unpack the sdist, or `git clone`).
- The meaning of "offsetdeg" 17.0 and how CrysAlisPro composes it with THETA is not publicly documented; treat empirically.
- The unwarp interpretation rests on header inference; verify in CrysAlisPro before committing to a code path.
- `FormatROD.py` only fully supports header version 4.0 and TY5/TY6 compression in its data reader; your file reports header "OD SAPPHIRE 3.0" and TY1 compression, so the *pixel-decoding* path may not parse your exact file without modification — but its **geometry conventions still apply**, and the goniometer/beam/detector construction is what you need to copy.