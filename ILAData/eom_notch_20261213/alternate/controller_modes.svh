// Balanced filter plus three additional equalizer sections.
localparam integer N_MODES = 8;
localparam logic signed [17:0] POLE_REAL [0:N_MODES-1] = '{-18'sd67245, -18'sd85309, -18'sd66051, -18'sd27865, -18'sd10525, -18'sd11187, -18'sd2794, -18'sd7862};
localparam logic signed [17:0] POLE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, 18'sd83462, 18'sd69760, 18'sd90822, 18'sd73154, 18'sd83308};
localparam logic signed [17:0] DRIVE_REAL [0:N_MODES-1] = '{-18'sd118609, 18'sd69777, 18'sd97287, -18'sd42071, -18'sd20893, 18'sd73068, -18'sd120460, 18'sd118800};
localparam logic signed [17:0] DRIVE_IMAG [0:N_MODES-1] = '{18'sd0, 18'sd0, 18'sd0, -18'sd72925, -18'sd83104, -18'sd9122, 18'sd60913, 18'sd116789};
localparam integer DRIVE_SHIFT [0:N_MODES-1] = '{3, 0, 12, 5, 6, 9, 12, 10};
localparam integer STATE_SHIFT [0:N_MODES-1] = '{0, 0, 0, 0, 0, 0, 0, 0};
localparam integer POLE_SHIFT [0:N_MODES-1] = '{3, 1, 8, 4, 3, 4, 4, 5};
localparam signed [17:0] DIRECT_GAIN = -18'sd82170;
localparam integer DIRECT_FRAC = 16;
