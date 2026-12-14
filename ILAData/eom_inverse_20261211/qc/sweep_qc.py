"""Check repeat scatter, high-frequency coverage and day-to-day repeatability of measured FM/V."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
raw_file = next((out.parent / 'raw').glob('*.csv'))
old_file = next((out.parent.parent / 'eom_sweep_20261210').glob('optical_bypass_*.csv'))


def summarize(raw):
    raw = raw.copy()
    raw['frequency_hz'] = raw.frequency_hz.round().astype(int)
    raw['gain'] = (raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v) / 1e6
    rows = []
    for f, group in raw.groupby('frequency_hz'):
        z = group.loc[group.valid, 'gain'].to_numpy()
        mean = np.mean(z) if len(z) else complex(np.nan, np.nan)
        # SEM in complex plane (quadrature standard errors added in quadrature).
        sem = np.sqrt(np.sum(abs(z - mean)**2)/(len(z)*(len(z)-1))) if len(z)>1 else np.nan
        rows.append((f, len(group), len(z), mean.real, mean.imag, abs(mean), np.angle(mean, deg=True), sem))
    return pd.DataFrame(rows, columns=['frequency_hz','n_recorded','n_valid','real_MHz_per_V','imag_MHz_per_V',
            'gain_MHz_per_V','phase_deg','sem_MHz_per_V']).set_index('frequency_hz')


raw = pd.read_csv(raw_file)
new = summarize(raw)
new.to_csv(out / 'frequency_quality.csv')
old_raw = pd.read_csv(old_file)
old = summarize(old_raw[old_raw.frequency_hz.round()<585000])
# Compare only directly sampled points in both scans (no interpolation).
common = new.join(old, how='inner', lsuffix='_new', rsuffix='_old')
na = common.real_MHz_per_V_new + 1j*common.imag_MHz_per_V_new
oa = common.real_MHz_per_V_old + 1j*common.imag_MHz_per_V_old
valid = ((common.n_valid_new>=3) & (common.n_valid_old>=3) &
         (abs(na)>3*common.sem_MHz_per_V_new) & (abs(oa)>3*common.sem_MHz_per_V_old))
ratio = na[valid]/oa[valid]
bands = [(50,105),(155,185),(205,215),(216,230),(288,307),(315,440),(515,580)]
rows = []
for lo,hi in bands:
    band = ratio.loc[lo*1000:hi*1000]
    db = 20*np.log10(abs(band))
    deg = np.angle(band,deg=True)
    rows.append((lo,hi,len(band),*np.percentile(db,[10,50,90]),*np.percentile(deg,[10,50,90])))
compare = pd.DataFrame(rows, columns=['band_start_kHz','band_end_kHz','shared_freqs','p10_gain_change_dB','median_gain_change_dB','p90_gain_change_dB','p10_phase_change_deg','median_phase_change_deg','p90_phase_change_deg'])
compare.to_csv(out / 'day_comparison.csv',index=False)

# Relative horizontal displacement of densely measured reproducible response; estimate a single
# complex scale as nuisance and interpolate the newer data onto the old frequency grid. A drift
# of different poles in opposite directions cannot be summarized by this one-parameter test.
def displacement(old_data,new_data,lo,hi):
    q = old_data.loc[lo:hi].query('n_valid>=3')
    ref = new_data.loc[lo-500:hi+500].query('n_valid>=3')
    freq = q.index.to_numpy()
    a = q.real_MHz_per_V.to_numpy() + 1j*q.imag_MHz_per_V.to_numpy()
    b = ref.real_MHz_per_V.to_numpy() + 1j*ref.imag_MHz_per_V.to_numpy()
    w = 1/(q.sem_MHz_per_V.to_numpy()**2 + np.median(ref.sem_MHz_per_V)**2 + 0.04**2)
    def err(delta):
        at_shift = np.interp(freq + delta,ref.index,b)
        scale=np.vdot(a*w,at_shift)/np.vdot(a*w,a)
        return np.sum(w*abs(at_shift-scale*a)**2)/np.sum(w)
    return minimize_scalar(err, bounds=(-500,500), method='bounded').x
align=[]
for lo,hi in [(206000,214000),(294500,301000)]:
    shift=displacement(old,new,lo,hi)
    align.append((lo,hi,shift))
pd.DataFrame(align,columns=['low_Hz','high_Hz','new_minus_old_frequency_registration_Hz']).to_csv(out/'alignment.csv',index=False)

fig, ax = plt.subplots(3, 1, sharex=True, figsize=(11,8), layout='constrained',
                        gridspec_kw={'height_ratios':[1.6,1.15,0.68]})
col='#175872'
for n,g in new.groupby(new.n_valid.ge(3)):
    f = g.index/1e3
    good = g.n_valid>0
    ax[0].errorbar(f[good],g.loc[good,'gain_MHz_per_V'],yerr=g.loc[good,'sem_MHz_per_V'],fmt='.',ms=2.6,elinewidth=0.5,alpha=.6 if n else .8,color=col if n else '#b25020',label='≥3 valid' if n else '1–2 valid')
    ax[1].plot(f[good],g.loc[good,'phase_deg'],'.',ms=2.6,alpha=.7,color=col if n else '#b25020')
ax[2].plot(new.index/1e3, new.n_valid,'.',ms=3,color=col)
for a in ax:
    a.grid(alpha=.2)
    a.axvline(788.0,ls='--',lw=.9,color='.45')
    a.set_xlim(25,1005)
ax[0].set_ylabel('Optical FM gain (MHz/V)')
ax[1].set_ylabel('FM phase (degrees)')
ax[2].set_ylabel('Valid repeats'); ax[2].set_yticks([0,2,4]); ax[2].set_ylim(-.4,4.5)
ax[2].set_xlabel('Preamp drive frequency (kHz)'); ax[0].legend()
ax[0].set_title('Intermediate EOM electrode    |    Measured optical response and repeat scatter')
ax[1].set_ylim(-190,190)
ax[2].text(797,.35,'Scout only beyond 789 kHz',fontsize=9)
fig.savefig(out/'raw_response_quality.png',dpi=155);plt.close(fig)

fig,ax=plt.subplots(2,3,figsize=(11.6,6.0),sharex='col',layout='constrained')
for i,(lo,hi) in enumerate([(164,181),(204,229),(525,575)]):
    for j,(source,color,label) in enumerate([(old,'#b8772c','Dec 10'),(new,col,'Dec 11')]):
        q=source.loc[lo*1000:hi*1000].query('n_valid>=3')
        ax[0,i].plot(q.index/1000,q.gain_MHz_per_V,'.-' if j==0 else '.',ms=5 if j==0 else 3,
                     alpha=.75 if j==0 else .85,lw=1,color=color,label=label)
        ax[1,i].plot(q.index/1000,q.phase_deg,'.',ms=5 if j==0 else 3,color=color)
    ax[0,i].set_title(f'{lo}–{hi} kHz');ax[1,i].set_xlabel('Frequency (kHz)')
    for a in ax[:,i]:a.grid(alpha=.16)
ax[0,0].set_ylabel('Optical FM gain (MHz/V)');ax[1,0].set_ylabel('FM phase (degrees)');ax[0,1].legend()
fig.suptitle('Day-to-day optical response at the strongest features')
fig.savefig(out/'day_comparison.png',dpi=155);plt.close(fig)

print(compare.to_string(index=False, float_format=lambda x:f'{x:.2f}'))
print('Frequency registration estimates (Hz)', align)

# Trace the cluster directly in the complex plane. All four repeats exist throughout.
# A near-zero signal makes per-point unwrapping susceptible to a spurious extra turn.
cluster = raw[raw.frequency_hz.round().between(195000,235000)].copy()
cluster['f_hz'] = cluster.frequency_hz.round().astype(int)
cluster['h'] = (cluster.fm_real_hz_per_v+1j*cluster.fm_imag_hz_per_v)*1e-6
assert cluster.valid.all()
z = cluster.pivot(index='f_hz',columns='repeat',values='h').to_numpy()
def phase_change_turns(h):
    a = np.unwrap(np.angle(h),axis=-1)
    return (a[...,-1]-a[...,0])/(2*np.pi)
rng = np.random.default_rng(27)
bootstrap = []
for batch in range(10):
    indices = rng.integers(0,4,(100,len(z),4))
    h = z[np.arange(len(z))[None,:,None],indices].mean(axis=2)
    bootstrap.extend(phase_change_turns(h))
print('195–235 kHz complex trace phase change in turns, one per repeat:',phase_change_turns(z.T))
print('Empirical bootstrap nearest turns and frequency:',np.unique(np.rint(bootstrap),return_counts=True))
