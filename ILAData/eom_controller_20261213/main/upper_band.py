"""Search for a high-frequency band of rejection with the intermediate electrode only.

Keep the low end and the hole around 219 kHz. Reward larger in-phase response
in 250–400 kHz. The proportional amplifier delay is an assumption.
"""
from pathlib import Path
import sys
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'alt'))
import shape_p as p
import validate
import search
import shape
from scipy.optimize import minimize

def evaluate(c, plants):
    modes = p.modal.map_filter(c,3.)
    op=3.
    for name,(f,plant) in plants.items():
        loop=p.modal.response(f,*modes)*plant
        idx=(f.round()>=205e3)&(f.round()<=225e3)
        stop=.25/(1.259*abs(loop[idx]).max()) if idx.any() else 1e3
        op=min(op,validate.gain_cap(f,loop,2e-8)[0],stop)
    f,u=plants['Dec 11 fitted grid']
    L=.98*op*u*p.modal.response(f,*modes)
    psd=p.pd.read_csv(validate.OPT/'measured_phase_psd.csv')
    x=psd.frequency_hz.to_numpy()
    spec=psd.slow_holdout.to_numpy()*np.median(np.diff(x))/abs(1+np.interp(x,f,L))**2
    rms=[np.sqrt(spec[(x>=lo*1e3)&(x<hi*1e3)].sum()) for lo,hi in [(30,300),(50,300),(300,380),(250,580),(30,580)]]
    print('Gain, RMS, dB at 50 100 150 250 300 350 400 and worst',round(op*.98,3),np.round(rms,4),np.round(20*np.log10(abs(1+np.interp(np.array([50,100,150,250,300,350,400])*1e3,f,L))),1),round(-20*np.log10(abs(1+L).min()),1),flush=True)

if __name__=='__main__':
    plants=p.convert()
    emphasis={'broad':[.25,.22,.08,.04,.15,.215,.045], 'fast':[.16,.14,.05,.025,.175,.40,.05],
              'both':[.33,.25,.08,.03,.10,.18,.03]}
    key,init=sys.argv[1:3]
    if init=='strong':
        init=np.zeros(1+sum(1 if not m.imag else 2 for m in p.modal.POLES))
        init[4]=1.25
        init[3]=-.7
    folder=HERE/('P_'+key+'_'+sys.argv[2])
    if '--check' in sys.argv:
        c=np.loadtxt(folder/'residues.csv')
        modes=p.check(c,plants,folder)
        if '--rtl' in sys.argv: p.modal.simulate_adc(*modes,folder=folder)
    else:
        c=search.search(plants,emphasis[key],init,.23)
        folder.mkdir(exist_ok=True)
        np.savetxt(folder/'residues.csv',c)
        evaluate(c,plants)
