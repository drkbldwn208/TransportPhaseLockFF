// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2024.1 (64-bit)
// Tool Version Limit: 2024.05
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2024 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
/***************************** Include Files *********************************/
#include "xphoton_counter_controller.h"

/************************** Function Implementation *************************/
#ifndef __linux__
int XPhoton_counter_controller_CfgInitialize(XPhoton_counter_controller *InstancePtr, XPhoton_counter_controller_Config *ConfigPtr) {
    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(ConfigPtr != NULL);

    InstancePtr->Ctrl_BaseAddress = ConfigPtr->Ctrl_BaseAddress;
    InstancePtr->IsReady = XIL_COMPONENT_IS_READY;

    return XST_SUCCESS;
}
#endif

void XPhoton_counter_controller_Set_loop_en(XPhoton_counter_controller *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XPhoton_counter_controller_WriteReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_LOOP_EN_DATA, Data);
}

u32 XPhoton_counter_controller_Get_loop_en(XPhoton_counter_controller *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XPhoton_counter_controller_ReadReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_LOOP_EN_DATA);
    return Data;
}

void XPhoton_counter_controller_Set_set_point(XPhoton_counter_controller *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XPhoton_counter_controller_WriteReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_SET_POINT_DATA, Data);
}

u32 XPhoton_counter_controller_Get_set_point(XPhoton_counter_controller *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XPhoton_counter_controller_ReadReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_SET_POINT_DATA);
    return Data;
}

void XPhoton_counter_controller_Set_Kp(XPhoton_counter_controller *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XPhoton_counter_controller_WriteReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KP_DATA, Data);
}

u32 XPhoton_counter_controller_Get_Kp(XPhoton_counter_controller *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XPhoton_counter_controller_ReadReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KP_DATA);
    return Data;
}

void XPhoton_counter_controller_Set_Ki(XPhoton_counter_controller *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XPhoton_counter_controller_WriteReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KI_DATA, Data);
}

u32 XPhoton_counter_controller_Get_Ki(XPhoton_counter_controller *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XPhoton_counter_controller_ReadReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_KI_DATA);
    return Data;
}

void XPhoton_counter_controller_Set_dac_max_slew(XPhoton_counter_controller *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XPhoton_counter_controller_WriteReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_DAC_MAX_SLEW_DATA, Data);
}

u32 XPhoton_counter_controller_Get_dac_max_slew(XPhoton_counter_controller *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XPhoton_counter_controller_ReadReg(InstancePtr->Ctrl_BaseAddress, XPHOTON_COUNTER_CONTROLLER_CTRL_ADDR_DAC_MAX_SLEW_DATA);
    return Data;
}

