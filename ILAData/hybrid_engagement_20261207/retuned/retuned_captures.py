"""Compare optical mixer fringes and the FALC output characteristic at the retuned lock point."""
from pathlib import Path
import csv
import sys

import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import least_squares

output = Path(__file__).resolve().parent
sys.path.insert(0, str(output.parent))
from driven_phase import count_fringe_pairs, read_channel


def fit_controller(t_us, mixer_v, mon_v, use_limits, fit_mask):
    # Empirical electrical transfer over a short window. The limiting node is unknown.
    def residual(par):
        delay_us, gain, bias_v = par[:3]
        v = gain*np.interp(t_us[fit_mask]-delay_us, t_us, mixer_v) + bias_v
        if use_limits:
            v = np.clip(v, par[3], par[4])
        return v-mon_v[fit_mask]

    start, lower, upper = [.13, 3., .05], [-.3, .1, -1], [.6, 30, 1]
    if use_limits:
        start += [-.28, .19]
        lower += [-2, .01]
        upper += [-.01, 2]
    return least_squares(residual, start, bounds=(lower,upper), loss='soft_l1', f_scale=.025).x


def main():
    fig, axes = plt.subplots(3, 2, figsize=(11.1, 7.8), layout='constrained',
                             width_ratios=[2.3, 1])
    rows = []
    for i, run in enumerate([16,17,18]):
        t, x = read_channel(run, 3)
        t_mon, y = read_channel(run, 4)
        np.testing.assert_allclose(t, t_mon)
        window = (t >= 15) & (t < 40)
        par = fit_controller(t,x,y,True,window)
        delay_us,gain,bias,lo,hi = par
        shifted = np.interp(t-delay_us,t,x)
        unlimited = gain*shifted + bias
        limited_part = np.mean((unlimited[window] < lo) | (unlimited[window] > hi))
        # Compare transfer laws on held-out contiguous 5 µs intervals.
        errors = []
        for limits in [False,True]:
            residuals = []
            for start in range(15,40,5):
                test = (t >= start) & (t < start+5)
                p = fit_controller(t,x,y,limits,window & ~test)
                prediction = p[1]*np.interp(t[test]-p[0],t,x)+p[2]
                if limits:
                    prediction = np.clip(prediction,p[3],p[4])
                residuals.extend(prediction-y[test])
            errors.append(np.sqrt(np.mean(np.square(residuals))))
        rates = [1000*count_fringe_pairs(t,x,a,b)/(b-a) for a,b in [(-100,-40),(15,40),(40,140)]]
        peak_rise = np.quantile(y[(t>=-1)&(t<=4)],.90)-np.median(y[(t>=-100)&(t< -40)])
        rows.append([f'ALL{run:04d}',*rates,peak_rise,gain,bias,lo,hi,limited_part,*errors])
        ax,sc = axes[i]
        ax.plot(t,y,lw=1,color='#225a81',label='CH4  FALC MON')
        ax.plot(t,x,lw=.85,color='#ba5c2f',label='CH3  Mixer IF')
        ax.axvspan(15,40,color='#7b8f70',alpha=.15,lw=0)
        ax.axvline(0,color='#444444',ls=':',lw=1)
        ax.set(xlim=(-105,142),ylim=(-.45,.44),ylabel=f'ALL{run:04}   (V)')
        xx = np.linspace(-.23,.23,200)
        sc.scatter(shifted[window],y[window],s=8,color='#236184',alpha=.40,linewidths=0)
        sc.plot(xx,np.clip(gain*xx+bias,lo,hi),color='#9b4524',lw=2)
        sc.set(xlim=(-.24,.24),ylim=(-.43,.36),ylabel='MON (V)')
        if i == 0:
            ax.set_title('Engagement at the retuned frequency lock point')
            ax.legend(fontsize=8,loc='lower left',ncol=2)
            sc.set_title('CH4 vs. CH3 in shaded window')
        if i == 2:
            ax.set_xlabel('Time relative to rising MON trigger (µs)')
            sc.set_xlabel('Time-aligned mixer IF (V)')
        for panel in [ax,sc]:
            panel.spines[['top','right']].set_visible(False)
            panel.grid(axis='y',alpha=.16)
    fig.savefig(output/'retuned_engagement.png',dpi=155)
    with (output/'measurements.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['capture','early_pair_rate_kHz','transition_pair_rate_kHz','late_pair_rate_kHz','MON_rise_V','central_gain_V_per_V','bias_V','lower_limit_V','upper_limit_V','model_limited_fraction','heldout_linear_rms_V','heldout_clipped_rms_V'])
        writer.writerows(rows)
    print(np.round(np.array([r[1:] for r in rows]),3))


if __name__ == '__main__':
    main()
