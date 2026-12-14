"""Apply the frozen Dec 11 inverse to the earlier optical sweep on shared measured frequencies."""
from pathlib import Path
from hashlib import sha256
import sys
import numpy as np
import pandas as pd
from scipy.signal import sosfreqz
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
root = out.parent
sys.path.insert(0, str(root))
from design_inverse import background, scan

train,_ = scan()
baseline,_,_ = background(train.index.to_numpy(), train.to_numpy())
sos_file = root/'inverse_sos.csv'
sos = pd.read_csv(sos_file).to_numpy()
digest=sha256(sos_file.read_bytes()).hexdigest()
rng = np.random.default_rng(29)

def complex_repeats(file, last_good_hz):
    d = pd.read_csv(file)
    d['f_hz'] = d.frequency_hz.round().astype(int)
    d = d[d.valid & d.f_hz.le(last_good_hz)].copy()
    arrays = {k: np.full((len(d.f_hz.unique()),4),np.nan) for k in ['fm_real_hz_per_v','fm_imag_hz_per_v']}
    hz = np.sort(d.f_hz.unique())
    idx = np.searchsorted(hz,d.f_hz)
    for col,a in arrays.items():
        a[idx,d['repeat'].to_numpy()-1] = d[col]
    z = 1e-6*(arrays['fm_real_hz_per_v'] + 1j*arrays['fm_imag_hz_per_v'])
    counts = np.isfinite(z).sum(axis=1)
    mean = np.nanmean(z,axis=1)
    scatter = np.sqrt(np.nansum(abs(z-mean[:,None])**2,axis=1)/(counts*np.maximum(counts-1,1)))
    good = (counts>=3)&(np.isfinite(mean))
    return hz[good],z[good],scatter[good]

f_old,z_old,s_old = complex_repeats(next((root.parent/'eom_sweep_20261210').glob('optical_bypass_*.csv')),584999)
f_new,z_new,s_new = complex_repeats(next((root/'raw').glob('*.csv')),int(1e6))
f,io,inew = np.intersect1d(f_old,f_new,return_indices=True)
yo=np.nanmean(z_old[io],axis=1)
yn=np.nanmean(z_new[inew],axis=1)
data = [('Dec10',yo,z_old[io],s_old[io]),('Dec11',yn,z_new[inew],s_new[inew])]
target = baseline(f)
fs_hz = 31.25e6
_,e = sosfreqz(sos,worN=f,fs=fs_hz)
box = (np.sinc(f/fs_hz)/np.sinc(f/(4*fs_hz)))**2
eq=1+box*(e-1)
bands = [(65,100),(155,185),(205,215),(207,214),(219,230),(288,305),(515,570)]
rows=[]
for lo,hi in bands:
    band=(f>=lo*1e3)&(f<=hi*1e3)
    for date,mean,repeats,sem in data:
        before = mean[band]/target[band]
        after = before*eq[band]
        idx = np.argmax(abs(after))
        phase_good = abs(mean[band])>3*sem[band]
        # Fixed-frequency uncertainty at the old/new maximum (different after multiplying by EQ).
        # Percentile interval of 4-repeat empirical resampling; excludes model spread and drift.
        zz = repeats[band][idx,:]
        zz = zz[np.isfinite(zz)]
        indices = rng.integers(len(zz),size=(2000,len(zz)))
        at_peak = np.mean(zz[indices],axis=1)/target[band][idx]*eq[band][idx]
        rms_deg = lambda x: np.sqrt(np.mean(np.angle(x[phase_good],deg=True)**2))
        db = lambda h: 20*np.log10(abs(h))
        rows.append(dict(start_kHz=lo,end_kHz=hi,date=date,n_measured=len(after),
              n_above_3SEM=int(phase_good.sum()),before_peak_dB=np.max(db(before)),after_peak_dB=np.max(db(after)),
              after_peak_kHz=f[band][idx]/1e3,after_peak_fixed_point_boot_p05_dB=np.percentile(db(at_peak),5),
              after_peak_fixed_point_boot_p95_dB=np.percentile(db(at_peak),95),
              before_min_dB=np.min(db(before)),after_min_dB=np.min(db(after)),
              before_RMS_magnitude_error_dB=np.sqrt(np.mean(db(before)**2)),
              after_RMS_magnitude_error_dB=np.sqrt(np.mean(db(after)**2)),before_RMS_phase_deg=rms_deg(before),
              after_RMS_phase_deg=rms_deg(after)))
summary = pd.DataFrame(rows)
summary.to_csv(out/'previous_day_inverse_test.csv',index=False,float_format='%.7g')
point = pd.DataFrame({'frequency_hz':f,'correction_gain_dB':20*np.log10(abs(eq)),'correction_deg':np.angle(eq,deg=True)})
for name,mean,repeats,sem in data:
    raw=mean/target
    after=raw*eq
    point[f'{name}_before_dB']=20*np.log10(abs(raw))
    point[f'{name}_after_dB']=20*np.log10(abs(after))
    point[f'{name}_after_phase_deg']=np.angle(after,deg=True)
point.to_csv(out/'previous_day_inverse_points.csv',index=False,float_format='%.7g')
print('coefficients sha256',digest)
print(summary[['date','start_kHz','end_kHz','n_measured','before_peak_dB','after_peak_dB','after_peak_kHz','after_peak_fixed_point_boot_p05_dB','after_peak_fixed_point_boot_p95_dB','before_RMS_magnitude_error_dB','after_RMS_magnitude_error_dB','before_RMS_phase_deg','after_RMS_phase_deg']].round(2).to_string(index=False))

fig,axs=plt.subplots(2,3,figsize=(12.1,6.1),layout='constrained',sharex='col')
for ax,(lo,hi) in zip(axs.T,[(155,185),(205,230),(288,305)]):
    keep=(f>=lo*1000)&(f<=hi*1000)
    for name,color in [('Dec10','#a55325'),('Dec11','#165775')]:
        X=point.loc[keep,'frequency_hz']/1e3
        ax[0].plot(X,point.loc[keep,f'{name}_after_dB'],'.',color=color,ms=4,label=name)
        ax[1].plot(X,point.loc[keep,f'{name}_after_phase_deg'],'.',color=color,ms=4)
    ax[0].plot(X,point.loc[keep,'Dec10_before_dB'],'+',c='0.60',ms=3,label='Dec 10 bypass')
    for a in ax:a.grid(alpha=.2);a.axhline(0,color='0.5',lw=.7)
    ax[0].set_title(f'{lo}–{hi} kHz'); ax[1].set_xlabel('Frequency (kHz)')
axs[0,0].set_ylabel('Relative gain (dB)');axs[1,0].set_ylabel('Corrected phase (degrees)')
axs[0,0].legend(fontsize=8)
fig.suptitle('Same frozen inverse applied to two measured days\nShared valid frequencies; complex gain relative to the Dec 11 smooth optical background')
fig.savefig(out/'previous_day_inverse.png',dpi=155);plt.close(fig)

# Independent high-resolution points as well: the old grid interlaces the new grid
# through the main cluster. Checking the old sweep without intersecting the grids
# can catch a narrow residual that a point-by-point comparison would miss.
old_mean = np.nanmean(z_old,axis=1)
_,core_old = sosfreqz(sos, worN=f_old, fs=fs_hz)
box_old = (np.sinc(f_old/fs_hz)/np.sinc(f_old/(4*fs_hz)))**2
after_old = old_mean / baseline(f_old) * (1+box_old*(core_old-1))
before_old = old_mean / baseline(f_old)
all_ranges = []
for lo,hi in bands:
    use = (f_old>=lo*1e3) & (f_old<=hi*1e3)
    top = np.argmax(abs(after_old[use]))
    all_ranges.append(dict(start_kHz=lo,end_kHz=hi,n_measured=use.sum(),
       n_frequencies_absent_Dec11=sum(~np.isin(f_old[use],f_new)),
       before_peak_dB=max(20*np.log10(abs(before_old[use]))),
       after_peak_dB=max(20*np.log10(abs(after_old[use]))),
       after_peak_kHz=f_old[use][top]*1e-3))
all_ranges=pd.DataFrame(all_ranges)
all_ranges.to_csv(out/'previous_day_all_frequencies.csv',index=False,float_format='%.7g')
print(all_ranges.round(2).to_string(index=False))
