// Co-designed with analog integrator.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd82880, -18'sd85200, -18'sd94200, 18'sd73352, 18'sd117814, -18'sd119462, -18'sd67636, 18'sd17071, 18'sd70051, -18'sd37826, -18'sd83244, 18'sd17713, -18'sd69018, -18'sd90470, 18'sd1166, -18'sd76067, -18'sd36439, 18'sd107028, -18'sd49327, -18'sd123523, -18'sd19945, 18'sd72808};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd98457, -18'sd59694, -18'sd79209, -18'sd37005, -18'sd106899, -18'sd114141, -18'sd68498, 18'sd43036, -18'sd57226, 18'sd92838, 18'sd45611, -18'sd82952, 18'sd13237, -18'sd86768, -18'sd1608, -18'sd96353, 18'sd36033};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{15, 11, 7, 4, 6, 8, 7, 9, 9, 10, 9, 10, 14, 11, 11, 7, 7, 11, 9, 8, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd118199;
localparam integer DIRECT_FRAC = 17;
