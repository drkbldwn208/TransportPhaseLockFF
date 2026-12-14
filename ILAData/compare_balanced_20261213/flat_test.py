"""Compare the 1.043 kHz beat motion and high-frequency noise across gain settings."""
from compare import (out, files, groups, load, analyze, spectra, integrate, db,
                     fs_hz, f_khz, block, trim, sos, np, pd, signal, plt)
from scipy.optimize import minimize_scalar


def signed_frequency(path):
    # Average the signed phase increments AFTER computing them at full rate.
    with np.load(path) as d:
        z = d['i_adc_counts'].astype(float) + 1j*d['q_adc_counts']
        fs = float(d['sample_rate_hz'])
    dphi = np.angle(z[1:]*z[:-1].conj())
    assert max(abs(dphi)) < np.pi/2
    n = round(fs / 60000)
    y = dphi[:len(dphi)//n*n].reshape(-1, n).mean(axis=1)*fs/(2*np.pi)
    t = (np.arange(len(y)) + .5)*n/fs
    return t, y


def fit(t, y, freq):
    theta = 2*np.pi*freq*t
    b = np.column_stack([np.ones(len(t)), np.cos(theta), np.sin(theta)])
    offset, c, s = np.linalg.lstsq(b, y, rcond=None)[0]
    # Undo the 16.67 us averaging window at the single frequency of interest.
    return offset, (c-1j*s)/np.sinc(freq*(t[1]-t[0]))


new = next(files.glob('*014330_644520.npz'))
prior = groups['Balanced 7/9'][0]
t, y = signed_frequency(new)
f0 = minimize_scalar(lambda f: -abs(fit(t,y,f)[1]), bounds=(1041,1046), method='bounded').x
records = [('Balanced flat',new),('Balanced 7/9',prior)]
for name in ['Old RP 9 only','Old RP 6/7']:
    records.extend((name,path) for path in groups[name])
for stamp, label in [('045258','Original P'),('045305','Original P'),('045312','Original P'),
                     ('050042','P off'),('050325','Reduced P')]:
    records.append((label,next(files.parent.glob(f'custom amplifier*_{stamp}_*.npz'))))

rows = []
fig, (a,b) = plt.subplots(1,2,figsize=(13.4,4.9))
fig.subplots_adjust(left=.079,right=.98,wspace=.23,bottom=.20,top=.76)
fig.text(.078,.906,'Backing off gain reduced fast noise but left the 1.043 kHz motion',weight='bold',fontsize=17)
fig.text(.078,.842,'The two Balanced captures were taken 10 minutes apart. The old RP trace is a historical reference.',fontsize=11)
colors = {'Balanced flat':'#007b71','Balanced 7/9':'#c95518','Old RP 9 only':'#506083'}
for label, path in records:
    t, y = signed_frequency(path)
    dc, tone = fit(t,y,f0)
    rows.append([label,path.name,f0,dc,abs(tone),abs(tone)/(f0*np.sqrt(2))])
    if label not in colors or path == groups['Old RP 9 only'][1]:
        continue
    # Remove a constant offset and align to each trace's own fitted FM maximum.
    phase = (t*f0 + np.angle(tone)/(2*np.pi)) % 1
    k = np.floor(phase*40).astype(int)
    mean = np.bincount(k, weights=y-dc) / np.bincount(k)
    a.plot((np.arange(40)+.5)*1e6/(40*f0),mean/1e3, color=colors[label],
           label=f'{label}    {abs(tone)/1e3:.1f} kHz peak',lw=2)
print('Fitted line',f0)
pd.DataFrame(rows,columns=['setting','capture','frequency_Hz','mean_IQ_Hz','FM_peak_Hz',
                           'unwrapped_line_rad_rms']).to_csv(out/'flat_FM.csv',index=False)
for row in rows:
    print(row[0],row[1][-17:],np.round(row[3:],2))

z = load(new)
pieces, values, rfpower = [], [], []
for start in range(0, len(z)-block+1, block):
    v = signal.sosfiltfilt(sos,z[start:start+block])[trim:-trim]
    st, dphi = analyze(v)
    p, rf = spectra(v,dphi)
    pieces.append(p)
    values.append(st)
    rfpower.append(rf)
phi = np.mean(pieces, axis=0)
avg = pd.DataFrame(values).mean()
avg['wrapped_rad'] = np.sqrt(np.mean(pd.DataFrame(values).wrapped_rad**2))
print(avg,integrate(phi))
pd.DataFrame([{**avg,**integrate(phi)}]).to_csv(out/'flat_metrics.csv', index=False)
old = pd.read_csv(out/'spectra.csv')
assert np.allclose(f_khz*1000,old.offset_Hz)
pd.DataFrame(dict(offset_kHz=f_khz,phase_rad2_Hz=phi,sidebands_dBc_Hz=db(
    np.mean(rfpower,axis=0)/(avg.carrier_pct/100)))).to_csv(out/'flat_psd.csv',index=False)
for label in ['Old RP 9 only','Balanced 7/9','Balanced flat']:
    density = phi if label=='Balanced flat' else old[label+' phase_rad2_Hz'].to_numpy()
    edges = np.arange(100,902,2.)
    p = np.histogram(f_khz,edges,weights=density)[0]/np.histogram(f_khz,edges)[0]
    b.plot(edges[:-1]+1,db(p),lw=1.55,color=colors[label],label=label)
a.set(xlabel='Time in one cycle (µs)',ylabel='Mean I/Q frequency deviation (kHz)',ylim=(-65,90))
a.set_title('Residual FM folded over 250 ms', loc='left',weight='bold')
a.legend(frameon=False,fontsize=9,loc='upper center',ncol=2)
b.set(xlabel='Fourier frequency (kHz)',ylabel='Phase PSD (dB re 1 rad²/Hz)',ylim=(-87,-43),xlim=(100,900))
b.set_title('Unwrapped phase noise, including windings',loc='left',weight='bold')
b.axvspan(630,750,alpha=.11,color='#c95518',lw=0)
b.text(690,-47,'630–750 kHz',fontsize=9,ha='center')
for ax in [a,b]:
    ax.spines[['top','right']].set_visible(False)
    ax.grid(alpha=.18)
fig.text(.08,.033,'Left panel subtracts the mean and aligns each record to its own fitted maximum. Winding events contribute to the periodic motion.',fontsize=10)
fig.savefig(out/'flat_test.png',dpi=145)
