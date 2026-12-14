# Why the modulation gets stronger after switch-off

## Suggested narration

At 220.44 kHz, the driven optical frequency modulation is only 31 kHz. When we turn off the drive, the modulation briefly gets almost six times larger. Our model attributes this to destructive interference between a prompt electro-optic response and strain induced by the electric field. The prompt contribution disappears when we switch off, while several modes keep vibrating and beat against one another. A fit to the frequency sweep predicts both the size and timing of the delayed peak.

## Reading the measurement

The upper trace is the measured preamp input normalized to the on-state tone. The lower trace shows the peak amplitude of coherent optical frequency modulation, in kHz. The two kHz labels describe different quantities. The burst oscillates at 220.44 kHz, and the varying height describes the amplitude of the laser frequency excursion.

Each dot is a four-cycle estimate (18.18 µs at 220.44 kHz) averaged as a complex phasor over 16 bursts before taking its magnitude. The shaded band shows the scale of one standard error of the complex mean. The driven mean is computed over −650 to −50 µs, including time before the visible window. The measured preamp tone remains below 0.09% of its driven amplitude over the bins from 25 µs to 1 ms. We did not measure the electrode voltage during these bursts. The data support a delayed response in the optical actuation path. They cannot uniquely identify a crystal vibration, a mount resonance or an electrical contribution.

## Why the second slide tests phase

The solid line uses a causal ten-mode model fitted to the separate 151–313 kHz frequency sweep, driven by the recorded preamp waveform. No amplitude scale, phase, or time alignment was fitted to the ringdown. The model extrapolates smoothly beyond the fitted band, so the first bin is especially sensitive to that approximation.

The dashed curve mirrors the fitted zero pair at $s/(2\pi)=(4.37\pm i\,219.41)$ kHz into the left half-plane. This preserves the whole magnitude spectrum, the poles, and the smooth delay. The phase change from 195 to 235 kHz with the smooth delay factored out goes from −349° to −41°. The models make different time-domain predictions.

| Drive | Measured peak bin near 64 µs | Sweep model in same bin | Mirrored model in same bin |
|---|---:|---:|---:|
| 220.44 kHz | 180 kHz | 183 kHz | 102 kHz |

| Drive | Complex FM error, sweep model | Complex FM error, mirrored model |
|---|---:|---:|
| 219.36 kHz | 33 kHz RMS | 185 kHz RMS |
| 220.44 kHz | 18 kHz RMS | 89 kHz RMS |

RMS errors include both quadratures from 25 µs to 1 ms. This comparison favors the extra phase rotation over this specific alternative. The peak alone does not establish the zero locations. Winding here refers to the actuator response around the origin. A closed-loop stability check concerns the full loop response around −1.

## When does a signal jump up?

At the drive frequency, let $D$ be the prompt phasor and $M$ the stored response. Switch off much faster than the decay time. If the prompt path vanishes while the stored envelope is continuous, the amplitude changes from $|D+M|$ to $|M|$. The condition for an immediate rise is exactly

$$\operatorname{Re}(D^* M)<-|D|^2/2.$$

With opposite phases, a stored amplitude greater than half the prompt amplitude suffices. Later the condition is $|\sum_j M_j e^{(-\gamma_j+i\delta_j)t}|>|D+\sum_j M_j|$, where $\delta_j$ is the angular detuning from the drive. Several modes can partially rephase even while each one decays. This explains how the largest peak can occur tens of microseconds later.

## Two familiar examples

**Cavity reflection.** Assume a single mode, perfect spatial matching, steady resonant drive, abrupt switch-off, and no stray reflections. Define $\beta$ as the input coupling rate divided by all other loss rates and $x$ as frequency detuning in half-linewidths. In units of the prompt reflection, the field is given by the [NIST reflection model, Eq. 2](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=32104#page=2)

$$r(x)=1-\frac{2\beta}{1+\beta}\frac{1}{1+ix}.$$

The reflected amplitude just before switch-off is $|1-\beta|/(1+\beta)$ and just after is $2\beta/(1+\beta)$. It rises for $\beta>1/3$. A sweep traces a circle with center $1/(1+\beta)$ and radius $\beta/(1+\beta)$. Only $\beta>1$ encloses the origin. At critical coupling the circle touches zero and the phase there is undefined. The two examples on the slide have the same loaded linewidth and identical magnitude spectra. Both rise, only one winds.

**A flexible mirror mount or piezo stage.** A force applied at one location and displacement read at another can see different signs of the same mode shape. The modal residue is proportional to $\phi_j(x_{\rm drive})\phi_j(x_{\rm read})$. For a truly collocated force and displacement this product is a square. The effect of sensor position on phase is illustrated in [Verma et al., Fig. 1](https://orbi.uliege.be/bitstream/2268/251899/1/1-s2.0-S0924424720308943-main-2.pdf#page=2).

An exact two-mode example with opposite residues is

$$H(s)=\frac{1}{s^2+2\gamma_1s+\omega_1^2}-\frac{q}{s^2+2\gamma_2s+\omega_2^2},\qquad 0<q<1,\quad\omega_2>\omega_1.$$

Here $\gamma_j>0$ are the amplitude decay rates. Combining the fractions gives a numerator proportional to $s^2+2as+b$, where $a=(\gamma_2-q\gamma_1)/(1-q)$ and $b=(\omega_2^2-q\omega_1^2)/(1-q)$. The zeros are a right-half-plane conjugate pair exactly when $a<0$ and $b>a^2$. Thus even two stable damped modes can give a nonminimum-phase response. Opposite signs alone are insufficient. This example illustrates the effect and does not specify the EOM geometry.
