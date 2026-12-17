// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2024.1 (64-bit)
// Tool Version Limit: 2024.05
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2024 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
#ifndef XPHOTON_COUNTER_CONTROLLER_H
#define XPHOTON_COUNTER_CONTROLLER_H

#ifdef __cplusplus
extern "C" {
#endif

/***************************** Include Files *********************************/
#ifndef __linux__
#include "xil_types.h"
#include "xil_assert.h"
#include "xstatus.h"
#include "xil_io.h"
#else
#include <stdint.h>
#include <assert.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <stddef.h>
#endif
#include "xphoton_counter_controller_hw.h"

/**************************** Type Definitions ******************************/
#ifdef __linux__
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#else
typedef struct {
#ifdef SDT
    char *Name;
#else
    u16 DeviceId;
#endif
    u64 Ctrl_BaseAddress;
} XPhoton_counter_controller_Config;
#endif

typedef struct {
    u64 Ctrl_BaseAddress;
    u32 IsReady;
} XPhoton_counter_controller;

typedef u32 word_type;

/***************** Macros (Inline Functions) Definitions *********************/
#ifndef __linux__
#define XPhoton_counter_controller_WriteReg(BaseAddress, RegOffset, Data) \
    Xil_Out32((BaseAddress) + (RegOffset), (u32)(Data))
#define XPhoton_counter_controller_ReadReg(BaseAddress, RegOffset) \
    Xil_In32((BaseAddress) + (RegOffset))
#else
#define XPhoton_counter_controller_WriteReg(BaseAddress, RegOffset, Data) \
    *(volatile u32*)((BaseAddress) + (RegOffset)) = (u32)(Data)
#define XPhoton_counter_controller_ReadReg(BaseAddress, RegOffset) \
    *(volatile u32*)((BaseAddress) + (RegOffset))

#define Xil_AssertVoid(expr)    assert(expr)
#define Xil_AssertNonvoid(expr) assert(expr)

#define XST_SUCCESS             0
#define XST_DEVICE_NOT_FOUND    2
#define XST_OPEN_DEVICE_FAILED  3
#define XIL_COMPONENT_IS_READY  1
#endif

/************************** Function Prototypes *****************************/
#ifndef __linux__
#ifdef SDT
int XPhoton_counter_controller_Initialize(XPhoton_counter_controller *InstancePtr, UINTPTR BaseAddress);
XPhoton_counter_controller_Config* XPhoton_counter_controller_LookupConfig(UINTPTR BaseAddress);
#else
int XPhoton_counter_controller_Initialize(XPhoton_counter_controller *InstancePtr, u16 DeviceId);
XPhoton_counter_controller_Config* XPhoton_counter_controller_LookupConfig(u16 DeviceId);
#endif
int XPhoton_counter_controller_CfgInitialize(XPhoton_counter_controller *InstancePtr, XPhoton_counter_controller_Config *ConfigPtr);
#else
int XPhoton_counter_controller_Initialize(XPhoton_counter_controller *InstancePtr, const char* InstanceName);
int XPhoton_counter_controller_Release(XPhoton_counter_controller *InstancePtr);
#endif


void XPhoton_counter_controller_Set_loop_en(XPhoton_counter_controller *InstancePtr, u32 Data);
u32 XPhoton_counter_controller_Get_loop_en(XPhoton_counter_controller *InstancePtr);
void XPhoton_counter_controller_Set_set_point(XPhoton_counter_controller *InstancePtr, u32 Data);
u32 XPhoton_counter_controller_Get_set_point(XPhoton_counter_controller *InstancePtr);
void XPhoton_counter_controller_Set_Kp(XPhoton_counter_controller *InstancePtr, u32 Data);
u32 XPhoton_counter_controller_Get_Kp(XPhoton_counter_controller *InstancePtr);
void XPhoton_counter_controller_Set_Ki(XPhoton_counter_controller *InstancePtr, u32 Data);
u32 XPhoton_counter_controller_Get_Ki(XPhoton_counter_controller *InstancePtr);
void XPhoton_counter_controller_Set_dac_max_slew(XPhoton_counter_controller *InstancePtr, u32 Data);
u32 XPhoton_counter_controller_Get_dac_max_slew(XPhoton_counter_controller *InstancePtr);

#ifdef __cplusplus
}
#endif

#endif
