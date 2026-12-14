// Co-designed with analog integrator.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd66449, -18'sd66123, 18'sd89249, 18'sd114448, 18'sd79538, -18'sd42870, -18'sd79618, -18'sd13315, 18'sd37952, -18'sd74024, -18'sd85264, -18'sd22181, -18'sd98461, -18'sd83451, -18'sd73111, -18'sd91548, -18'sd58501, 18'sd89067, -18'sd62117, 18'sd74556, 18'sd15566, 18'sd84419};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd68046, -18'sd12906, -18'sd69475, -18'sd88310, -18'sd53525, -18'sd24337, -18'sd87915, 18'sd8327, 18'sd8423, 18'sd71407, 18'sd30744, -18'sd122610, -18'sd32351, -18'sd94039, -18'sd20657, -18'sd72680, 18'sd44913};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{14, 10, 8, 7, 4, 7, 7, 9, 10, 10, 8, 10, 15, 10, 10, 7, 7, 10, 8, 8, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd119938;
localparam integer DIRECT_FRAC = 17;
