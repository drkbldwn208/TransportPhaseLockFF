// Parallel EQ for flat-P scenario.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd78946, -18'sd115292, -18'sd121365, 18'sd69396, 18'sd117913, -18'sd78243, -18'sd91313, -18'sd97804, -18'sd86912, -18'sd126608, -18'sd121838, -18'sd93954, -18'sd45491, -18'sd103306, -18'sd79751, -18'sd114112, -18'sd33711, 18'sd126836, -18'sd78814, 18'sd81337, -18'sd2407, 18'sd75224};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd64775, -18'sd1377, -18'sd64546, 18'sd31110, -18'sd27224, 18'sd30803, -18'sd44532, 18'sd105672, 18'sd120250, 18'sd71005, 18'sd21677, -18'sd67182, 18'sd1187, -18'sd1040, -18'sd87390, -18'sd82586, 18'sd42326};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{17, 14, 8, 5, 5, 9, 10, 11, 12, 11, 9, 10, 18, 10, 9, 7, 6, 10, 7, 8, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd118165;
localparam integer DIRECT_FRAC = 17;
