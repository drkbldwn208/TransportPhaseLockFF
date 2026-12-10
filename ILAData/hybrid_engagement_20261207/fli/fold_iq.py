"""Does optical phase become quiet at a preferred point of the slow DAC hold?

The I/Q and discriminator share a clock. At D2 the slow estimate updates every
256 recorded I/Q samples. Capture and scope epochs are independent. Arbitrary
offset phase below cannot be identified with an electrical edge or midpoint.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import maximum_filter1d, minimum_filter1d

out = Path(__file__).resolve().parent
downloads = Path.home() / "Downloads"
bins = 16
holds_per_group = 256  # maintain correlations over 1.067 ms in the null
rng = np.random.default_rng(4014)
results = []
fig, axes = plt.subplots(1,2,figsize=(9.1,3.4),layout="constrained")


def phase_profile(mask):
    by_epoch = mask.reshape(-1, holds_per_group, bins).mean(axis=1) * 100
    prob_pct = by_epoch.mean(axis=0)
    # Randomize the relative clock origin between long contiguous groups.
    # Frequency of a preferred phase is tested, irrespective of its location.
    peak_to_peak_null = []
    for _ in range(50):
        shift = rng.integers(0,bins,size=(100,len(by_epoch),1))
        shifted = by_epoch[np.arange(len(by_epoch))[None,:,None],
                           (shift+np.arange(bins)) % bins]
        peak_to_peak_null.extend(np.ptp(shifted.mean(axis=1),axis=1))
    null = np.array(peak_to_peak_null)
    return prob_pct, np.quantile(null,.95), (1+np.sum(null>=np.ptp(prob_pct)))/(1+len(null))


for ax, (setting,stamp) in zip(axes,[("P only","202558"),("FLI 9","205759")]):
    path = next(downloads.glob(f"ScopeCaptureMatchedSettings*_{stamp}_*.npz"))
    with np.load(path) as data:
        z = data["i_adc_counts"].astype("complex64")
        z.imag = data["q_adc_counts"]
        fs = float(data["sample_rate_hz"])
    samples_per_hold = round(fs/240e3)
    assert samples_per_hold == 256
    pref = np.angle(np.mean(z/abs(z), dtype="complex128"))
    phase = np.empty(len(z),dtype="float64")
    phase[0] = np.angle(z[0])
    steps = np.angle(z[1:]*z[:-1].conj())
    assert np.max(abs(steps)) < 1
    phase[1:] = phase[0] + np.cumsum(steps,dtype='float64')
    # Check both unwrapped span and closeness to the preferred optical phase.
    # A full-I/Q scope-equivalent quiet interval can distinguish a slow drift
    # from a fast fringe traversing the same voltage twice.
    n_holds = ((len(z)//samples_per_hold-2)//holds_per_group)*holds_per_group
    index = samples_per_hold + np.arange(bins*n_holds)*(samples_per_hold//bins)
    for us in (.8,1.6,3.0):
        count = 2*round(us*fs/2e6)+1
        lo = minimum_filter1d(phase,size=count)[index]
        hi = maximum_filter1d(phase,size=count)[index]
        branch = pref + 2*np.pi*np.rint(((lo+hi)/2-pref)/(2*np.pi))
        for name,valid in [("span below 0.25 turn", hi-lo<np.pi/2),
                           ("within 0.22 rad of preferred", np.maximum(hi-branch,branch-lo)<.22),
                           ("within 0.35 rad of preferred", np.maximum(hi-branch,branch-lo)<.35)]:
            prob, limit, p = phase_profile(valid)
            results.append([setting,us,name,prob.mean(),prob.min(),prob.max(),limit,p])
            if us==1.6 and (name.startswith("span") or "0.35" in name):
                ax.plot(np.arange(bins+1)*samples_per_hold/fs*1e6/bins,
                        np.r_[prob,prob[0]],"o-",ms=3,label=name)
    ax.set(title=setting,xlabel="Time modulo one update (µs, arbitrary origin)")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=.22)
axes[0].set_ylabel("Fraction of 1.6 µs intervals (%)")
axes[1].legend(frameon=False,fontsize=8)
fig.savefig(out/"quiet_iq_vs_update.png",dpi=170)
with (out/"quiet_iq_vs_update.csv").open("w",newline="") as f:
    w = csv.writer(f)
    w.writerow(["setting","duration_us","quiet_criterion","mean_pct","min_pct","max_pct",
                "null_95pct_peak_to_peak_percentage_points","null_p_peak_to_peak"])
    w.writerows(results)
for row in results:
    print(*row[:3],*[round(x,4) for x in row[3:]])
