// Co-designed with analog integrator.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd80909, -18'sd67330, -18'sd75216, -18'sd115420, -18'sd79602, -18'sd42358, -18'sd32789, -18'sd6468, -18'sd9609, -18'sd14648, -18'sd22828, -18'sd5364, -18'sd2968, -18'sd6972, -18'sd8169, -18'sd12689, -18'sd14287, -18'sd6968, -18'sd9527, -18'sd17440, -18'sd16807, -18'sd17672};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd70482, 18'sd115930, 18'sd69051, 18'sd79941, 18'sd99182, 18'sd122489, 18'sd69421, 18'sd73294, 18'sd84517, 18'sd92884, 18'sd104025, 18'sd118224, 18'sd126230, 18'sd73450, 18'sd85195, 18'sd109527, 18'sd74377};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd111903, -18'sd114230, -18'sd79888, 18'sd78878, 18'sd123220, -18'sd77507, -18'sd74500, -18'sd60344, 18'sd34208, -18'sd71919, -18'sd86033, -18'sd90675, 18'sd8546, -18'sd115765, -18'sd78128, -18'sd125120, -18'sd39757, 18'sd102683, -18'sd82971, 18'sd28381, 18'sd22759, 18'sd76115};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd102314, -18'sd4225, -18'sd128503, -18'sd118641, -18'sd44372, -18'sd1973, -18'sd71236, -18'sd124956, 18'sd84478, 18'sd76296, 18'sd23357, -18'sd70390, -18'sd42857, -18'sd37978, -18'sd67627, -18'sd96978, 18'sd44691};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{15, 11, 10, 5, 5, 8, 7, 10, 10, 10, 8, 10, 15, 10, 9, 7, 6, 10, 7, 7, 8, 6};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 1, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 2};
localparam signed [17:0] DIRECT_GAIN = -18'sd118110;
localparam integer DIRECT_FRAC = 17;
