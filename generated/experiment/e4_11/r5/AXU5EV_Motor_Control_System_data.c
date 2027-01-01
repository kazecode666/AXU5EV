/*
 * Academic License - for use in teaching, academic research, and meeting
 * course requirements at degree granting institutions only.  Not for
 * government, commercial, or other organizational use.
 *
 * File: AXU5EV_Motor_Control_System_data.c
 *
 * Code generated for Simulink model 'AXU5EV_Motor_Control_System'.
 *
 * Model version                  : 1.192
 * Simulink Coder version         : 26.2 (R2026b) 22-May-2026
 * C/C++ source code generated on : Fri Jan  1 21:29:26 2027
 *
 * Target selection: ert.tlc
 * Embedded hardware selection: ARM Compatible->ARM Cortex-R
 * Code generation objectives: Unspecified
 * Validation result: Not run
 */

#include "AXU5EV_Motor_Control_System.h"

/* Invariant block signals (default storage) */
const ConstB_AXU5EV_Motor_Control_S_T AXU5EV_Motor_Control_Sys_ConstB = {
  1.0,                                 /* '<S8>/Mechanical_Direction' */
  1000.0,                              /* '<S8>/Scale_To_Double' */
  0.001                                /* '<S8>/Nanometres_To_Millimetres' */
};

/* Constant parameters (default storage) */
const ConstP_AXU5EV_Motor_Control_S_T AXU5EV_Motor_Control_Sys_ConstP = {
  /* Expression: ProbeTicks
   * Referenced by: '<S19>/Angle_Init'
   */
  { 1200.0, 236.0, 20.0, 95.0, 205.0, 10.0, 120.0, 4800.0, 7200.0 },

  /* Expression: [0;0;0;0;0;0;1;0]
   * Referenced by: '<S2>/reference_commit'
   */
  { 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0 }
};

/*
 * File trailer for generated code.
 *
 * [EOF]
 */
