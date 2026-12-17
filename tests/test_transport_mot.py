"""Offline checks of PIXIS positions, drift interpolation and MOT calibration."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import h5py
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python_scripts"))
import transport_optimization as opt


class TransportDriftTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.settings = opt.settings_table()

    def read_plan(self, plan):
        plan["shot_id"] = [f"shot_{i}" for i in range(len(plan))]
        plan["lock_ok"] = 1
        path = self.folder / "shots.csv"
        plan.to_csv(path, index=False)
        return opt.read_shots(path, self.settings)

    def test_camera_fit_quality_keeps_atom_counts(self):
        plan = opt.trial_plan(self.settings, ["C"], blocks=3)
        for i, width_um in enumerate([42., -10., 7062.]):
            plan.loc[i, "h5"] = f"shot_{i}.h5"
            with h5py.File(self.folder / plan.loc[i, "h5"], "w") as f:
                f.create_group("/data/_shot_timing").attrs["run_start_unix"] = 1700000000.5 + i
                cam = f.create_group("/data/PIXISCam/analysis")
                cam.attrs["status"] = "completed"
                cam.attrs["eff_pixel_size"] = 2.e-6
                cam["roi_position"], cam["roi_size"] = [250, 650], [120, 120]
                cam["x_center_um"], cam["y_center_um"] = 664., 1434.
                cam["x_sigma_um"], cam["y_sigma_um"] = width_um, 40.
                cam["n_atoms_noFit"] = 40000. + i
        shots = self.read_plan(plan)
        np.testing.assert_allclose(shots.time_s, 1700000000.5 + np.arange(3), rtol=0)
        self.assertEqual(shots.loc[0, ["x_center_um", "y_center_um"]].tolist(), [664, 1434])
        self.assertEqual(shots.position_ok.tolist(), [True, False, False])
        self.assertEqual(shots.atoms.tolist(), [40000, 40001, 40002])

    def test_uneven_timing_and_atom_loss(self):
        plan = opt.trial_plan(self.settings, ["C", "B"], blocks=2, bracket="C")
        plan["time_s"] = [0, 10, 40, 100, 130, 140]
        plan["n_out"] = [100, 110, 140, 100, 0, 140]
        shots = self.read_plan(plan)
        shots["trap_var"] = [1, 2, 5, 1, 2, 5]
        pairs = opt.paired_results(shots, "C")
        np.testing.assert_allclose(pairs.weight_after, [.25, .75])
        np.testing.assert_allclose(pairs.atoms_ref, [110, 130])
        np.testing.assert_allclose(pairs.atoms_pct, [0, -100*130/120])
        np.testing.assert_allclose(pairs.trap_db, [0, 10*np.log10(.5)])
        for bad in (shots.drop(2), shots.assign(time_s=[0, 50, 40, 100, 130, 140]),
                    shots.assign(time_s=[0, 10, 400, 500, 530, 540])):
            with self.subTest(times=bad.time_s.tolist()), self.assertRaises(ValueError):
                opt.paired_results(bad, "C")

    def synthetic_scan(self, curvature=0.):
        plan = opt.mot_scan_plan(self.settings, blocks=6, step_khz=5.)
        plan["time_s"] = 23.*np.arange(len(plan))
        # Nominal trials carry a small uncommanded drift absent from the CSV.
        true_khz = plan.mot_offset_khz.copy()
        nominal = plan.role.eq("test") & true_khz.eq(0)
        self.assertEqual(nominal.sum(), 6)
        true_khz.loc[nominal] = [.5, -.5]*3
        plan["x_center_um"] = 664. + .2*true_khz
        plan["y_center_um"] = 1434. - .4*true_khz
        plan["n_out"] = 40000*(1 + (2.5*true_khz + curvature*true_khz**2)/100)
        return self.read_plan(plan)

    def test_mot_nominal_holdouts_and_applied_offsets(self):
        model, held = opt.calibrate_mot(self.synthetic_scan())
        np.testing.assert_allclose(model["motion"], [.2, -.4])
        self.assertAlmostEqual(model["linear"], 2.5)
        applied = held.mot_offset_khz.ne(0)
        np.testing.assert_allclose(held.inferred_khz[applied], held.mot_offset_khz[applied])
        np.testing.assert_allclose(held.inferred_khz[~applied], [.5, -.5]*3)
        self.assertAlmostEqual(model["nominal_rms_pct"], 1.25)
        self.assertAlmostEqual(model["corrected_rms_pct"], 0.)
        self.assertTrue(model["usable"])

    def test_mot_curvature_rejects_linear_correction(self):
        model, _ = opt.calibrate_mot(self.synthetic_scan(curvature=.35))
        self.assertAlmostEqual(model["curvature"], .35)
        self.assertFalse(model["usable"])

    def test_gain_pilot_and_position_fallback(self):
        model, _ = opt.calibrate_mot(self.synthetic_scan())
        candidate = "P560_I8_Ph0"
        comparison = opt.trial_plan(self.settings, ["A","B","C"], blocks=1, bracket="B")
        tuning = opt.trial_plan(self.settings, ["C",candidate], blocks=4,
                                first_block=2, bracket="C")
        plan = pd.concat([comparison, tuning], ignore_index=True)
        plan["time_s"] = 23.*np.arange(len(plan))
        test = plan.setting == candidate
        delta_khz = np.zeros(len(plan))
        delta_khz[test] = [-1., 1., -1., 2.]
        plan["n_out"] = 40000*(1 + .08*test + .025*delta_khz)
        plan["x_center_um"] = 664. + .2*delta_khz
        plan["y_center_um"] = 1434. - .4*delta_khz
        shots = self.read_plan(plan)
        priors = opt.prior_table(self.settings)
        def result(model):
            return opt.rank_next(priors, shots, mot_model=model).loc[candidate]
        self.assertAlmostEqual(result(None).score_atoms_pct, 8.625)
        self.assertAlmostEqual(result(model).score_atoms_pct, 8.)
        shots.loc[test, "y_center_um"] -= 2.
        self.assertFalse(result(model).position_used)
        self.assertAlmostEqual(result(model).score_atoms_pct, 8.625)
        shots.loc[test, "y_center_um"] += 2.
        shots.loc[shots.index[test][0], ["atoms","position_ok"]] = [0.,False]
        self.assertLess(result(model).score_atoms_pct, 0)
        self.assertFalse(result(model).position_used)
        with self.assertRaisesRegex(ValueError,"validated"):
            result(dict(model, usable=False))
        with self.assertRaisesRegex(ValueError,"calibration"):
            opt.rank_next(priors, self.synthetic_scan())


if __name__ == "__main__":
    unittest.main()
