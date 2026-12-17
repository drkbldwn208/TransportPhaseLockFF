"""Synthetic shots with known phase, control metadata and atom yield."""
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import json
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python_scripts"))
import transport_optimization as opt


class OptimizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.settings = opt.settings_table(phase_words=(0, -256, -512))
        self.candidate = "P560_I8_Ph0"
        self.plan = opt.trial_plan(self.settings, ["C", self.candidate], blocks=4)
        self.plan.shot_id = [f"shot_{n}" for n in range(len(self.plan))]
        self.plan.lock_ok = 1
        self.plan.n_out = np.where(self.plan.setting == "C", 100., 110.)

    def read(self):
        path = self.path / "shots.csv"
        self.plan.to_csv(path, index=False)
        return opt.read_shots(path, self.settings)

    def test_readback(self):
        def gpio(x, y):
            return SimpleNamespace(read={0:x, 8:y}.__getitem__)
        ol = SimpleNamespace(axi_gpio_0=gpio(185685333, 0), axi_gpio_7=gpio(1, 0),
                             axi_gpio_1=gpio(65536-800, 65536-8), axi_gpio_2=gpio(0,14),
                             axi_gpio_4=gpio(1,0), axi_gpio_14=gpio(10<<16,0))
        self.assertEqual(self.settings.loc["A"].to_dict(),
                         {k:opt.applied_settings(ol)[k] for k in self.settings.columns})

    def test_measured_and_bypass(self):
        f, loops = opt.read_loops()
        fc, pm, gm, peak = opt.margins(f, loops[0])
        np.testing.assert_allclose([fc, pm, gm, peak], [119.76,18.15,1.99,15.08], atol=.10)
        tbl = opt.prior_table(self.settings)
        np.testing.assert_allclose(tbl.loc[["A","B","C"],"pm_deg"], pm)
        self.assertFalse(tbl.loc["C","screen"])
        self.assertTrue(tbl.loc[self.candidate,"screen"])
        self.assertGreater(tbl.loc["P720_I8_Ph512","pm_deg"], tbl.loc["P720_I8_Ph0","pm_deg"])
        self.assertTrue(np.isnan(tbl.loc["A","prior_db"]))

    def test_real_file_format_and_frequency_windows(self):
        fs = opt.FS_HZ
        t = np.arange(round(.190*fs))/fs
        phase = .10*np.sin(2*np.pi*30e3*t) + .025*np.cos(2*np.pi*150e3*t)
        step = 2*np.pi / 2**22
        meta = dict(self.settings.loc["C"].to_dict(),loop_enabled=1,integrator_reset=0)
        data = dict(phase_code=np.rint(phase/step).astype("<i4"), sample_rate_hz=fs,
                    rad_per_code=step, first_sample_s=191e-9, settings_json=json.dumps(meta),
                    shot_id="s")
        path = self.path/"phase.npz"
        np.savez(path, **data)
        m, _, _ = opt.phase_metrics(path,"s",expected=self.settings.loc["C"].to_dict())
        self.assertAlmostEqual(m["trap_var"],.10**2/2, places=7)
        self.assertAlmostEqual(m["bump_var"],.025**2/2, places=7)
        m, _, _ = opt.phase_metrics(path,"s",((0.,.095,10e3,20e3),(.095,.190,20e3,40e3)))
        self.assertAlmostEqual(m["trap_var"],.10**2/4,places=7)
        with self.assertRaisesRegex(ValueError,"different shot"):
            opt.phase_metrics(path,"other")
        with self.assertRaisesRegex(ValueError,"reference"):
            opt.phase_metrics(path,"s",expected=self.settings.loc["A"].to_dict())
        with self.assertRaisesRegex(ValueError,"length"):
            opt.phase_metrics(path,"s",((0,.191,10e3,50e3),))

    def test_pairing_and_veto(self):
        shots = self.read()
        test = shots.setting == self.candidate
        shots["trap_var"] = np.where(test,.5,1.)
        shots["upper_var"] = shots["bump_var"] = 1.
        table = opt.prior_table(self.settings)
        result = opt.rank_next(table, shots).loc[self.candidate]
        self.assertAlmostEqual(result.atoms_pct,10)
        self.assertAlmostEqual(result.trap_db,-3.01029996)
        self.assertGreater(result.score,0)
        self.assertEqual(result.state,"confirm")
        shots.loc[test,"upper_var"] = 2.1
        self.assertEqual(opt.rank_next(table, shots).loc[self.candidate,"state"],"review peaking")
        index = shots.index[test][0]
        shots.loc[index,["atoms","lock_ok"]] = [0,0]
        veto = opt.rank_next(table,shots).loc[self.candidate]
        self.assertLess(veto.atoms_pct,0)
        self.assertTrue(np.isnan(veto.next_score))
        self.assertEqual(veto.state,"lost lock")

    def test_plan_and_h5(self):
        import h5py
        self.plan.loc[0,"h5"] = "shot_0.h5"
        self.plan.loc[0,"n_out"] = np.nan
        with h5py.File(self.path / "shot_0.h5","w") as file:
            file[opt.ATOM_KEY] = 1234.
        self.assertEqual(self.read().iloc[0].atoms,1234.)
        self.plan.loc[1,"kp"] = -18
        with self.assertRaisesRegex(ValueError,"settings"):
            self.read()
        with self.assertRaisesRegex(ValueError,"control"):
            opt.paired_results(pd.DataFrame(dict(setting=["A"],atoms=[1],block=[1])),"C")


if __name__=="__main__":
    unittest.main()
