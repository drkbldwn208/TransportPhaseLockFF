"""Show the separate effects of resonant coupling and mechanical damping on optical FM.

All responses are normalized to the prompt response with the smooth delay removed.
Modal frequencies and widths use kHz. The experiment fixes the nominal parameters.
The changes to damping and coupling are design scenarios, not new measurements.
"""
import numpy as np
import pandas as pd
from scipy.linalg import block_diag
from meeting import here, plt, save, blue, orange, ink

def response(f_khz, params, coupling=1., damping=1.):
    s = 1j * f_khz
    h = np.ones_like(s)
    blocks, output = [], []
    for f0, width, disp, quad, prompt in params:
        # Hold the physical forcing and readout fixed when changing loss.
        # The original width also occurs in the fitted residue normalization.
        scale = coupling * width / prompt
        h += scale*(disp*f0 + quad*s)/(s*s + damping*width*s + f0*f0)
        blocks.append([[0, f0], [-f0, -damping*width]])
        output.extend([scale*disp, scale*quad])
    # Zeros of 1+C(sI-A)^(-1)B are eigenvalues of A-BC, independent of phase unwrap.
    inputs = np.tile([0.,1.], len(params))
    zeros = np.linalg.eigvals(block_diag(*blocks) - np.outer(inputs, output))
    return h, zeros

def components(h):
    return 20*np.log10(abs(h)), np.rad2deg(np.unwrap(np.angle(h)))

def compare():
    fitted = pd.read_csv(here/'dip_comparison/causal_parameters.csv').values[:,:5]
    old = here.parent/'eom_inverse_20261211/noise_optimized/mechanical_modes.csv'
    f, width, disp, _ = np.loadtxt(old,delimiter=',',skiprows=1).T
    six = np.column_stack([f,width,disp,np.zeros_like(f),np.full_like(f,1.079)])
    cases = [(1.,1.,blue,'Present fit'),(1.,3.,orange,'3× damping'),
             (.25,3.,'#087767','3× damping, ¼ coupling')]
    freq_khz = np.linspace(195.,235.,20001)
    report = []
    for design in (six, fitted):
        for coupling, damping, color, label in cases:
            h, zeros = response(freq_khz, design, coupling, damping)
            gain_db, phase_deg = components(h)
            rhp = zeros[(zeros.real>0)&(zeros.imag>195)&(zeros.imag<235)]
            assert len(rhp)==(1 if coupling==1 else 0)
            assert np.max(abs(np.diff(phase_deg)))<2
            report.append(dict(modes=len(design),coupling=coupling,damping=damping,
                           min_dB=gain_db.min(),max_dB=gain_db.max(),min_deg=phase_deg.min(),
                           max_deg=phase_deg.max(),RHP_pairs=len(rhp),max_delayed=abs(h-1).max()))
    table = pd.DataFrame(report)
    table.to_csv(here/'crystal_design.csv',index=False)
    print(table.round(2).to_string(index=False))
    fig,ax=plt.subplots(2,2,figsize=(14.6,8.6),sharex='col')
    fig.subplots_adjust(top=.802, bottom=.12, left=.098, right=.975,hspace=.15,wspace=.26)
    fig.text(.292,.922,'One isolated mode',ha='center',fontsize=24,weight='bold')
    fig.text(.780,.922,'EOM resonance cluster',ha='center',fontsize=24,weight='bold')
    single_khz = np.linspace(204.,216.,6001)
    f0_khz = 210.
    for q, color in [(50,'#88609A'),(500,ink)]:
        # A single mode contributing 1% of the prompt gain at zero frequency.
        x = single_khz/f0_khz
        h = 1 + .01/(1-x*x + 1j*x/q)
        assert np.isclose(abs(h[3000]-1),.01*q)
        for a, y in zip(ax[:,0], components(h)):
            a.plot(single_khz,y,lw=2.9,label=f'Q = {q}',color=color)
    for coupling,damping,color,label in cases:
        h,_ = response(freq_khz, fitted, coupling, damping)
        for a, y in zip(ax[:,1],components(h)):
            a.plot(freq_khz,y,lw=2.7,label=label,color=color)
    for j in (0,1):
        ax[0,j].legend(loc='lower center',bbox_to_anchor=(.5,1.01),fontsize=16 if j==0 else 15.2,
                       ncol=2+j,handlelength=1.4,handletextpad=.38,columnspacing=.88,frameon=False)
        ax[1,j].set_xlabel('Drive frequency (kHz)')
        for a in ax[:,j]:
            a.axhline(0,color='#8297A8',lw=1,zorder=0)
            a.tick_params(labelsize=17)
    ax[0,0].set(xlim=(204,216),xticks=np.arange(204,217,2),ylim=(-21,16),
                yticks=np.arange(-20,16,5),ylabel='Relative gain (dB)')
    ax[0,1].set(xlim=(195,235),xticks=[195,205,215,225,235],ylim=(-21,16),yticks=np.arange(-20,16,5))
    ax[1,0].set(ylim=(-175,20),yticks=[-150,-120,-90,-60,-30,0],ylabel='Phase (degrees)')
    ax[1,1].set(ylim=(-380,40),yticks=[-360,-270,-180,-90,0])
    save(fig,'crystal_design')

if __name__=='__main__':
    compare()
