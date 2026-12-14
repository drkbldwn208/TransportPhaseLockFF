"""Search parallel RP residues for useful rejection without approaching the Nyquist point.

Use the exact nearest point of the rotated and scaled return ray. Enforce the
clearance, voltage, and stop constraints with a continuation penalty, then
test on the complete frequency grid. Allow coherent control to be disjoint in frequency.
"""
from shape import *
from evaluate import score
from scipy.optimize import minimize
import validate

def search(plants, emphasis, start, stop_level, strategy='guarded', delay_error_s=20e-9):
    f,h = model_grid(plants)
    fg,hg=plants['Dec 11 fitted grid']
    M=bank.basis(f)*h[:,None]
    uncertainty=np.deg2rad(10.6)+2*np.pi*f*delay_error_s
    mask=(f>=204.5e3)&(f<=225.5e3)
    lo=np.arange(0.,30.1e3,500)
    BL=bank.basis(lo)
    fe=np.geomspace(3e4,bank.FS/2,600)
    Be=bank.basis(fe)
    # Composite voltage limit (RP normalized by the separate FALC gain).
    ceiling=np.interp(fe,[3e4,1.3e5,4.5e5,7e5,8e5,1.1e6,2e6,bank.FS/2],
                      [1.7,3.5,4.,2.,1.1,.8,.5,.35])
    # A lead floor protects the extrapolation below our first optical measurement.
    minphase=np.interp(lo,[0,4e3,10e3,15e3,20e3,25e3,30e3],[-20,-9,0,5,9,13,16])
    minphase=np.deg2rad(minphase)
    maxgain=np.interp(lo,[0,10e3,30e3],[.95,1.3,1.8])
    minreal=np.interp(lo,[0,10e3,30e3],[.11,.10,.065])
    p=pd.read_csv(OPT/'measured_phase_psd.csv')
    fo=np.arange(30e3,580001,500.)
    Bo=bank.basis(fo)*np.interp(fo,fg,hg)[:,None]
    weight=np.zeros(len(fo))
    psd=np.interp(fo,p.frequency_hz,p.slow_train)
    for amount,(low,high) in zip(emphasis,[(30,50),(50,100),(100,165),(165,205),(225,300),(300,400),(400,580)]):
        ii=(fo>=1000*low)&(fo<1000*high)
        power=psd[ii]**.7
        weight[ii]=amount*power/power.sum()
    def loss(c,penalty):
        loop=Bo@c
        sensitivity2=abs(1+loop)**-2
        obj=weight@sensitivity2
        grad=-2*((weight*sensitivity2**2*(1+loop).conj())@Bo).real
        actual=M@c
        # Worst rotation lies in the direction of -1. Nearest gain follows
        # by orthogonal projection on the allowed radial interval.
        dist=np.angle(-actual)
        rot=np.exp(-1j*np.clip(dist,-uncertainty,uncertainty))
        z=actual*rot
        top=10**(.1)
        floor=0.
        if strategy=='running':
            # Keep a gain-ramp clearance at 0.2 while optimizing higher
            # nominal rejection. Verify the final setting independently.
            floor=np.where(f<110e3,1/top,0.)
        gain=np.clip(-z.real/(abs(z)**2+1e-20),floor,top)
        r=1+gain*z
        clearance=abs(r)+1e-16
        gap=np.minimum(clearance-.52,0.)
        ctrl=Be@c
        base=BL@c
        high=np.maximum(abs(ctrl)-ceiling,0.)
        low=np.maximum(abs(base)-maxgain,0.)
        real=np.minimum(base.real-minreal,0.)
        lead=np.minimum((base*np.exp(-1j*minphase)).imag,0.)
        stop=np.maximum(abs(actual[mask])-stop_level/top,0.)
        violation=gap@gap+stop@stop+high@high+5*(low@low+real@real+lead@lead)
        slope=gap*gain*r.conj()/clearance*rot
        slope[mask]+=stop*actual[mask].conj()/(abs(actual[mask])+1e-18)
        dl=low*base.conj()/(abs(base)+1e-18)+real-1j*np.exp(-1j*minphase)*lead
        dh=high*ctrl.conj()/(abs(ctrl)+1e-18)
        if strategy=='running':
            g2=np.clip(-z.real/(abs(z)**2+1e-20),0.,top)
            r2=1+g2*z
            gap2=np.minimum(abs(r2)-.22,0.)
            violation+=gap2@gap2
            slope+=gap2*g2*r2.conj()/(abs(r2)+1e-20)*rot
        jac=2*(slope@M+5*dl@BL+dh@Be).real
        return obj+penalty*violation+1e-6*(c@c),grad+penalty*jac+2e-6*c
    rc=np.zeros(M.shape[1])
    if isinstance(start,str):
        if start=='boost':
            rc[0]=.4
        elif start=='ledge':
            rc[0]=1.0
            rc[3]=-.6
        elif start=='base':
            rc=np.loadtxt(HERE/'low.csv',delimiter=',',ndmin=2)[-1]
    else:
        rc=start
    for penalty,steps in [(.001,180),(.025,260),(.4,300),(6.,400),(120.,350)]:
        r=minimize(loss,rc,args=(penalty,),method='L-BFGS-B',jac=True,
                   bounds=[(-7.,7.)]*len(rc),options=dict(maxiter=steps,maxcor=25,ftol=1e-11))
        rc=r.x
        loop=Bo@rc
        print(penalty,round(r.fun,4),np.round([20*np.log10(abs(1+loop[np.argmin(abs(fo-k*1e3))])) for k in (30,50,80,100,130,160,250,275,300,350,400)],1),flush=True)
    return rc

if __name__=='__main__':
    plants=measured_plants()
    weights={'low':[.40,.31,.12,.025,.06,.045,.04], 'upper':[.12,.15,.085,.025,.255,.30,.065],
             'mid':[.24,.29,.20,.04,.09,.10,.04], 'hf':[.05,.05,.05,.03,.25,.49,.08]}
    key,start,stop,strategy=sys.argv[1:5]
    c=search(plants,weights[key],start,float(stop),strategy)
    name='_'.join(sys.argv[1:5])
    np.savetxt(HERE/(name+'.csv'),c[None,:],delimiter=',')
    score(c,plants,name)
