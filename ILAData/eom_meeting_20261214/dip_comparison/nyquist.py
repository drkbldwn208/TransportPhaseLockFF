"""Rescale an archived FLI 9 and three-section mixer filter by the first -1 crossing."""
from pathlib import Path
import sys, json
import pandas as pd
import numpy as np
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'eom_inverse_20261211/interpretation'))
from fli9_near_threshold import unit_return, first_gain_at_minus_one,installed_response
d=pd.read_csv(here/'responses.csv')
f=d.frequency_kHz.values
fm=(d.causal_Re_MHz_V.values+1j*d.causal_Im_MHz_V.values)*1e6
L=unit_return(f*1000,fm,None)*installed_response(f*1000)
k,fc=first_gain_at_minus_one(f*1e3,L)
L*=k
print('Gain for local crossing, V/V and frequency in Hz',k,fc)
pd.DataFrame(dict(kHz=f,Re_L=L.real,Im_L=L.imag)).to_csv(here/'phase_loop.csv',index=False)
include=(np.arange(len(f))%5==0)|(abs(f-fc/1000)<.35)
table=np.stack([f[include],L.real[include],L.imag[include]],axis=1)
Path('/tmp/meeting_sim1214/nyq.json').write_text(json.dumps(table.round(6).tolist(),separators=(',',':')))
