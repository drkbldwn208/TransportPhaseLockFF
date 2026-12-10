"""Illustrate how a finite-response proportional optical PLL can acquire or slip.

Integrate optical phase in turns (MHz * microseconds). The only startup forcing
is a 0.32 V ramp over 30 µs. After release, the mixer and controller are both
simulated. The delay values explore possible dynamics; none is a measured delay.
"""
from pathlib import Path
import csv
import numpy as np
import matplotlib.pyplot as plt

out_dir = Path(__file__).resolve().parent
detuning_mhz = 0.284         # Early MON-corrected value in ALL0008
tuning_mhz_per_v = 0.93      # External actuator calibration, magnitude
mixer_peak_v = 0.10          # Early CH3 fringe amplitude
gain_v_per_v = 6.9           # Approximate measured late CH4/CH3 gain in ALL0008


def simulate(delay_us, dt_us=0.005, initial_turns=0.2):
    t_us = np.arange(-round(35/dt_us), round(100/dt_us)+1)*dt_us
    turns = np.empty(len(t_us))
    mon_v = np.empty(len(t_us))
    turns[0] = initial_turns
    delay_steps = round(delay_us/dt_us)
    for i, time_us in enumerate(t_us):
        if time_us < 0:
            mon_v[i] = 0.32 * max(0., 1. + time_us/30.)
        else:
            past = max(0, i-delay_steps)
            mon_v[i] = gain_v_per_v*mixer_peak_v*np.sin(2*np.pi*turns[past])
        if i+1 < len(t_us):
            turns[i+1] = turns[i] + dt_us*(detuning_mhz-tuning_mhz_per_v*mon_v[i])
    mixer_v = mixer_peak_v*np.sin(2*np.pi*turns)
    return t_us, turns, mixer_v


def late_metrics(t_us, turns):
    late = t_us >= 50
    return ((turns[-1]-turns[late][0])/(t_us[-1]-t_us[late][0]),
            np.ptp(turns[late]))


if __name__ == '__main__':
    delays_us = [0., 0.60, 0.75]
    fig, axes = plt.subplots(2, 1, figsize=(9.8, 6.1), layout='constrained', sharex=True)
    rows = []
    for delay_us, color in zip(delays_us, ['#246b51','#286fa1','#b35526']):
        t, turns, mixer = simulate(delay_us)
        net_rate_mhz, span = late_metrics(t, turns)
        refined_rate, _ = late_metrics(*simulate(delay_us, dt_us=.0025)[:2])
        # Integer delay steps give the same physical delay at both timesteps.
        assert abs(refined_rate-net_rate_mhz) < .025, 'Check timestep convergence'
        phase_ref = turns[np.argmin(abs(t))]
        axes[0].plot(t,turns-phase_ref,lw=1.4,color=color,label=f'{delay_us:g} µs')
        axes[1].plot(t,mixer,lw=1,color=color,label=f'{delay_us:g} µs')
        rows.append([delay_us, net_rate_mhz, refined_rate, span])
    with (out_dir/'closed_loop_examples.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['assumed_delay_us','mean_winding_MHz','mean_winding_half_timestep_MHz','late_phase_span_turns'])
        w.writerows(rows)
    pull_mhz = gain_v_per_v*mixer_peak_v*tuning_mhz_per_v
    crit_us = 1./(4*np.sqrt(pull_mhz**2-detuning_mhz**2))
    print('Maximum proportional pull [MHz], critical pure delay [µs]',pull_mhz,crit_us)
    print(rows)
    axes[0].set(ylabel='Optical phase from release (turns)',
                title='Same ramp and gain, three assumed loop delays')
    axes[1].set(xlabel='Time from simulated release into proportional control (µs)',
                ylabel='Simulated mixer IF (V)',xlim=(-10,30))
    # Zoom the phase scale to the displayed time window.
    visible=(t>=-10)&(t<=30)
    vv=np.concatenate([line.get_ydata()[visible] for line in axes[0].lines])
    axes[0].set_ylim(min(vv)-.5,max(vv)+.5)
    for ax in axes:
        ax.axvline(0,lw=1,ls=':',color='#555555')
        ax.grid(axis='y',alpha=.2)
        ax.spines[['top','right']].set_visible(False)
    axes[0].legend(title='Assumed total delay',ncol=3,loc='upper left',fontsize=9)
    fig.savefig(out_dir/'closed_loop_examples.png',dpi=165)
