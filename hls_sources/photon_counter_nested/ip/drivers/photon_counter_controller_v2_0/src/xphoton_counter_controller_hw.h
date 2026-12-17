// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2024.1 (64-bit)
// Tool Version Limit: 2024.05
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2024 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
// ctrl
// 0x00 : reserved
// 0x04 : reserved
// 0x08 : reserved
// 0x0c : reserved
// 0x10 : Data signal of loop_en
//        bit 15~0 - loop_en[15:0] (Read/Write)
//        others   - reserved
// 0x14 : reserved
// 0x18 : Data signal of set_point
//        bit 15~0 - set_point[15:0] (Read/Write)
//        others   - reserved
// 0x1c : reserved
// 0x20 : Data signal of Kp
//        bit 27~0 - Kp[27:0] (Read/Write)
//        others   - reserved
// 0x24 : reserved
// 0x28 : Data signal of Ki
//        bit 27~0 - Ki[27:0] (Read/Write)
//        others   - reserved
// 0x2c : reserved
// 0x30 : Data signal of dac_max_slew
//        bit 15~0 - dac_max_slew[15:0] (Read/Write)
//        others   - reserved
// 0x34 : reserved
// (SC = Self Clear, COR = Clear on Read, TOW = Toggle on Write, COH = Clear on Handshake)

#define XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_LOOP_EN_DATA      0x10
#define XPHOTON_COUNTER_CONTROLLER_CTRL_BITS_LOOP_EN_DATA      16
#define XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_SET_POINT_DATA    0x18
#define XPHOTON_COUNTER_CONTROLLER_CTRL_BITS_SET_POINT_DATA    16
#define XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KP_DATA           0x20
#define XPHOTON_COUNTER_CONTROLLER_CTRL_BITS_KP_DATA           28
#define XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KI_DATA           0x28
#define XPHOTON_COUNTER_CONTROLLER_CTRL_BITS_KI_DATA           28
#define XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_DAC_MAX_SLEW_DATA 0x30
#define XPHOTON_COUNTER_CONTROLLER_CTRL_BITS_DAC_MAX_SLEW_DATA 16

