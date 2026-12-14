// Parallel EQ for flat-P scenario.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd76769, -18'sd73034, -18'sd117445, 18'sd122954, 18'sd80091, -18'sd82318, -18'sd119832, 18'sd42451, 18'sd79592, -18'sd92008, -18'sd72512, 18'sd14451, 18'sd42879, -18'sd66913, -18'sd10505, -18'sd91160, -18'sd67756, 18'sd99628, -18'sd91328, 18'sd36680, -18'sd9022, 18'sd77667};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd58872, -18'sd94308, -18'sd79695, 18'sd15301, -18'sd50903, -18'sd43942, -18'sd111293, 18'sd121385, 18'sd19013, 18'sd96907, 18'sd46311, -18'sd95731, -18'sd62907, -18'sd62057, -18'sd110704, -18'sd90611, 18'sd37743};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{16, 12, 7, 5, 5, 8, 8, 9, 9, 11, 8, 10, 13, 11, 10, 7, 7, 11, 8, 9, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd118216;
localparam integer DIRECT_FRAC = 17;
