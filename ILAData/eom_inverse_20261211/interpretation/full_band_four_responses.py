"""Physical response of the intermediate electrode and the December 11 inverse candidate.

The optical sweep divides the mixer-derived FM by the simultaneous drive voltage.
The electrical candidate uses the same IN1/OUT1 connectors as the loop. Its
measured bypass delay (220 ns, including the clocked path) is included once.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import numpy as np
import pandas as pd
from scipy.signal import sosfreqz

OUT = Path(__file__).resolve().parent
DATA = OUT.parent
CORRECTION_RATE_HZ = 31.25e6
ADC_RATE_HZ = 125e6
RP_DELAY_S = 220e-9


def controller_gain(frequency_hz, sos):
    """Voltage ratio OUT1/IN1, with unity analog bypass amplitude assumed."""
    q = sosfreqz(sos, worN=frequency_hz, fs=CORRECTION_RATE_HZ)[1]
    average_and_hold = (np.sinc(frequency_hz/CORRECTION_RATE_HZ)
                        / np.sinc(frequency_hz/ADC_RATE_HZ))**2
    digital_gain = 1 + average_and_hold*(q-1)
    return digital_gain * np.exp(-2j*np.pi*frequency_hz*RP_DELAY_S)


def draw_curve(ax, frequency_hz, gain, label, color):
    x_khz = frequency_hz/1000
    ax[0].plot(x_khz, abs(gain), color=color, linewidth=1.7, label=label, zorder=3)
    deg = np.angle(gain, deg=True)
    # Display the conventional principal phase and break the line at a 360° wrap.
    breaks = np.where(abs(np.diff(deg)) > 180)[0]+1
    ax[1].plot(np.insert(x_khz,breaks,np.nan), np.insert(deg,breaks,np.nan),
               color=color, linewidth=1.5, zorder=3)


def draw_samples(ax, frequency_hz, gain, **styles):
    ax[0].scatter(frequency_hz/1000, abs(gain), **styles)
    ax[1].scatter(frequency_hz/1000, np.angle(gain,deg=True), **styles)


def main():
    clips = pd.read_csv(DATA/"raw/optical_bypass_20261211_160639_562998.csv")
    clips = clips.loc[clips.valid & clips["flags"].fillna("").eq("")].copy()
    clips["rounded_hz"] = clips.frequency_hz.round().astype(int)
    clips["fm"] = (clips.fm_real_hz_per_v + 1j*clips.fm_imag_hz_per_v)/1e6
    stats = clips.groupby("rounded_hz").fm.agg(["mean","count"])
    mean = stats.loc[stats["count"]>=3,"mean"]
    local = pd.read_csv(DATA/"fit/local_fit_curves.csv")
    sos = pd.read_csv(DATA/"inverse_sos.csv").to_numpy()
    sim = pd.read_csv(DATA/"rtl/rtl_response.csv")
    f_sim = sim.frequency_hz.to_numpy()
    sim_gain = (sim.simulated_real+1j*sim.simulated_imag).to_numpy()
    sim_gain *= np.exp(-2j*np.pi*f_sim*RP_DELAY_S)  # RTL transfer had matched bypass removed

    # Where local fits overlap, select one model. Unfitted intervals remain blank.
    use_ranges = {"50":(30,67), "low":(67,99), "175":(151,191),
                  "cluster":(192,251), "298":(280,311), "325":(311,349),
                  "400":(355,450), "550_detail":(503,582), "850":(805,900)}
    fig, ax = plt.subplots(2,3,figsize=(15.5,6.4),sharex=True,
                           gridspec_kw={"hspace":0.18,"wspace":0.16})
    fig.subplots_adjust(left=.065,right=.986,top=.831,bottom=.18)
    meas_col, usual_col, ctrl_col, eq_col, sim_col = "#747d88","#174773","#00796f","#2c61a3","#c2580b"
    draw_samples(ax[:,0],mean.index.to_numpy(),mean.to_numpy(),
                 label="Measured FM (complex repeat mean)",s=8,c=meas_col,alpha=.48,linewidths=0)
    f_plot = np.arange(30000.,900001.,50.)
    draw_curve(ax[:,1],f_plot,controller_gain(f_plot,sos),"Inverse with RP delay",ctrl_col)
    for j,(name,(flo,fhi)) in enumerate(use_ranges.items()):
        rows=local.loc[local.band.eq(name) & local.frequency_hz.between(1000*flo,1000*fhi)]
        f=rows.frequency_hz.to_numpy()
        h=(rows.fit_real_MHz_V+1j*rows.fit_imag_MHz_V).to_numpy()
        draw_curve(ax[:,0],f,h,"Complex fit" if j==0 else None,usual_col)
        draw_curve(ax[:,2],f,h*controller_gain(f,sos),"Fitted plant × inverse" if j==0 else None,eq_col)

        # Compute a physical composite at the actual clocked simulation tones.
        # Thin only for display, with all tones included in the RTL CSV.
        pick=np.flatnonzero((f_sim>=f[0]) & (f_sim<=f[-1]))
        pick=pick[::max(1,int(np.ceil(len(pick)/26)))]
        draw_samples(ax[:,2],f_sim[pick],np.interp(f_sim[pick],f,h)*sim_gain[pick],
                     label="Fitted plant × clocked RTL" if j==0 else None,s=15,
                     facecolors="none",edgecolors=sim_col,linewidths=.83,zorder=4)
    limits=[(.04,8.5),(.09,3.3),(.04,8.5)]
    titles=["Optical FM actuator","Inverse controller","Compensated optical FM actuator"]
    ticks1=[.05,.1,.2,.5,1,2,5]; ticks2=[.1,.2,.5,1,2,3]
    for j in range(3):
        ax[0,j].set_title(titles[j],fontsize=14,pad=8,weight="semibold")
        ax[0,j].set_yscale("log")
        ax[0,j].set_ylim(*limits[j])
        ax[0,j].yaxis.set_major_locator(FixedLocator(ticks2 if j==1 else ticks1))
        ax[0,j].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f"{x:g}"))
        ax[1,j].set(xlim=(30,900), ylim=(-185,185), yticks=[-180,-90,0,90,180],
                    xlabel="Frequency (kHz)", xticks=[50,200,400,600,800])
        for panel in ax[:,j]:
            panel.grid(True,color="#cad0d6",alpha=.65,linewidth=.6)
            panel.spines[["top","right"]].set_visible(False)
        ax[0,j].set_ylabel("Voltage gain (V/V)" if j==1 else "FM gain (MHz/V)")
        ax[1,j].set_ylabel("Phase (degrees)")
        ax[0,j].legend(loc="lower right",fontsize=8,framealpha=.94)
    fig.suptitle("Measured optical plant, fitted response and the 18-mode inverse",x=.065,ha="left",y=.976,fontsize=19)
    fig.text(.065,.88,"30–900 kHz   •   Absolute gains and wrapped phase   •   Left and right share the same optical gain scale",fontsize=11.4)
    fig.text(.065,.070,"Gray dots average at least three valid captures. Lines cover local fit windows. Each simulation marker uses the same optical fit.",fontsize=10)
    fig.text(.065,.033,"The center and right columns include the 220 ns RP bypass delay once. The measured left column runs from preamp input voltage to optical FM; FALC gain is external.",fontsize=10)
    fig.savefig(OUT/"full_band_four_responses.png",dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main()
