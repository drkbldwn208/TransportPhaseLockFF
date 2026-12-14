# Drop into the optical bypass FRA cell in place of frequencies_hz.
import numpy as np

# (start Hz, stop Hz inclusive, spacing Hz)
bands_hz = [
    ( 30_000, 1_000_000, 5_000),  # broadband background
    ( 30_000,   105_000, 1_000),  # both sides of the broad low-frequency structure
    ( 70_000,    95_000,   250),  # 75–90 kHz structure
    (155_000,   185_000,   250),  # ~167 kHz dip and ~173 kHz pole
    (195_000,   235_000,   500),  # shoulders on the complete cluster
    (205_000,   215_000,    50),  # 207.83, 209.75 and 213.00 kHz poles
    (216_000,   230_000,   125),  # phase recovery, 220 kHz dip and 225 kHz rebound
    (230_000,   256_000,   500),  # check the far shoulder
    (288_000,   307_000,   200),  # ~296–298 kHz zero/pole
    (312_000,   334_000, 1_000),  # weaker ~325 kHz variation
    (360_000,   440_000, 1_000),  # check weaker structure around 375–435 kHz
    (515_000,   580_000,   500),  # 535–540 kHz dip and ~555 kHz peak
    (549_000,   561_000,   250),
    (580_000, 1_000_000, 1_000),  # previously interrupted upper survey
]
grid_hz = np.unique(np.concatenate([np.arange(lo, hi + 1, step) for lo, hi, step in bands_hz]))
# Visit the upper band early in case the intermediate laser loses lock again.
scout_hz = np.unique(np.r_[np.arange(40_000, 1_000_001, 20_000),
                           np.arange(580_000, 1_000_001, 5_000)])
frequencies_hz = np.r_[scout_hz, np.setdiff1d(grid_hz, scout_hz)]
print(f"{len(frequencies_hz)} frequencies, ~{len(frequencies_hz) * 4 / 60:.0f} min at 4 s/point")
