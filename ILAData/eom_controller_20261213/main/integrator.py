"""Can an analog PI stage restore the low band while retaining upper-band rejection?

Gain is referred to 200 kHz. The ideal integrator corner is an experimental
variable, not a switch number. 'FLI9' instead uses measured MON calibration.
Run in separate processes to keep the two fixed digital pole sets distinct.
"""
from upper_band import HERE,p,search,shape,validate,np,sys
import pandas as pd
poles=shape.bank.POLES
priors=HERE.parent/'alt'/'P_3_1'
upper=HERE/'P_fast_boost'
fli_dir=shape.OLD/'alternate'
psd=pd.read_csv(validate.OPT/'measured_phase_psd.csv')
noise_f=psd.frequency_hz.to_numpy()
df=np.median(np.diff(noise_f))
bands=[(30,50),(50,100),(100,205),(205,225),(225,300),(30,300),(300,380),(300,580),(30,580)]
def stage(k,flat,measured):
    if k.endswith('D'):
        # Center analog delay at 77.5 ns and check 25 to 130 ns plus ±20 ns.
        family=stage(k[:-1],flat,measured)
        return {key:(f,h*np.exp(-2j*np.pi*f*52.5e-9)) for key,(f,h) in family.items()}
    if k=='FLI9':
        return measured
    if k.startswith('SLI'):
        # Finite low-frequency gain of 36 dB. Keep gain at 200 kHz fixed.
        z=float(k[3:])*1e3
        pole=z/10**(36/20)
        def shelf(f):
            return (1j*f+z)/(1j*f+pole)
        return {key:(f,h*shelf(f)/abs(shelf(2e5))) for key,(f,h) in flat.items()}
    corner=float(k)*1e3
    return {key:(f,h*(1-1j*corner/f)/abs(1-1j*corner/2e5)) for key,(f,h) in flat.items()}

def assess(plants,eq,setting,kind,gain200,side=''):
    caps=[];stop=[];new=[]
    for key,(f,plant) in plants.items():
        unit=plant*eq(f)
        g,lim=validate.gain_cap(f,unit,72.5e-9 if setting.endswith('D') else 20e-9)
        caps.append((g,lim/1e3,key))
        use=(f.round()>=205e3)&(f.round()<=225e3)
        if use.any():
            stop.append(.25/(10**.1*abs(unit[use]).max()))
        if key=='Driven burst':
            new.append(abs(unit[use]).max())
    cap,lim,which=min(caps)
    if min(stop)<cap: cap,lim,which=min(stop),np.nan,'stop'
    g=min(.98*cap,gain200)
    f,plant=plants['Dec 11 fitted grid']
    loop=plant*eq(f)*g
    S2=1/abs(1+np.interp(noise_f,f,loop))**2
    r=dict(shape=kind,analog=setting,gain=g,cap=cap,limit_kHz=lim,source=which,guarded_max_stop=g*.25/min(stop),burst_max_stop=g*new[0] if new else np.nan)
    for a,b in bands:
        use=(noise_f>=1e3*a)&(noise_f<1e3*b)
        for key in ['slow_train','slow_holdout']:
            r[f'{key}_{a}_{b}']=np.sqrt(df*np.sum(psd[key].to_numpy()[use]*S2[use]))
    for fk in [30,40,50,60,100,150,175,213,250,300,350,400,500]:
        r[f'dB_{fk}']=20*np.log10(abs(1+np.interp(fk*1e3,f,loop)))
    r['peak_dB']=-20*np.log10(abs(1+loop).min())
    return r,loop

def plants_pair():
    shots=pd.read_csv(HERE.parents[1]/'eom_ringdown_20261213'/'shots.csv')
    sel=shots.run.str.contains('223332')&shots.accepted
    v=shots[sel].groupby('drive_hz')[['steady_i_khz_v','steady_q_khz_v']].mean()
    f=v.index.to_numpy()
    q=(v.steady_i_khz_v+1j*v.steady_q_khz_v).to_numpy()*1e3
    flat=p.convert()
    measured=validate.measured_plants()
    h=p.unit_return(f,q,None)
    measured['Driven burst']=f,h
    flat['Driven burst']=f,h*p.flat_ratio(f)
    return flat,measured

def eq_from(folder,old=False):
    if old:
        return lambda f:shape.response(f,*shape.BASE)
    p.modal.POLES=p.poles if folder==priors else poles
    params=p.modal.map_filter(np.loadtxt(folder/'residues.csv'),3.)
    return lambda f:shape.response(f,*params)

def co_design(k,objective):
    flat,measured=plants_pair()
    plants=stage(k,flat,measured)
    dest=HERE/f'PI_{k}_{objective}'
    dest.mkdir(exist_ok=True)
    if '--reuse' in sys.argv:
        c=np.loadtxt(dest/'residues.csv')
    else:
        weights={'wide':[.45,.23,.065,.025,.04,.16,.03], 'compromise':[.40,.21,.055,.02,.045,.24,.03], 'band':[.16,.14,.05,.025,.175,.40,.05], 'mixed':[.32,.24,.065,.025,.055,.265,.03],
                 'rms':[.55,.26,.07,.02,.025,.055,.02]}[objective]
        c=search.search(plants,weights,np.loadtxt(upper/'residues.csv'),.23,delay_error_s=72.5e-9 if k.endswith('D') else 20e-9)
        np.savetxt(dest/'residues.csv',c)
    eq=eq_from(dest)
    r,L=assess(plants,eq,k,'co-designed',100.)
    print('corner and weight',k,objective, np.round([r[a] for a in ['gain','slow_holdout_30_50','slow_holdout_50_100','slow_holdout_30_300','slow_holdout_300_380','slow_holdout_300_580','dB_300','dB_350','peak_dB']],3))
    pd.DataFrame([r]).to_csv(dest/'performance.csv',index=False)
    if '--rtl' in sys.argv:
        modes=p.modal.map_filter(c,3.)
        (dest/'controller_modes.svh').write_text('// Co-designed with analog integrator.\n'+p.modal.header(*modes).split('\n',1)[1])
        p.modal.simulate_adc(*modes,folder=dest)

def add_on():
    flat,measured=plants_pair()
    rows=[]
    for name,folder in [('upper',upper),('low',priors)]:
        eq=eq_from(folder)
        gain=pd.read_csv(folder/'validation_gain.csv').operating_gain_V_V.iloc[0]
        for k in ['0','SLI1','SLI2','SLI5','1','3','5','10','15','20','30','40','60','80','100','FLI9']:
            r,L=assess(stage(k,flat,measured),eq,k,name,gain)
            rows.append(r)
    tab=pd.DataFrame(rows)
    tab.to_csv(HERE/'add_integrator.csv',index=False)
    print(tab[['shape','analog','gain','cap','limit_kHz','slow_holdout_30_50','slow_holdout_50_100','slow_holdout_30_300','slow_holdout_300_380','dB_300','dB_350']].round(3).to_string(index=False))

if __name__=='__main__':
    if len(sys.argv)==1: add_on()
    else: co_design(*sys.argv[1:3])
