# Optical quiet intervals within a 4.167 µs slow-DAC update

This comparison reuses [the earlier I/Q folding calculation](../../fold_iq.py) with the two FLI-9 recordings: 205759 (bypass) and 210903 (50 kHz low-pass on). They each provide 32,512 complete intervals for the test. At D2, one DAC update spans exactly 256 I/Q samples; its absolute edge time relative to the start of each DMA capture is unknown. Each record is analyzed in 16 bins of update phase.

For 1.6 µs windows, the percentage whose observed phase spans less than one quarter turn varied from 72.82% to 73.80% with bypass and 72.49% to 72.88% with the low-pass. For the tighter criterion of staying within ±0.35 rad of the record's preferred phase, mean occupancy was 0.78% with bypass and 0.83% with the low-pass. The latter varies from 0.67% to 0.93% over the 16 bins. The threshold-dependent variations are small in absolute probability. The table includes exploratory shifted-clock comparisons, retaining correlations within 1.067 ms groups. Thresholds and window lengths are related tests.

[Numerical results](quiet_iq_vs_update.csv) · [Folded intervals](quiet_iq_vs_update.png)
