"""Compare the original RP runs using the 2 MHz I/Q bandwidth used in compare.py."""
from compare import files, groups, load, analyze, spectra, integrate, fs_hz, f_khz, trim, sos, np, pd, signal, plt, out

runs = {"Dec 9 · FLI 6 / FLD 7":groups["Old RP 6/7"],
        "02:10:26":[next(files.glob("*_021026_146495.npz"))],
        "02:20:14 · FLI 6 / FLD 7":[next(files.glob("*_022014_202484.npz"))]}
summary, time_bins, curves = [], [], {}
length = int(round(fs_hz*.0002))
mod_hz = 1043.484393
for name, paths in runs.items():
    curves[name] = []
    for path in paths:
        raw = load(path)
        z = signal.sosfiltfilt(sos, raw)[trim:-trim]
        stats, dphi = analyze(z)
        psd, _ = spectra(z, dphi)
        curves[name].append(psd)
        # Count signed transitions only after reaching within 0.1 turns of a center.
        center = np.angle((z/abs(z)).mean())
        turns = (np.angle(z[0])-center + np.r_[0, dphi.cumsum()])/(2*np.pi)
        core = np.flatnonzero(abs(turns-turns.round())<.1)
        jump = np.diff(turns[core].round())
        events = core[1:][jump!=0]
        ix = events/fs_hz
        if "02:20" in name:
            counts = np.histogram(ix,bins=np.arange(26)*.01)[0]
            print("turns per 10 ms",counts,"within 175–200ms",((ix>=.175)&(ix<.200)).sum())
        gaps = np.diff(np.r_[0, events, len(z)])/fs_hz
        # Estimate the 1.043 kHz component in signed instantaneous frequency.
        m = 256
        y = dphi[:len(dphi)//m*m].reshape(-1,m).mean(axis=1)*fs_hz/(2*np.pi)
        t = (np.arange(len(y))+.5)*m/fs_hz
        a = 2*np.pi*mod_hz*t
        _, c, s = np.linalg.lstsq(np.column_stack([np.ones(len(a)),np.cos(a),np.sin(a)]),y,rcond=None)[0]
        amp_hz = np.hypot(c,s)/np.sinc(mod_hz*m/fs_hz)
        # Independent check using 200 us Hann windows. Exclude full turns
        # in each window and within 20 us of either boundary.
        start = np.arange(0,len(z)-length+1,length)
        margin = int(round(20e-6*fs_hz))
        free = np.searchsorted(events,start-margin)==np.searchsorted(events,start+length+margin)
        f,P=signal.periodogram((2*np.pi*turns[:len(start)*length]).reshape(-1,length),fs_hz,
                                window='hann',detrend='linear')
        def band(low,high):
            use=(f>=low*1e3)&(f<high*1e3)
            return np.sqrt((f[1]-f[0])*P[:,use].sum(axis=1))
        unmod = band(205,225)
        fk = (f_khz>=205)&(f_khz<225)
        peak=f_khz[fk][psd[fk].argmax()]
        print(name, 'spectral peak',peak, 'excess within 210-215 rad', np.sqrt(psd[(f_khz>210)&(f_khz<215)].sum()*1000*f_khz[0]))
        summary.append(dict(run=name,file=path.name,**stats,**integrate(psd),fm_peak_Hz=amp_hz,
            positive=int(jump[jump>0].sum()),negative=-int(jump[jump<0].sum()),
            max_gap_ms=max(gaps)*1e3,iq_counts=np.median(abs(raw)),
            clean_windows=free.sum(),windows=len(free),clean_205_225_rad=np.sqrt(np.mean(unmod[free]**2)),
            all_windows_205_225_rad=np.sqrt(np.mean(unmod**2)),peak_kHz=peak))
        for k in range(0, len(z), int(.01*fs_hz)):
            ix = slice(k,k+int(.01*fs_hz))
            w = z[ix]
            stats2,sig=analyze(w)
            time_bins.append(dict(run=name,t_ms=1000*(k+len(w)/2)/fs_hz,**stats2,**integrate(spectra(w,sig)[0])))
df = pd.DataFrame(summary)
bins = pd.DataFrame(time_bins)
df.to_csv(out/'check_022014.csv',index=False,float_format='%.8g')
bins.to_csv(out/'check_022014_windows.csv',index=False,float_format='%.8g')
print(df.drop(columns=['file']).round(4).T)
print(bins.groupby('run')[['carrier_pct','turns_per_ms','rad_205_225_kHz']].agg(['min','median','max']).round(3).T)
fig,((ax,bx),(cx,dx))=plt.subplots(2,2,figsize=(11.5,6.5))
fig.subplots_adjust(top=.78,left=.094,bottom=.1,right=.975,wspace=.25,hspace=.46)
fig.text(.09,.928,'Carrier recovers as the 300–380 kHz noise falls',size=17,weight='bold',color='#18374a')
fig.text(.09,.88,'Original RP filter   ·   250 ms each at 15.36 MS/s   ·   December 9 curves average two records',fontsize=10.5)
for (name,spec),color in zip(curves.items(),['#657086','#c75e23','#007a77']):
    part = bins[bins.run==name].groupby('t_ms').mean(numeric_only=True)
    ax.plot(part.index,part.carrier_pct,color=color,lw=1.9,label=name)
    bx.plot(part.index,part.turns_per_ms,color=color,lw=1.9)
    p=np.mean(spec,axis=0)
    cx.semilogy(f_khz,np.sqrt(p)*1000,color=color,lw=1.5)
    smooth=signal.convolve(p,np.ones(12)/12,mode='same')
    for low, high in [(95,120),(120,160),(160,205),(200,215),(300,380)]:
        inband=(f_khz>=low)&(f_khz<high)
        print(name, low, high, 'rad RMS', round(np.sqrt(p[inband].sum()*1000*f_khz[0]),3),'peak',f_khz[inband][smooth[inband].argmax()])
    dx.semilogy(f_khz,np.sqrt(smooth)*1000,color=color,lw=1.55)
fig.legend(*ax.get_legend_handles_labels(),loc='upper left',bbox_to_anchor=(.08,.86),ncol=3,frameon=False)
ax.set(xlim=(0,250),ylim=(0,72),ylabel='Carrier fraction (%)')
bx.set(xlim=(0,250),ylim=(0,None),ylabel='Full turns per ms')
for panel in ax,bx:panel.set_xlabel('Time (ms)  ·  10 ms windows')
cx.set(xlim=(195,226),ylim=(.14,10),ylabel='Phase ASD (mrad/√Hz)')
dx.set(xlim=(260,430),ylim=(.14,5),ylabel='Phase ASD (mrad/√Hz)')
for panel in cx,dx:panel.set_xlabel('Offset frequency (kHz)')
for panel in ax,bx,cx,dx:
    panel.grid(alpha=.18,which='both')
    panel.spines[['right','top']].set_visible(False)
fig.savefig(out/'check_022014.png',dpi=145)
