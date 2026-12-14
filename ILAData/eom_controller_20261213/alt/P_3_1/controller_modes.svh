// Parallel EQ for flat-P scenario.
localparam integer N_MODES = 22;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd94385, -18'sd120999, -18'sd111495, -18'sd109774, -18'sd116514, -18'sd80127, -18'sd47484, -18'sd29853, -18'sd28497, -18'sd11934, -18'sd7442, -18'sd20048, -18'sd15668, -18'sd4398, -18'sd2772, -18'sd9375, -18'sd7218, -18'sd7290, -18'sd17517, -18'sd6918, -18'sd16922, -18'sd16600};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd104276, 18'sd80673, 18'sd109265, 18'sd128011, 18'sd76614, 18'sd96535, 18'sd121858, 18'sd71981, 18'sd73723, 18'sd81477, 18'sd90401, 18'sd96713, 18'sd115943, 18'sd125390, 18'sd85238, 18'sd116268};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{18'sd67759, 18'sd96331, -18'sd87115, 18'sd128882, -18'sd70604, 18'sd67621, -18'sd73317, 18'sd2106, 18'sd72386, 18'sd75376, -18'sd66440, -18'sd13355, -18'sd1908, -18'sd79175, 18'sd69212, -18'sd71914, -18'sd106581, -18'sd93281, -18'sd4889, 18'sd79793, -18'sd85650, -18'sd95450};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, 18'sd0, -18'sd17905, -18'sd115500, -18'sd75579, -18'sd37547, 18'sd38568, -18'sd125599, -18'sd84937, -18'sd77164, 18'sd14220, -18'sd91725, 18'sd8641, -18'sd64137, -18'sd74099, 18'sd109155, 18'sd60262, 18'sd30565};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{17, 10, 4, 3, 3, 2, 10, 9, 9, 11, 10, 8, 9, 10, 12, 9, 10, 9, 7, 12, 7, 8};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{9, 7, 5, 3, 2, 0, 7, 6, 6, 6, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 3, 3};
localparam signed [17:0] DIRECT_GAIN = -18'sd70547;
localparam integer DIRECT_FRAC = 16;
