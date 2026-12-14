// Parallel EQ for flat-P scenario.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd98566, -18'sd74268, -18'sd82172, 18'sd116023, 18'sd84091, -18'sd94059, -18'sd112192, 18'sd54113, 18'sd104069, -18'sd94970, -18'sd122758, 18'sd12473, -18'sd58969, -18'sd128424, -18'sd58600, -18'sd65611, -18'sd52942, 18'sd80682, -18'sd125368, 18'sd25622, -18'sd13117, 18'sd78677};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd76945, -18'sd85983, -18'sd129584, 18'sd16970, -18'sd50393, -18'sd114998, -18'sd78810, 18'sd104417, -18'sd31837, 18'sd77486, 18'sd38425, -18'sd74811, -18'sd27496, -18'sd42903, -18'sd130301, -18'sd87718, 18'sd35534};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{15, 11, 7, 5, 5, 8, 8, 10, 10, 10, 9, 10, 14, 11, 11, 7, 7, 11, 8, 9, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd118447;
localparam integer DIRECT_FRAC = 17;
