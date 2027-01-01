/*
 * Academic License - for use in teaching, academic research, and meeting
 * course requirements at degree granting institutions only.  Not for
 * government, commercial, or other organizational use.
 *
 * File: AXU5EV_Motor_Control_System.c
 *
 * Code generated for Simulink model 'AXU5EV_Motor_Control_System'.
 *
 * Model version                  : 1.191
 * Simulink Coder version         : 26.2 (R2026b) 22-May-2026
 * C/C++ source code generated on : Fri Jan  1 19:38:04 2027
 *
 * Target selection: ert.tlc
 * Embedded hardware selection: ARM Compatible->ARM Cortex-R
 * Code generation objectives: Unspecified
 * Validation result: Not run
 */

#include "AXU5EV_Motor_Control_System.h"
#include <stdbool.h>
#include <stdint.h>
#include "rt_nonfinite.h"
#include <string.h>
#include <math.h>
#include "AXU5EV_Motor_Control_System_private.h"
#include "zero_crossing_types.h"
#include <float.h>
#include "rt_defines.h"

/* Named constants for Chart: '<S19>/Angle_Init' */
#define AXU5EV_Motor_Co_IN_VERIFY_PHASE ((uint8_t)5U)
#define AXU5EV_Motor_Con_IN_ALPHA_START ((uint8_t)1U)
#define AXU5EV_Motor_Con_IN_AXIS_PROBES ((uint8_t)2U)
#define AXU5EV_Motor_Control_Sy_IN_DONE ((uint8_t)3U)
#define AXU5EV_Motor_Control_Sy_IN_IDLE ((uint8_t)4U)
#define AXU5EV_Motor_IN_NO_ACTIVE_CHILD ((uint8_t)0U)

/* Block signals and states (default storage) */
DW_AXU5EV_Motor_Control_Syste_T AXU5EV_Motor_Control_System_DW;

/* Previous zero-crossings (trigger) states */
PrevZCX_AXU5EV_Motor_Control__T AXU5EV_Motor_Control_Sy_PrevZCX;

/* External inputs (root inport signals with default storage) */
ExtU_AXU5EV_Motor_Control_Sys_T AXU5EV_Motor_Control_System_U;

/* External outputs (root outports fed by signals with default storage) */
ExtY_AXU5EV_Motor_Control_Sys_T AXU5EV_Motor_Control_System_Y;

/* Real-time model */
static RT_MODEL_AXU5EV_Motor_Control_T AXU5EV_Motor_Control_System_M_;
RT_MODEL_AXU5EV_Motor_Control_T *const AXU5EV_Motor_Control_System_M =
  &AXU5EV_Motor_Control_System_M_;

/* Forward declaration for local functions */
static double AXU5EV_Motor_Control_System_mod(double x);
static void AXU5EV_Motor_Control__microstep(double s[26], double n, double x,
  double *d, double *q);
static double AXU5EV_Motor_Control_Sy_minimum(const double x[4]);
static double AXU5EV_Motor_Control_Sy_maximum(const double x[3]);
static double AXU5EV_Motor_Control_Syst_mod_k(double x, double y);
static bool AXU5EV_Motor_Control_S_isequaln(double varargin_1, double varargin_2);
void mul_wide_u64(uint64_t in0, uint64_t in1, uint64_t *ptrOutBitsHi, uint64_t
                  *ptrOutBitsLo)
{
  uint64_t in0Hi;
  uint64_t in0Lo;
  uint64_t in1Hi;
  uint64_t in1Lo;
  uint64_t outBitsLo;
  uint64_t productHiLo;
  uint64_t productLoHi;
  in0Hi = in0 >> UINT64_C(32);
  in0Lo = in0 & UINT64_C(4294967295);
  in1Hi = in1 >> UINT64_C(32);
  in1Lo = in1 & UINT64_C(4294967295);
  productHiLo = in0Hi * in1Lo;
  productLoHi = in0Lo * in1Hi;
  in0Lo *= in1Lo;
  in1Lo = UINT64_C(0);
  outBitsLo = (productLoHi << /*MW:OvBitwiseOk*/ UINT64_C(32)) +
    /*MW:OvCarryOk*/ in0Lo;
  if (outBitsLo < in0Lo) {
    in1Lo = UINT64_C(1);
  }

  in0Lo = outBitsLo;
  outBitsLo += /*MW:OvCarryOk*/ productHiLo << /*MW:OvBitwiseOk*/ UINT64_C(32);
  if (outBitsLo < in0Lo) {
    in1Lo++;
  }

  *ptrOutBitsHi = (((productLoHi >> UINT64_C(32)) + (productHiLo >> UINT64_C(32)))
                   + in0Hi * in1Hi) + in1Lo;
  *ptrOutBitsLo = outBitsLo;
}

uint64_t mul_u64_sat(uint64_t a, uint64_t b)
{
  uint64_t result;
  uint64_t u64_chi;
  mul_wide_u64(a, b, &u64_chi, &result);
  if (u64_chi) {
    result = UINT64_MAX;
  }

  return result;
}

double rt_roundd_snf(double u)
{
  double y;
  if (fabs(u) < 4.503599627370496E+15) {
    if (u >= 0.5) {
      y = floor(u + 0.5);
    } else if (u > -0.5) {
      y = u * 0.0;
    } else {
      y = ceil(u - 0.5);
    }
  } else {
    y = u;
  }

  return y;
}

double rt_remd_snf(double u0, double u1)
{
  double y;
  if (rtIsNaN(u0) || rtIsNaN(u1) || rtIsInf(u0)) {
    y = (rtNaN);
  } else if (rtIsInf(u1)) {
    y = u0;
  } else if ((u1 != 0.0) && (u1 != trunc(u1))) {
    double q;
    q = fabs(u0 / u1);
    if (!(fabs(q - floor(q + 0.5)) > DBL_EPSILON * q)) {
      y = 0.0 * u0;
    } else {
      y = fmod(u0, u1);
    }
  } else {
    y = fmod(u0, u1);
  }

  return y;
}

double rt_hypotd_snf(double u0, double u1)
{
  double a;
  double b;
  double y;
  a = fabs(u0);
  b = fabs(u1);
  if (a < b) {
    a /= b;
    y = sqrt(a * a + 1.0) * b;
  } else if (a > b) {
    b /= a;
    y = sqrt(b * b + 1.0) * a;
  } else if (rtIsNaN(b)) {
    y = (rtNaN);
  } else {
    y = a * 1.4142135623730951;
  }

  return y;
}

double rt_atan2d_snf(double u0, double u1)
{
  double y;
  if (rtIsNaN(u0) || rtIsNaN(u1)) {
    y = (rtNaN);
  } else if (rtIsInf(u0) && rtIsInf(u1)) {
    int32_t tmp;
    int32_t tmp_0;
    if (u0 > 0.0) {
      tmp = 1;
    } else {
      tmp = -1;
    }

    if (u1 > 0.0) {
      tmp_0 = 1;
    } else {
      tmp_0 = -1;
    }

    y = atan2(tmp, tmp_0);
  } else if (u1 == 0.0) {
    if (u0 > 0.0) {
      y = RT_PI / 2.0;
    } else if (u0 < 0.0) {
      y = -(RT_PI / 2.0);
    } else {
      y = 0.0;
    }
  } else {
    y = atan2(u0, u1);
  }

  return y;
}

/* Function for Chart: '<S19>/Angle_Init' */
static double AXU5EV_Motor_Control_System_mod(double x)
{
  double r;
  if (rtIsNaN(x)) {
    r = (rtNaN);
  } else if (rtIsInf(x)) {
    r = (rtNaN);
  } else {
    double q;
    q = fabs(x / 6.283185307179586);
    if (fabs(q - floor(q + 0.5)) > 2.220446049250313E-16 * q) {
      r = fmod(x, 6.283185307179586);
    } else {
      r = 0.0;
    }

    if (r == 0.0) {
      r = 0.0;
    } else if (r < 0.0) {
      r += 6.283185307179586;
    }
  }

  return r;
}

/* Function for Chart: '<S19>/Angle_Init' */
static void AXU5EV_Motor_Control__microstep(double s[26], double n, double x,
  double *d, double *q)
{
  double tmp[5];
  double amp;
  double p;
  double residual;
  double t;
  double transverse;
  int32_t i;
  int32_t observe;
  int32_t width;
  static const double b[5] = { 0.0, 0.0, 1.0, -1.0, 0.76 };

  bool guard1;
  *d = 0.0;
  *q = 0.0;
  p = rt_roundd_snf(1000.0 * x);
  if (n == 0.0) {
    memset(&s[0], 0, 26U * sizeof(double));
    for (i = 0; i < 5; i++) {
      s[i + 10] = p;
    }
  }

  if (!(s[18] != 0.0)) {
    s[11] = fmin(s[11], p);
    s[12] = fmax(s[12], p);
    s[22] += fabs(p - s[13]);
    if (rtIsInf(x) || rtIsNaN(x)) {
      s[18] = 1.0;
    } else if (fabs(p - s[13]) > 4.0) {
      s[18] = 1.0;
    } else if (fabs(p) >= 110000.0) {
      s[18] = 2.0;
    } else if (fabs(p - s[10]) > 3000.0) {
      s[18] = 2.0;
    } else if ((n <= 30000.0) && (s[12] - s[11] > 2000.0)) {
      s[18] = 2.0;
    }

    s[13] = p;
    if (rt_remd_snf(n, 50.0) == 0.0) {
      s[15] = fmax(s[15], fabs(p - s[14]));
      s[14] = p;
      if (s[15] > 175.0) {
        s[18] = 3.0;
      }
    }

    if (!(s[18] != 0.0)) {
      if (n < 29000.0) {
        i = (int32_t)fmax(1.0, fmin(4.0, floor((n - 10000.0) / 1200.0) + 2.0));
        t = (n - 10500.0) - ((double)i - 2.0) * 1200.0;
      } else if (n < 39000.0) {
        i = 5;
        t = n - 30050.0;
      } else {
        i = 5;
        t = n - 40050.0;
      }

      width = 95;
      observe = 205;
      if (i == 5) {
        width = 160;
        observe = 210;
        if (t == 1.0) {
          s[24] = 0.0;
        } else if (fabs((t - 1.0) - 210.0) <= 10.0) {
          s[24] = (s[24] + p) - s[9];
        }
      }

      guard1 = false;
      if (1.0 - (double)observe == t) {
        s[16] = p;
        guard1 = true;
      } else if (t == 1.0) {
        s[i + 4] = p;
        if (n == 30051.0) {
          s[23] = p;
        }

        if (fabs(p - s[16]) > 2.0) {
          s[18] = 4.0;
        } else {
          guard1 = true;
        }
      } else {
        if ((i < 5) && ((double)observe + 1.0 == t)) {
          s[i - 1] = (p - s[i + 4] * 2.0) + s[16];
        } else if ((i == 5) && ((double)observe + 11.0 == t)) {
          s[4] = s[24] / 21.0 - (s[9] - s[16]);
          if (s[4] < 40.0) {
            s[18] = 7.0;
          } else if (n < 39000.0) {
            s[20] = s[4];
          } else {
            transverse = (s[4] - s[20]) * 4.0;
            amp = rt_hypotd_snf(s[0] - s[1], s[2] - s[3]) * 0.5;
            residual = ((s[20] - (((s[0] + s[1]) + s[2]) + s[3]) * 0.25) -
                        transverse) - 1.3333333333333333 * amp;
            if ((s[9] - s[23] < 100.0) || ((residual * residual + transverse *
                  transverse) * 6.0 > amp * amp)) {
              s[18] = 9.0;
            }
          }
        }

        guard1 = true;
      }

      if (guard1) {
        if ((t >= 0.0) && (t < width)) {
          t = fmin(20.0, fmin(t, (double)width - t)) * 0.025;
          tmp[0] = 1.0;
          tmp[1] = -1.0;
          tmp[2] = 0.0;
          tmp[3] = 0.0;
          tmp[4] = -0.52 - (double)(n >= 39000.0) * 0.1;
          *d = tmp[i - 1] * t;
          *q = b[i - 1] * t;
        }

        if (n == 30000.0) {
          t = (s[0] - s[1]) * 0.5;
          transverse = (s[2] - s[3]) * 0.5;
          amp = t * t + transverse * transverse;
          residual = fmax(fabs(s[0] + s[1]), fabs(s[2] + s[3]));
          if (amp < 1600.0) {
            s[18] = 5.0;
          } else if (4.0 * residual * residual > amp) {
            s[18] = 6.0;
          } else {
            s[21] = p;
            s[19] = AXU5EV_Motor_Control_System_mod((p - (s[11] + s[12]) * 0.5) *
              0.00020943951023931953 + rt_atan2d_snf(-t, transverse));
            s[17] = AXU5EV_Motor_Control_System_mod(s[19] - p *
              0.00020943951023931953);
          }
        } else if (n == 41879.0) {
          s[24] = p;
          s[25] = p;
        } else if (n > 41879.0) {
          s[24] = fmin(s[24], p);
          s[25] = fmax(s[25], p);
          if (n == 41999.0) {
            if (s[20] < 40.0) {
              s[18] = 8.0;
            } else if (s[25] - s[24] > 2.0) {
              s[18] = 8.0;
            }
          }
        }
      }
    }
  }
}

double rt_powd_snf(double u0, double u1)
{
  double y;
  if (rtIsNaN(u0) || rtIsNaN(u1)) {
    y = (rtNaN);
  } else {
    double tmp;
    double tmp_0;
    tmp = fabs(u0);
    tmp_0 = fabs(u1);
    if (rtIsInf(u1)) {
      if (tmp == 1.0) {
        y = 1.0;
      } else if (tmp > 1.0) {
        if (u1 > 0.0) {
          y = (rtInf);
        } else {
          y = 0.0;
        }
      } else if (u1 > 0.0) {
        y = 0.0;
      } else {
        y = (rtInf);
      }
    } else if (tmp_0 == 0.0) {
      y = 1.0;
    } else if (tmp_0 == 1.0) {
      if (u1 > 0.0) {
        y = u0;
      } else {
        y = 1.0 / u0;
      }
    } else if (u1 == 2.0) {
      y = u0 * u0;
    } else if ((u1 == 0.5) && (u0 >= 0.0)) {
      y = sqrt(u0);
    } else if ((u0 < 0.0) && (u1 > floor(u1))) {
      y = (rtNaN);
    } else {
      y = pow(u0, u1);
    }
  }

  return y;
}

/* Function for MATLAB Function: '<S17>/Host_Core' */
static double AXU5EV_Motor_Control_Sy_minimum(const double x[4])
{
  double ex;
  int32_t idx;
  int32_t k;
  if (!rtIsNaN(x[0])) {
    idx = 1;
  } else {
    idx = 0;
    k = 2;
    while (k < 5) {
      if (!rtIsNaN(x[k - 1])) {
        idx = k;
        break;
      } else {
        k++;
      }
    }
  }

  if (idx == 0) {
    ex = x[0];
  } else {
    ex = x[idx - 1];
    for (k = idx + 1; k < 5; k++) {
      double x_0;
      x_0 = x[k - 1];
      if (ex > x_0) {
        ex = x_0;
      }
    }
  }

  return ex;
}

/* Function for MATLAB Function: '<S17>/Host_Core' */
static double AXU5EV_Motor_Control_Sy_maximum(const double x[3])
{
  double ex;
  int32_t idx;
  int32_t k;
  if (!rtIsNaN(x[0])) {
    idx = 1;
  } else {
    idx = 0;
    k = 2;
    while (k < 4) {
      if (!rtIsNaN(x[k - 1])) {
        idx = k;
        break;
      } else {
        k++;
      }
    }
  }

  if (idx == 0) {
    ex = x[0];
  } else {
    ex = x[idx - 1];
    for (k = idx + 1; k < 4; k++) {
      double x_0;
      x_0 = x[k - 1];
      if (ex < x_0) {
        ex = x_0;
      }
    }
  }

  return ex;
}

/* Function for MATLAB Function: '<S17>/Host_Core' */
static double AXU5EV_Motor_Control_Syst_mod_k(double x, double y)
{
  double r;
  if (y == 0.0) {
    r = x;
    if (x == 0.0) {
      r = y;
    }
  } else if (rtIsNaN(x)) {
    r = (rtNaN);
  } else if (rtIsNaN(y)) {
    r = (rtNaN);
  } else if (rtIsInf(x)) {
    r = (rtNaN);
  } else if (rtIsInf(y)) {
    if (y > 0.0) {
      if (x > 0.0) {
        r = x;
      } else if (x < 0.0) {
        r = y;
      } else {
        r = 0.0;
      }
    } else if (x > 0.0) {
      r = y;
    } else if (x < 0.0) {
      r = x;
    } else {
      r = -0.0;
    }
  } else {
    if (y > floor(y)) {
      double q;
      q = fabs(x / y);
      if (fabs(q - floor(q + 0.5)) > 2.220446049250313E-16 * q) {
        r = fmod(x, y);
      } else {
        r = 0.0;
      }
    } else {
      r = fmod(x, y);
    }

    if (r == 0.0) {
      r = y * 0.0;
    } else if (r < 0.0) {
      if (y > 0.0) {
        r += y;
      }
    } else if ((r > 0.0) && (y < 0.0)) {
      r += y;
    }
  }

  return r;
}

/* Function for MATLAB Function: '<S17>/Host_Core' */
static bool AXU5EV_Motor_Control_S_isequaln(double varargin_1, double varargin_2)
{
  return (varargin_1 == varargin_2) || (rtIsNaN(varargin_1) && rtIsNaN
    (varargin_2));
}

/* Model step function */
void PL_Frame_IRQ(void)
{
  double rtb_clean[20];
  double rtb_TmpSignalConversionAtSFun_h[11];
  double rtb_TmpSignalConversionAtSFunct[10];
  double tmp[4];
  double cfg[3];
  double D;
  double Ta;
  double Tc;
  double V;
  double amp;
  double dx_tmp;
  double enable;
  double ki;
  double kp;
  double profile_idx_0;
  double profile_idx_1;
  double profile_idx_2;
  double rtb_Software_Time_s;
  double s;
  double tick;
  int64_t delta;
  uint64_t id_delta;
  uint64_t qY;
  uint64_t tick_delta;
  int32_t d_0;
  uint32_t duplicate_tmp;
  bool c_0[41];
  bool d[41];
  bool b[20];
  bool c[20];
  bool LogicalOperator;
  bool advance;
  bool clear_allowed_tmp;
  bool clear_allowed_tmp_0;
  bool clear_allowed_tmp_1;
  bool command_valid;
  bool fault_tmp;
  bool guard1;
  bool guard2;
  bool guard3;
  bool guard4;
  bool hard_fault;
  bool new_tick;
  bool permit_tmp;
  bool raw_fault;
  bool rtb_Alignment_Fault_Active_g;
  bool rtb_Alignment_Ready_p;
  bool rtb_Compare;
  bool rtb_Control_Fault;
  bool rtb_LogicalOperator;
  bool rtb_LogicalOperator3;
  bool rtb_LogicalOperator_b;
  bool rtb_Software_Alignment_Permit;
  bool rtb_System_Fault_Not;
  bool rtb_restart_history;

  /* RootInportFunctionCallGenerator generated from: '<Root>/PL_Frame_IRQ' incorporates:
   *  SubSystem: '<Root>/Motor_Control_ISR'
   *
   * Block description for RootInportFunctionCallGenerator generated from '<Root>/PL_Frame_IRQ':
   *  External function-call entry at each accepted 100us ADC/QEP feedback
   *  frame. HW_BINDING_PENDING: physical PL IRQ/GIC registration and atomic
   *  driver binding.
   */
  /* MATLAB Function: '<S5>/Finite_Command' incorporates:
   *  Inport: '<Root>/CommandFrame'
   *
   * Block description for '<Root>/CommandFrame':
   *  Interface version 1, 20 double internal fields. Binder overrides
   *  measured speed/position/fault and disables replay. See AX04 report for
   *  exact field groups.
   */
  for (d_0 = 0; d_0 < 20; d_0++) {
    rtb_clean[d_0] = AXU5EV_Motor_Control_System_U.CommandFrame[d_0];
    b[d_0] = !rtIsInf(AXU5EV_Motor_Control_System_U.CommandFrame[d_0]);
    c[d_0] = !rtIsNaN(AXU5EV_Motor_Control_System_U.CommandFrame[d_0]);
  }

  advance = true;
  d_0 = 0;
  while (d_0 < 20) {
    if (!b[d_0] || !c[d_0]) {
      advance = false;
      break;
    } else {
      d_0++;
    }
  }

  if (!advance) {
    memset(&rtb_clean[0], 0, 20U * sizeof(double));
  }

  /* Outport: '<Root>/continuous_count' incorporates:
   *  MATLAB Function: '<S8>/Frame_And_Count_Guard'
   */
  AXU5EV_Motor_Control_System_Y.continuous_count =
    AXU5EV_Motor_Control_System_DW.total;

  /* MATLAB Function: '<S8>/Frame_And_Count_Guard' */
  advance = false;
  rtb_restart_history = false;

  /* Outport: '<Root>/position_valid' incorporates:
   *  MATLAB Function: '<S8>/Frame_And_Count_Guard'
   */
  AXU5EV_Motor_Control_System_Y.position_valid = false;

  /* Outport: '<Root>/speed_valid' incorporates:
   *  MATLAB Function: '<S8>/Frame_And_Count_Guard'
   */
  AXU5EV_Motor_Control_System_Y.speed_valid = false;

  /* MATLAB Function: '<S8>/Frame_And_Count_Guard' incorporates:
   *  Constant: '<S2>/Encoder_Config_Version'
   *  Constant: '<S2>/Encoder_Forward'
   *  Constant: '<S2>/Encoder_Nanometres_Per_Count'
   *  Constant: '<S2>/Mechanical_Zero_Count'
   *  Inport: '<Root>/encoder_ready'
   *  Inport: '<Root>/illegal_count'
   *  Inport: '<Root>/raw_count'
   *  Inport: '<Root>/sample_id'
   *  Inport: '<Root>/sample_tick'
   *
   * Block description for '<Root>/sample_tick':
   *  uint64 timestamp in the existing 50MHz feedback clock domain, tick
   *  unit 20ns. Belongs to the same frozen frame as sample_id/raw_count.
   */
  AXU5EV_Motor_Control_System_Y.feedback_status = 0U;
  if (!AXU5EV_Motor_Control_System_U.encoder_ready) {
    AXU5EV_Motor_Control_System_DW.initialized = false;
    AXU5EV_Motor_Control_System_DW.filled = 0U;

    /* Outport: '<Root>/history_count' */
    AXU5EV_Motor_Control_System_Y.history_count = 0U;
    rtb_restart_history = true;
    AXU5EV_Motor_Control_System_Y.feedback_status = 16U;
  } else {
    guard1 = false;
    guard2 = false;
    guard3 = false;
    guard4 = false;
    if (AXU5EV_Motor_Control_System_DW.initialized) {
      if (AXU5EV_Motor_Control_System_U.sample_id >=
          AXU5EV_Motor_Control_System_DW.last_id_f) {
        id_delta = (uint64_t)AXU5EV_Motor_Control_System_U.sample_id -
          /*MW:operator MISRA2012:D4.1 CERT-C:INT30-C 'Justifying MISRA C rule violation'*/
          /*MW:OvSatOk*/ AXU5EV_Motor_Control_System_DW.last_id_f;
        if (id_delta > AXU5EV_Motor_Control_System_U.sample_id) {
          id_delta = UINT64_C(0);
        }
      } else {
        id_delta = ((uint64_t)AXU5EV_Motor_Control_System_U.sample_id -
                    AXU5EV_Motor_Control_System_DW.last_id_f) + UINT64_C
          (4294967296);
      }

      if (AXU5EV_Motor_Control_System_U.sample_tick >=
          AXU5EV_Motor_Control_System_DW.last_tick) {
        tick_delta = AXU5EV_Motor_Control_System_U.sample_tick -
          /*MW:operator MISRA2012:D4.1 CERT-C:INT30-C 'Justifying MISRA C rule violation'*/
          /*MW:OvSatOk*/ AXU5EV_Motor_Control_System_DW.last_tick;
        if (tick_delta > AXU5EV_Motor_Control_System_U.sample_tick) {
          tick_delta = UINT64_C(0);
        }
      } else {
        qY = (AXU5EV_Motor_Control_System_U.sample_tick -
              AXU5EV_Motor_Control_System_DW.last_tick) + UINT64_MAX;
        if (qY < UINT64_MAX - AXU5EV_Motor_Control_System_DW.last_tick) {
          qY = UINT64_MAX;
        }

        tick_delta = qY + /*MW:OvSatOk*/ UINT64_C(1);
        if (qY + UINT64_C(1) < qY) {
          tick_delta = UINT64_MAX;
        }
      }

      if ((id_delta == UINT64_C(0)) && (tick_delta == UINT64_C(0))) {
        AXU5EV_Motor_Control_System_Y.feedback_status = 2U;

        /* Outport: '<Root>/position_valid' */
        AXU5EV_Motor_Control_System_Y.position_valid = true;
        if ((AXU5EV_Motor_Control_System_U.raw_count !=
             AXU5EV_Motor_Control_System_DW.last_raw) ||
            (AXU5EV_Motor_Control_System_U.illegal_count !=
             AXU5EV_Motor_Control_System_DW.last_bad)) {
          AXU5EV_Motor_Control_System_DW.initialized = false;
          AXU5EV_Motor_Control_System_DW.filled = 0U;

          /* Outport: '<Root>/position_valid' */
          AXU5EV_Motor_Control_System_Y.position_valid = false;
          rtb_restart_history = true;
          AXU5EV_Motor_Control_System_Y.feedback_status = 82U;
        }

        /* Outport: '<Root>/history_count' incorporates:
         *  Inport: '<Root>/illegal_count'
         *  Inport: '<Root>/raw_count'
         */
        AXU5EV_Motor_Control_System_Y.history_count =
          AXU5EV_Motor_Control_System_DW.filled;
      } else if (AXU5EV_Motor_Control_System_U.illegal_count !=
                 AXU5EV_Motor_Control_System_DW.last_bad) {
        AXU5EV_Motor_Control_System_DW.initialized = false;
        AXU5EV_Motor_Control_System_DW.filled = 0U;

        /* Outport: '<Root>/history_count' */
        AXU5EV_Motor_Control_System_Y.history_count = 0U;
        rtb_restart_history = true;
        AXU5EV_Motor_Control_System_Y.feedback_status = 16U;
      } else if ((id_delta != UINT64_C(500)) || (tick_delta != UINT64_C(5000)))
      {
        if ((id_delta == UINT64_C(0)) || (id_delta > UINT64_C(2147483647)) ||
            (id_delta - id_delta / UINT64_C(500) * UINT64_C(500) != UINT64_C(0))
            || (tick_delta != mul_u64_sat(id_delta, UINT64_C(10)))) {
          AXU5EV_Motor_Control_System_DW.initialized = false;
          AXU5EV_Motor_Control_System_DW.filled = 0U;

          /* Outport: '<Root>/history_count' */
          AXU5EV_Motor_Control_System_Y.history_count = 0U;
          rtb_restart_history = true;
          AXU5EV_Motor_Control_System_Y.feedback_status = 80U;
        } else {
          AXU5EV_Motor_Control_System_DW.filled = 0U;
          rtb_restart_history = true;
          AXU5EV_Motor_Control_System_Y.feedback_status = 4U;
          guard4 = true;
        }
      } else {
        guard4 = true;
      }
    } else {
      AXU5EV_Motor_Control_System_DW.total =
        AXU5EV_Motor_Control_System_U.raw_count;
      if ((uint32_t)AXU5EV_Motor_Control_System_DW.total > 2147483647U) {
        AXU5EV_Motor_Control_System_DW.total -= INT64_C(4294967296);
      }

      AXU5EV_Motor_Control_System_Y.feedback_status = 1U;
      AXU5EV_Motor_Control_System_DW.filled = 0U;
      rtb_restart_history = true;
      guard3 = true;
    }

    if (guard4) {
      delta = (int64_t)AXU5EV_Motor_Control_System_U.raw_count -
        AXU5EV_Motor_Control_System_DW.last_raw;
      if (delta > INT64_C(2147483647)) {
        delta -= INT64_C(4294967296);
      } else if (delta < -INT64_C(2147483648)) {
        delta += INT64_C(4294967296);
      }

      if ((int32_t)delta == INT32_MIN) {
        AXU5EV_Motor_Control_System_DW.initialized = false;
        AXU5EV_Motor_Control_System_DW.filled = 0U;

        /* Outport: '<Root>/history_count' */
        AXU5EV_Motor_Control_System_Y.history_count = 0U;
        rtb_restart_history = true;
        AXU5EV_Motor_Control_System_Y.feedback_status = 48U;
      } else {
        if ((AXU5EV_Motor_Control_System_DW.total < INT64_C(0)) && (delta <
             INT64_MIN - AXU5EV_Motor_Control_System_DW.total)) {
          AXU5EV_Motor_Control_System_DW.total = INT64_MIN;
        } else if ((AXU5EV_Motor_Control_System_DW.total > INT64_C(0)) && (delta
                    > INT64_MAX - AXU5EV_Motor_Control_System_DW.total)) {
          AXU5EV_Motor_Control_System_DW.total = INT64_MAX;
        } else {
          AXU5EV_Motor_Control_System_DW.total += delta;
        }

        guard3 = true;
      }
    }

    if (guard3) {
      clear_allowed_tmp = (!AXU5EV_Motor_Control_System_DW.initialized ||
                           (AXU5EV_Motor_Control_System_DW.old_zero != 0U));
      if (clear_allowed_tmp || AXU5EV_Motor_Control_System_DW.old_reverse ||
          (AXU5EV_Motor_Control_System_DW.old_version != 1U) ||
          (AXU5EV_Motor_Control_System_DW.old_scale != 1000U)) {
        if (clear_allowed_tmp) {
          delta = AXU5EV_Motor_Control_System_U.raw_count;
          if (AXU5EV_Motor_Control_System_U.raw_count > 2147483647U) {
            delta = AXU5EV_Motor_Control_System_U.raw_count - INT64_C(4294967296);
          }

          if ((int32_t)delta == INT32_MIN) {
            AXU5EV_Motor_Control_System_DW.initialized = false;
            AXU5EV_Motor_Control_System_DW.filled = 0U;

            /* Outport: '<Root>/history_count' */
            AXU5EV_Motor_Control_System_Y.history_count = 0U;
            rtb_restart_history = true;
            AXU5EV_Motor_Control_System_Y.feedback_status = 48U;
          } else {
            if ((AXU5EV_Motor_Control_System_DW.total >= INT64_C(0)) && (delta <
                 AXU5EV_Motor_Control_System_DW.total - INT64_MAX)) {
              AXU5EV_Motor_Control_System_DW.origin = INT64_MAX;
            } else if ((AXU5EV_Motor_Control_System_DW.total < INT64_C(0)) &&
                       (delta > AXU5EV_Motor_Control_System_DW.total - INT64_MIN))
            {
              AXU5EV_Motor_Control_System_DW.origin = INT64_MIN;
            } else {
              AXU5EV_Motor_Control_System_DW.origin =
                AXU5EV_Motor_Control_System_DW.total - delta;
            }

            guard2 = true;
          }
        } else {
          guard2 = true;
        }
      } else {
        guard1 = true;
      }
    }

    if (guard2) {
      if (AXU5EV_Motor_Control_System_DW.initialized) {
        AXU5EV_Motor_Control_System_Y.feedback_status |= 8U;
      }

      AXU5EV_Motor_Control_System_DW.filled = 0U;
      rtb_restart_history = true;
      guard1 = true;
    }

    if (guard1) {
      AXU5EV_Motor_Control_System_DW.initialized = true;
      AXU5EV_Motor_Control_System_DW.last_raw =
        AXU5EV_Motor_Control_System_U.raw_count;
      AXU5EV_Motor_Control_System_DW.last_id_f =
        AXU5EV_Motor_Control_System_U.sample_id;
      AXU5EV_Motor_Control_System_DW.last_tick =
        AXU5EV_Motor_Control_System_U.sample_tick;
      AXU5EV_Motor_Control_System_DW.last_bad =
        AXU5EV_Motor_Control_System_U.illegal_count;
      AXU5EV_Motor_Control_System_DW.old_zero = 0U;
      AXU5EV_Motor_Control_System_DW.old_reverse = false;
      AXU5EV_Motor_Control_System_DW.old_version = 1U;
      AXU5EV_Motor_Control_System_DW.old_scale = 1000U;
      if (AXU5EV_Motor_Control_System_DW.filled < 51) {
        AXU5EV_Motor_Control_System_DW.filled++;
      }

      /* Outport: '<Root>/continuous_count' incorporates:
       *  Constant: '<S2>/Encoder_Config_Version'
       *  Constant: '<S2>/Encoder_Forward'
       *  Constant: '<S2>/Encoder_Nanometres_Per_Count'
       *  Constant: '<S2>/Mechanical_Zero_Count'
       *  Inport: '<Root>/illegal_count'
       *  Inport: '<Root>/raw_count'
       *  Inport: '<Root>/sample_id'
       *  Inport: '<Root>/sample_tick'
       *
       * Block description for '<Root>/sample_tick':
       *  uint64 timestamp in the existing 50MHz feedback clock domain, tick
       *  unit 20ns. Belongs to the same frozen frame as sample_id/raw_count.
       */
      AXU5EV_Motor_Control_System_Y.continuous_count =
        AXU5EV_Motor_Control_System_DW.total;
      advance = true;

      /* Outport: '<Root>/position_valid' */
      AXU5EV_Motor_Control_System_Y.position_valid = true;

      /* Outport: '<Root>/speed_valid' */
      AXU5EV_Motor_Control_System_Y.speed_valid =
        (AXU5EV_Motor_Control_System_DW.filled == 51);

      /* Outport: '<Root>/history_count' */
      AXU5EV_Motor_Control_System_Y.history_count =
        AXU5EV_Motor_Control_System_DW.filled;
    }
  }

  /* Sum: '<S8>/Continuous_Position_Count' incorporates:
   *  Outport: '<Root>/continuous_count'
   */
  delta = AXU5EV_Motor_Control_System_Y.continuous_count -
    AXU5EV_Motor_Control_System_DW.origin;

  /* Switch: '<S8>/New_Frame_Position' */
  if (advance) {
    /* Outport: '<Root>/position_mm' incorporates:
     *  DataTypeConversion: '<S8>/Position_Count_To_Double'
     *  Product: '<S8>/Position_Millimetres'
     *  Sum: '<S8>/Continuous_Position_Count'
     */
    AXU5EV_Motor_Control_System_Y.position_mm = (double)delta *
      AXU5EV_Motor_Control_Sys_ConstB.Nanometres_To_Millimetres *
      AXU5EV_Motor_Control_Sys_ConstB.Mechanical_Direction;
  } else {
    /* Outport: '<Root>/position_mm' incorporates:
     *  UnitDelay: '<S8>/Position_Hold'
     */
    AXU5EV_Motor_Control_System_Y.position_mm =
      AXU5EV_Motor_Control_System_DW.Position_Hold_DSTATE;
  }

  /* End of Switch: '<S8>/New_Frame_Position' */

  /* MATLAB Function: '<S2>/Frame_And_Fault_Qualification' incorporates:
   *  Constant: '<S2>/Hard_Travel_Max_mm'
   *  Constant: '<S2>/Hard_Travel_Min_mm'
   *  DataStoreRead: '<S2>/Controller_Initialized'
   *  Inport: '<Root>/CommandFrame'
   *  Inport: '<Root>/ERRI_n'
   *  Inport: '<Root>/ERRU_n'
   *  Inport: '<Root>/clear_fault'
   *  Inport: '<Root>/current_valid'
   *  Logic: '<S13>/Clear_Only_When_Raw_Healthy'
   *  MATLAB Function: '<S18>/Travel_Safety_Manager'
   *  MATLAB Function: '<S2>/Alignment_Permit'
   *  Outport: '<Root>/feedback_status'
   *  Outport: '<Root>/position_mm'
   *  Outport: '<Root>/position_valid'
   *
   * Block description for '<S2>/Controller_Initialized':
   *  Initialized records software initialization only. Physical feedback,
   *  current establishment and hardware binding are separate.
   *
   * Block description for '<Root>/CommandFrame':
   *  Interface version 1, 20 double internal fields. Binder overrides
   *  measured speed/position/fault and disables replay. See AX04 report for
   *  exact field groups.
   *
   * Block description for '<S18>/Travel_Safety_Manager':
   *  Soft +/-110 mm acts on the final speed reference before Speed_Loop and
   *  permits inward motion. Direct Iq test does not share this soft-speed
   *  limiting path. Hard +/-120 mm inclusive latches until qualified
   *  explicit clear. Mechanical encoder origin is independent of the
   *  electrical alignment offset.
   *
   * Block description for '<Root>/feedback_status':
   *  PS feedback diagnostics. uint32 bits 0 startup, 1 duplicate, 2 missing
   *  frame, 3 configuration/history reset, 4 invalid encoder, 5 ambiguous
   *  half-wrap, 6 resynchronize.
   */
  duplicate_tmp = AXU5EV_Motor_Control_System_Y.feedback_status & 2U;
  rtb_Control_Fault = (!AXU5EV_Motor_Control_System_Y.position_valid ||
                       !AXU5EV_Motor_Control_System_U.current_valid ||
                       ((AXU5EV_Motor_Control_System_Y.feedback_status & 116U)
                        != 0U));
  rtb_System_Fault_Not = !AXU5EV_Motor_Control_System_U.ERRI_n;
  LogicalOperator = !AXU5EV_Motor_Control_System_U.ERRU_n;
  raw_fault = (rtb_System_Fault_Not || LogicalOperator);

  /* Outputs for Enabled SubSystem: '<S2>/Qualified_Runtime' incorporates:
   *  EnablePort: '<S10>/Qualified_Frame_Enable'
   */
  /* Outputs for Enabled SubSystem: '<S10>/Motion_Control' incorporates:
   *  EnablePort: '<S18>/New_Frame_Only'
   */
  rtb_LogicalOperator3 = ((AXU5EV_Motor_Control_System_Y.position_mm >= 120.0) ||
    (AXU5EV_Motor_Control_System_Y.position_mm <= -120.0));

  /* End of Outputs for SubSystem: '<S10>/Motion_Control' */
  /* End of Outputs for SubSystem: '<S2>/Qualified_Runtime' */
  hard_fault = (AXU5EV_Motor_Control_System_Y.position_valid &&
                rtb_LogicalOperator3);
  command_valid = true;
  d_0 = 0;
  while (d_0 < 20) {
    if (!b[d_0] || !c[d_0]) {
      command_valid = false;
      break;
    } else {
      d_0++;
    }
  }

  clear_allowed_tmp = (AXU5EV_Motor_Control_System_DW.Initialized &&
                       AXU5EV_Motor_Control_System_Y.position_valid &&
                       (duplicate_tmp == 0U));
  clear_allowed_tmp_0 = !raw_fault;
  clear_allowed_tmp_1 = !hard_fault;
  rtb_LogicalOperator_b = (clear_allowed_tmp &&
    AXU5EV_Motor_Control_System_U.clear_fault && clear_allowed_tmp_0 &&
    clear_allowed_tmp_1 && !rtb_Control_Fault && command_valid &&
    (AXU5EV_Motor_Control_System_U.CommandFrame[7] == 0.0));
  fault_tmp = !rtb_LogicalOperator_b;
  AXU5EV_Motor_Control_System_DW.fault = (fault_tmp && (raw_fault || hard_fault ||
    rtb_Control_Fault || !command_valid || AXU5EV_Motor_Control_System_DW.fault));

  /* Logic: '<S13>/External_Fault_Latch_OR' incorporates:
   *  Logic: '<S13>/Clear_Only_When_Raw_Healthy'
   *  Logic: '<S13>/External_Fault_OR'
   *  Logic: '<S13>/Retain_Unless_Safe_Clear'
   *  Logic: '<S13>/Retained_External_Fault'
   *  UnitDelay: '<S13>/External_Fault_Latch_Z'
   */
  AXU5EV_Motor_Control_System_DW.External_Fault_Latch_Z_DSTATE = (raw_fault ||
    (AXU5EV_Motor_Control_System_DW.External_Fault_Latch_Z_DSTATE && (fault_tmp ||
    rtb_System_Fault_Not || LogicalOperator)));

  /* Logic: '<S2>/Control_Fault' incorporates:
   *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
   */
  rtb_Control_Fault = (AXU5EV_Motor_Control_System_DW.fault ||
                       AXU5EV_Motor_Control_System_DW.External_Fault_Latch_Z_DSTATE);

  /* Delay: '<S8>/Speed_Window_Delay' incorporates:
   *  Sum: '<S8>/Continuous_Position_Count'
   */
  if (advance) {
    AXU5EV_Motor_Control_System_DW.icLoad = (rtb_restart_history ||
      AXU5EV_Motor_Control_System_DW.icLoad);
    if (AXU5EV_Motor_Control_System_DW.icLoad) {
      for (d_0 = 0; d_0 < 50; d_0++) {
        AXU5EV_Motor_Control_System_DW.Speed_Window_Delay_DSTATE[d_0] = delta;
      }
    }

    /* Delay: '<S8>/Speed_Window_Delay' incorporates:
     *  Sum: '<S8>/Continuous_Position_Count'
     */
    AXU5EV_Motor_Control_System_DW.Speed_Window_Delay =
      AXU5EV_Motor_Control_System_DW.Speed_Window_Delay_DSTATE[0];
  }

  /* End of Delay: '<S8>/Speed_Window_Delay' */

  /* Switch: '<S8>/Qualified_Speed' incorporates:
   *  Outport: '<Root>/speed_valid'
   */
  if (AXU5EV_Motor_Control_System_Y.speed_valid) {
    /* Outport: '<Root>/speed_mm_s' incorporates:
     *  DataTypeConversion: '<S8>/Difference_To_Double'
     *  Delay: '<S8>/Speed_Window_Delay'
     *  Gain: '<S8>/Speed_From_Feedback_Window'
     *  Product: '<S8>/Displacement_Millimetres'
     *  Sum: '<S8>/Continuous_Position_Count'
     *  Sum: '<S8>/Count_Difference_Over_Speed_Window'
     */
    AXU5EV_Motor_Control_System_Y.speed_mm_s = (double)(delta -
      AXU5EV_Motor_Control_System_DW.Speed_Window_Delay) *
      AXU5EV_Motor_Control_Sys_ConstB.Nanometres_To_Millimetres *
      AXU5EV_Motor_Control_Sys_ConstB.Mechanical_Direction * 200.0;
  } else {
    /* Outport: '<Root>/speed_mm_s' incorporates:
     *  Constant: '<S8>/Unqualified_Speed_Zero'
     */
    AXU5EV_Motor_Control_System_Y.speed_mm_s = 0.0;
  }

  /* End of Switch: '<S8>/Qualified_Speed' */

  /* SignalConversion generated from: '<S2>/request_freset' incorporates:
   *  Inport: '<Root>/request_freset'
   *  Logic: '<S7>/Outside_Driver_Reset'
   *  MATLAB Function: '<S2>/Alignment_Permit'
   *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
   */
  raw_fault = !AXU5EV_Motor_Control_System_U.request_freset;

  /* Logic: '<S7>/Reset_Or_System_Inhibit' incorporates:
   *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
   */
  hard_fault = !AXU5EV_Motor_Control_System_DW.fault;

  /* Logic: '<S7>/System_Fault_Not' incorporates:
   *  Logic: '<S7>/Reset_Or_System_Inhibit'
   *  SignalConversion generated from: '<S2>/request_freset'
   */
  rtb_System_Fault_Not = (hard_fault && raw_fault);

  /* Logic: '<S7>/RELCON_Safe_Enable' incorporates:
   *  Inport: '<Root>/request_relcon'
   */
  rtb_restart_history = (AXU5EV_Motor_Control_System_U.request_relcon &&
    rtb_System_Fault_Not);

  /* Logic: '<S7>/ENCON_Safe_Enable' incorporates:
   *  Inport: '<Root>/request_encon'
   */
  rtb_System_Fault_Not = (AXU5EV_Motor_Control_System_U.request_encon &&
    rtb_System_Fault_Not);

  /* Logic: '<S7>/Logical Operator' incorporates:
   *  Inport: '<Root>/request_oe_disable'
   *  Logic: '<S7>/Fault_OE_Inhibit_Outside_Reset'
   *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
   */
  LogicalOperator = (AXU5EV_Motor_Control_System_U.request_oe_disable ||
                     (AXU5EV_Motor_Control_System_DW.fault && raw_fault));

  /* MATLAB Function: '<S2>/Alignment_Permit' incorporates:
   *  DataStoreRead: '<S2>/Controller_Initialized'
   *  Inport: '<Root>/CommandFrame'
   *  Inport: '<Root>/current_valid'
   *  MATLAB Function: '<S2>/Reference_Commit'
   *  Outport: '<Root>/history_count'
   *  Outport: '<Root>/position_valid'
   *  Outport: '<Root>/speed_valid'
   *
   * Block description for '<S2>/Controller_Initialized':
   *  Initialized records software initialization only. Physical feedback,
   *  current establishment and hardware binding are separate.
   *
   * Block description for '<Root>/CommandFrame':
   *  Interface version 1, 20 double internal fields. Binder overrides
   *  measured speed/position/fault and disables replay. See AX04 report for
   *  exact field groups.
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  fault_tmp = (rtb_restart_history && rtb_System_Fault_Not && !LogicalOperator);
  permit_tmp = !(AXU5EV_Motor_Control_System_U.CommandFrame[17] > 0.5);
  rtb_Software_Alignment_Permit = (AXU5EV_Motor_Control_System_DW.Initialized &&
    (AXU5EV_Motor_Control_System_Y.position_valid &&
     AXU5EV_Motor_Control_System_U.current_valid &&
     (AXU5EV_Motor_Control_System_Y.speed_valid || ((duplicate_tmp != 0U) &&
    (AXU5EV_Motor_Control_System_Y.history_count >= 51)))) && !rtb_Control_Fault
    && ((AXU5EV_Motor_Control_System_U.CommandFrame[7] > 0.5) &&
        ((AXU5EV_Motor_Control_System_U.CommandFrame[15] > 0.5) && (fault_tmp &&
    raw_fault && permit_tmp && !(AXU5EV_Motor_Control_System_U.CommandFrame[8]
    != 0.0)))));

  /* Outputs for Enabled SubSystem: '<S2>/Qualified_Runtime' incorporates:
   *  EnablePort: '<S10>/Qualified_Frame_Enable'
   */
  /* Logic: '<S2>/Runtime_Advance_Or_Safety' incorporates:
   *  DataStoreRead: '<S2>/Controller_Initialized'
   *  MATLAB Function: '<S2>/Alignment_Permit'
   *
   * Block description for '<S2>/Controller_Initialized':
   *  Initialized records software initialization only. Physical feedback,
   *  current establishment and hardware binding are separate.
   */
  if (clear_allowed_tmp || (AXU5EV_Motor_Control_System_DW.Initialized &&
       !rtb_Software_Alignment_Permit)) {
    /* Logic: '<S10>/Alignment_Fault_Active' incorporates:
     *  DataTypeConversion: '<S5>/Fault_Double'
     */
    rtb_Alignment_Fault_Active_g = ((rtb_clean[15] != 0.0) && rtb_Control_Fault);

    /* Logic: '<S16>/Software_Alignment_Permit' */
    rtb_Software_Alignment_Permit = ((rtb_clean[15] != 0.0) &&
      rtb_Software_Alignment_Permit);

    /* Chart: '<S19>/Angle_Init' incorporates:
     *  DataTypeConversion: '<S5>/Fault_Double'
     *  Outport: '<Root>/position_mm'
     */
    if (AXU5EV_Motor_Control_System_DW.temporalCounter_i1 < UINT32_MAX) {
      AXU5EV_Motor_Control_System_DW.temporalCounter_i1++;
    }

    if (AXU5EV_Motor_Control_System_DW.is_active_c3_AXU5EV_Motor_Contr == 0) {
      AXU5EV_Motor_Control_System_DW.is_active_c3_AXU5EV_Motor_Contr = 1U;
      AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
        AXU5EV_Motor_Control_Sy_IN_IDLE;
      AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
      AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
      AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
      AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
      AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
      AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
    } else {
      switch (AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst) {
       case AXU5EV_Motor_Con_IN_ALPHA_START:
        if ((rtb_clean[17] > 0.5) || ((double)rtb_Control_Fault > 0.5) ||
            !rtb_Software_Alignment_Permit ||
            (AXU5EV_Motor_Control_System_DW.probe[18] != 0.0)) {
          AXU5EV_Motor_Control_System_DW.theta_offset_mem = 0.0;
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
          AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Control_Sy_IN_IDLE;
          AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
          AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
        } else if (AXU5EV_Motor_Control_System_DW.temporalCounter_i1 >= 10000U)
        {
          AXU5EV_Motor_Control_System_DW.temporalCounter_i1 = 0U;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Con_IN_AXIS_PROBES;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 2.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            AXU5EV_Motor_Control_System_DW.k0,
            AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0++;
        } else {
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 1.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            AXU5EV_Motor_Control_System_DW.k0,
            AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0++;
        }
        break;

       case AXU5EV_Motor_Con_IN_AXIS_PROBES:
        if ((rtb_clean[17] > 0.5) || ((double)rtb_Control_Fault > 0.5) ||
            !rtb_Software_Alignment_Permit ||
            (AXU5EV_Motor_Control_System_DW.probe[18] != 0.0)) {
          AXU5EV_Motor_Control_System_DW.theta_offset_mem = 0.0;
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
          AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Control_Sy_IN_IDLE;
          AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
          AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
        } else if (AXU5EV_Motor_Control_System_DW.temporalCounter_i1 >= 20000U)
        {
          AXU5EV_Motor_Control_System_DW.x_align_mm_latch =
            AXU5EV_Motor_Control_System_Y.position_mm;
          AXU5EV_Motor_Control_System_DW.temporalCounter_i1 = 0U;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Co_IN_VERIFY_PHASE;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 3.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            AXU5EV_Motor_Control_System_DW.k0,
            AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0++;
          AXU5EV_Motor_Control_System_DW.theta_offset_mem =
            AXU5EV_Motor_Control_System_DW.probe[17];
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto =
            AXU5EV_Motor_Control_System_DW.theta_offset_mem;
        } else {
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 2.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            AXU5EV_Motor_Control_System_DW.k0,
            AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0++;
        }
        break;

       case AXU5EV_Motor_Control_Sy_IN_DONE:
        if ((rtb_clean[17] > 0.5) || ((double)rtb_Control_Fault > 0.5)) {
          AXU5EV_Motor_Control_System_DW.theta_offset_mem = 0.0;
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
          AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Control_Sy_IN_IDLE;
          AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
          AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
        } else {
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 1.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 4.0;
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto =
            AXU5EV_Motor_Control_System_DW.theta_offset_mem;
        }
        break;

       case AXU5EV_Motor_Control_Sy_IN_IDLE:
        if (AXU5EV_Motor_Control_System_DW.Start_Armed && (rtb_clean[16] > 0.5) &&
            rtb_Software_Alignment_Permit && (rtb_clean[17] < 0.5) && ((double)
             rtb_Control_Fault < 0.5)) {
          AXU5EV_Motor_Control_System_DW.Start_Armed = false;
          AXU5EV_Motor_Control_System_DW.temporalCounter_i1 = 0U;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Con_IN_ALPHA_START;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 1.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            0.0, AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0 = 1.0;
        } else {
          AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
        }
        break;

       default:
        /* case IN_VERIFY_PHASE: */
        if ((rtb_clean[17] > 0.5) || ((double)rtb_Control_Fault > 0.5) ||
            !rtb_Software_Alignment_Permit ||
            (AXU5EV_Motor_Control_System_DW.probe[18] != 0.0)) {
          AXU5EV_Motor_Control_System_DW.theta_offset_mem = 0.0;
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
          AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Control_Sy_IN_IDLE;
          AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
          AXU5EV_Motor_Control_System_DW.Start_Armed = (rtb_clean[16] < 0.5);
        } else if ((AXU5EV_Motor_Control_System_DW.temporalCounter_i1 >= 12000U)
                   && (AXU5EV_Motor_Control_System_DW.probe[18] == 0.0)) {
          AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
            AXU5EV_Motor_Control_Sy_IN_DONE;
          AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 1.0;
          AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 4.0;
        } else {
          AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 1.0;
          AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
          AXU5EV_Motor_Control_System_DW.Init_State_Num = 3.0;
          AXU5EV_Motor_Control__microstep(AXU5EV_Motor_Control_System_DW.probe,
            AXU5EV_Motor_Control_System_DW.k0,
            AXU5EV_Motor_Control_System_Y.position_mm,
            &AXU5EV_Motor_Control_System_DW.id_init_ref,
            &AXU5EV_Motor_Control_System_DW.iq_init_ref);
          AXU5EV_Motor_Control_System_DW.k0++;
          AXU5EV_Motor_Control_System_DW.theta_offset_mem =
            AXU5EV_Motor_Control_System_DW.probe[17];
          AXU5EV_Motor_Control_System_DW.Theta_Offset_auto =
            AXU5EV_Motor_Control_System_DW.theta_offset_mem;
        }
        break;
      }
    }

    /* End of Chart: '<S19>/Angle_Init' */

    /* Logic: '<S10>/Not_Alignment_Enable' incorporates:
     *  Logic: '<S10>/Alignment_Reset_Active'
     */
    rtb_Alignment_Ready_p = !(rtb_clean[15] != 0.0);

    /* Logic: '<S10>/Init_Done_Or_Bypass' incorporates:
     *  Logic: '<S10>/Not_Alignment_Enable'
     */
    rtb_Software_Alignment_Permit = (rtb_Alignment_Ready_p ||
      (AXU5EV_Motor_Control_System_DW.Init_Done != 0.0));

    /* Logic: '<S10>/Alignment_Ready' incorporates:
     *  Logic: '<S10>/Alignment_Reset_Active'
     *  Logic: '<S10>/Not_Alignment_Fault'
     *  Logic: '<S10>/Not_Alignment_Reset'
     */
    rtb_Alignment_Ready_p = (!rtb_Alignment_Fault_Active_g &&
      rtb_Software_Alignment_Permit && (rtb_Alignment_Ready_p || !(rtb_clean[17]
      != 0.0)));

    /* Outputs for Enabled SubSystem: '<S10>/Motion_Control' incorporates:
     *  EnablePort: '<S18>/New_Frame_Only'
     */
    /* Outputs for Enabled SubSystem: '<S10>/Host_New_Frame' incorporates:
     *  EnablePort: '<S17>/New_Frame_Only'
     */
    if (clear_allowed_tmp) {
      /* Gain: '<S17>/Software_Time_s' incorporates:
       *  UnitDelay: '<S17>/Software_Tick'
       */
      rtb_Software_Time_s = 0.0001 *
        AXU5EV_Motor_Control_System_DW.Software_Tick_DSTATE;
      for (d_0 = 0; d_0 < 7; d_0++) {
        /* SignalConversion generated from: '<S21>/ SFunction ' incorporates:
         *  MATLAB Function: '<S17>/Host_Core'
         */
        rtb_TmpSignalConversionAtSFun_h[d_0] = rtb_clean[d_0];
      }

      /* MATLAB Function: '<S17>/Host_Core' */
      AXU5EV_Motor_Control_System_DW.vdc = 48.0;
      AXU5EV_Motor_Control_System_DW.load_N = 0.0;
      AXU5EV_Motor_Control_System_DW.id_ref_cmd =
        rtb_TmpSignalConversionAtSFun_h[2];
      AXU5EV_Motor_Control_System_DW.iq_test_mode =
        rtb_TmpSignalConversionAtSFun_h[3];
      AXU5EV_Motor_Control_System_DW.iq_test_ref =
        rtb_TmpSignalConversionAtSFun_h[4];
      AXU5EV_Motor_Control_System_DW.Position_Loop_EN =
        rtb_TmpSignalConversionAtSFun_h[5];
      AXU5EV_Motor_Control_System_DW.Close_Loop_EN =
        rtb_TmpSignalConversionAtSFun_h[6];

      /* Switch: '<S5>/Fault_Disables_PWM_Request' */
      if (rtb_Control_Fault) {
        /* MATLAB Function: '<S17>/Host_Core' incorporates:
         *  Constant: '<S5>/Fault_PWM_Off'
         */
        AXU5EV_Motor_Control_System_DW.PWM_EN = 0.0;
      } else {
        /* MATLAB Function: '<S17>/Host_Core' */
        AXU5EV_Motor_Control_System_DW.PWM_EN = rtb_clean[7];
      }

      /* End of Switch: '<S5>/Fault_Disables_PWM_Request' */

      /* MATLAB Function: '<S17>/Host_Core' incorporates:
       *  Inport: '<Root>/CommandFrame'
       *  Inport: '<Root>/motion_limits'
       *  Logic: '<S5>/Effective_PI_Reset'
       *  Logic: '<S5>/Speed_Not_Qualified'
       *  MATLAB Function: '<S5>/Finite_Command'
       *  Outport: '<Root>/speed_valid'
       *
       * Block description for '<Root>/CommandFrame':
       *  Interface version 1, 20 double internal fields. Binder overrides
       *  measured speed/position/fault and disables replay. See AX04 report for
       *  exact field groups.
       */
      d_0 = ((AXU5EV_Motor_Control_System_U.CommandFrame[8] != 0.0) ||
             rtb_Control_Fault || !AXU5EV_Motor_Control_System_Y.speed_valid);
      if (AXU5EV_Motor_Control_System_U.motion_limits[0] > 0.0) {
        AXU5EV_Motor_Control_System_Y.v_pos_mm_s = fmin(30.0,
          AXU5EV_Motor_Control_System_U.motion_limits[0]);
        ki = fmin(AXU5EV_Motor_Control_System_Y.v_pos_mm_s,
                  AXU5EV_Motor_Control_System_U.motion_limits[1]);
        profile_idx_0 = fmin(ki, AXU5EV_Motor_Control_System_U.motion_limits[2]);
        profile_idx_1 = AXU5EV_Motor_Control_System_U.motion_limits[3];
        profile_idx_2 = AXU5EV_Motor_Control_System_U.motion_limits[4];
      } else {
        AXU5EV_Motor_Control_System_Y.v_pos_mm_s = 20.0;
        ki = 20.0;
        profile_idx_0 = 20.0;
        profile_idx_1 = 200.0;
        profile_idx_2 = 1000.0;
      }

      AXU5EV_Motor_Control_System_DW.v_ref_cmd = fmin
        (AXU5EV_Motor_Control_System_Y.v_pos_mm_s, fmax
         (-AXU5EV_Motor_Control_System_Y.v_pos_mm_s,
          rtb_TmpSignalConversionAtSFun_h[1]));

      /* Outport: '<Root>/v_plan_mm_s' incorporates:
       *  MATLAB Function: '<S17>/Host_Core'
       */
      AXU5EV_Motor_Control_System_Y.v_plan_mm_s = 0.0;

      /* MATLAB Function: '<S17>/Host_Core' incorporates:
       *  Outport: '<Root>/position_mm'
       *  SignalConversion generated from: '<S21>/ SFunction '
       */
      if (AXU5EV_Motor_Control_System_DW.move_state[0] == 0.0) {
        AXU5EV_Motor_Control_System_DW.move_state[22] = profile_idx_0;
        AXU5EV_Motor_Control_System_DW.move_state[23] = profile_idx_1;
        AXU5EV_Motor_Control_System_DW.move_state[24] = profile_idx_2;
        AXU5EV_Motor_Control_System_DW.move_state[0] = 1.0;
        AXU5EV_Motor_Control_System_DW.move_state[1] = rtb_clean[10];
        AXU5EV_Motor_Control_System_DW.move_state[2] =
          AXU5EV_Motor_Control_System_Y.position_mm;
        AXU5EV_Motor_Control_System_DW.move_state[3] =
          AXU5EV_Motor_Control_System_Y.position_mm;
        AXU5EV_Motor_Control_System_DW.move_state[4] = rtb_Software_Time_s;
        AXU5EV_Motor_Control_System_DW.move_state[6] = 1.0;
        AXU5EV_Motor_Control_System_DW.move_state[13] = -1.0;
        AXU5EV_Motor_Control_System_DW.move_state[14] =
          AXU5EV_Motor_Control_System_Y.position_mm;
        AXU5EV_Motor_Control_System_DW.move_state[15] = rtb_Alignment_Ready_p;
      }

      rtb_Compare = ((rtb_TmpSignalConversionAtSFun_h[5] != 0.0) &&
                     ((rtb_TmpSignalConversionAtSFun_h[6] != 0.0) &&
                      (rtb_TmpSignalConversionAtSFun_h[3] == 0.0)) &&
                     (AXU5EV_Motor_Control_System_DW.PWM_EN != 0.0) && (d_0 == 0)
                     && rtb_Alignment_Ready_p);
      tick = floor(rtb_Software_Time_s / 0.0001 + 1.0E-7);
      new_tick = (tick != AXU5EV_Motor_Control_System_DW.move_state[13]);
      if (new_tick) {
        AXU5EV_Motor_Control_System_DW.move_state[13] = tick;
        if (!rtb_Compare || ((rtb_clean[15] != 0.0) && rtb_Alignment_Ready_p &&
                             (AXU5EV_Motor_Control_System_DW.move_state[15] ==
                              0.0))) {
          AXU5EV_Motor_Control_System_DW.move_state[1] = rtb_clean[10];
          AXU5EV_Motor_Control_System_DW.move_state[9] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[25] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[2] =
            AXU5EV_Motor_Control_System_Y.position_mm;
          AXU5EV_Motor_Control_System_DW.move_state[3] =
            AXU5EV_Motor_Control_System_Y.position_mm;
          AXU5EV_Motor_Control_System_DW.move_state[4] = rtb_Software_Time_s;
          AXU5EV_Motor_Control_System_DW.move_state[5] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[6] = 1.0;
          AXU5EV_Motor_Control_System_DW.move_state[7] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[12] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[14] =
            AXU5EV_Motor_Control_System_Y.position_mm;
        }

        AXU5EV_Motor_Control_System_DW.move_state[15] = rtb_Alignment_Ready_p;
        if ((AXU5EV_Motor_Control_System_DW.move_state[5] != 0.0) &&
            ((AXU5EV_Motor_Control_System_DW.PWM_EN == 0.0) || (d_0 != 0))) {
          AXU5EV_Motor_Control_System_DW.move_state[5] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[6] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[7] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[12] = 1.0;
          AXU5EV_Motor_Control_System_DW.move_state[9] = 7.0;
        }
      }

      if (AXU5EV_Motor_Control_System_DW.move_state[12] != 0.0) {
        AXU5EV_Motor_Control_System_DW.x_ref_mm =
          AXU5EV_Motor_Control_System_DW.move_state[14];
      } else {
        s = rtb_Software_Time_s - AXU5EV_Motor_Control_System_DW.move_state[4];
        enable = AXU5EV_Motor_Control_System_DW.move_state[3] -
          AXU5EV_Motor_Control_System_DW.move_state[2];
        D = fabs(enable);
        amp = 0.0;
        kp = 0.0;
        if (!(D == 0.0)) {
          tmp[0] = AXU5EV_Motor_Control_System_DW.move_state[22];
          tmp[1] = D / 0.2;
          tmp[2] = sqrt(D * AXU5EV_Motor_Control_System_DW.move_state[23] /
                        1.875);
          tmp[3] = rt_powd_snf(D * D *
                               AXU5EV_Motor_Control_System_DW.move_state[24] /
                               5.773502691896258, 0.3333333333333333);
          V = AXU5EV_Motor_Control_Sy_minimum(tmp);
          cfg[0] = 0.2;
          cfg[1] = 1.875 * V / AXU5EV_Motor_Control_System_DW.move_state[23];
          cfg[2] = sqrt(5.773502691896258 * V /
                        AXU5EV_Motor_Control_System_DW.move_state[24]);
          Ta = AXU5EV_Motor_Control_Sy_maximum(cfg);
          Tc = fmax(0.0, D / V - Ta);
          kp = 2.0 * Ta + Tc;
          if (!(s <= 0.0)) {
            if (s < Ta) {
              s /= Ta;
              D = rt_powd_snf(s, 4.0);
              dx_tmp = rt_powd_snf(s, 5.0);
              amp = ((2.5 * D - 3.0 * dx_tmp) + rt_powd_snf(s, 6.0)) * (V * Ta);
              V *= (10.0 * rt_powd_snf(s, 3.0) - 15.0 * D) + 6.0 * dx_tmp;
            } else if (s < Ta + Tc) {
              amp = V * Ta / 2.0 + (s - Ta) * V;
            } else if (s < kp) {
              s = ((s - Ta) - Tc) / Ta;
              D = V * Ta;
              dx_tmp = rt_powd_snf(s, 4.0);
              Ta = rt_powd_snf(s, 5.0);
              amp = (((s - 2.5 * dx_tmp) + 3.0 * Ta) - rt_powd_snf(s, 6.0)) * D
                + (D / 2.0 + V * Tc);
              V *= ((1.0 - 10.0 * rt_powd_snf(s, 3.0)) + 15.0 * dx_tmp) - 6.0 *
                Ta;
            } else {
              amp = D;
              V = 0.0;
            }

            if (rtIsNaN(enable)) {
              D = (rtNaN);
            } else if (enable < 0.0) {
              D = -1.0;
            } else {
              D = (enable > 0.0);
            }

            amp *= D;

            /* Outport: '<Root>/v_plan_mm_s' */
            AXU5EV_Motor_Control_System_Y.v_plan_mm_s = D * V;
          }
        }

        AXU5EV_Motor_Control_System_DW.x_ref_mm =
          AXU5EV_Motor_Control_System_DW.move_state[2] + amp;
        AXU5EV_Motor_Control_System_DW.move_state[17] = kp;
        AXU5EV_Motor_Control_System_DW.move_state[6] = (rtb_Software_Time_s -
          AXU5EV_Motor_Control_System_DW.move_state[4] >= kp);
      }

      if ((AXU5EV_Motor_Control_Syst_mod_k(tick, 100.0) == 99.0) && (tick + 1.0
           != AXU5EV_Motor_Control_System_DW.move_state[21])) {
        AXU5EV_Motor_Control_System_DW.move_state[21] = tick + 1.0;
        if (rtb_Compare) {
          if (AXU5EV_Motor_Control_System_DW.move_state[6] != 0.0) {
            if (AXU5EV_Motor_Control_System_DW.move_state[12] == 0.0) {
              if (fabs(AXU5EV_Motor_Control_System_Y.position_mm -
                       AXU5EV_Motor_Control_System_DW.move_state[3]) <=
                  0.020000001) {
                AXU5EV_Motor_Control_System_DW.move_state[8] = fmin
                  (AXU5EV_Motor_Control_System_DW.move_state[8] + 1.0, 5.0);
              } else {
                AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
              }
            } else {
              AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
            }
          } else {
            AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
          }
        } else {
          AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
        }

        AXU5EV_Motor_Control_System_DW.move_state[7] =
          (AXU5EV_Motor_Control_System_DW.move_state[8] >= 5.0);
        if (AXU5EV_Motor_Control_System_DW.move_state[7] != 0.0) {
          AXU5EV_Motor_Control_System_DW.move_state[5] = 0.0;
        }
      }

      rtb_LogicalOperator = (rtb_Compare &&
        ((AXU5EV_Motor_Control_System_DW.move_state[7] != 0.0) &&
         ((AXU5EV_Motor_Control_System_DW.move_state[5] == 0.0) &&
          (AXU5EV_Motor_Control_System_DW.move_state[12] == 0.0))));
      AXU5EV_Motor_Control_System_DW.move_state[20] = rtb_LogicalOperator;
      if (new_tick && !AXU5EV_Motor_Control_S_isequaln(rtb_clean[10],
           AXU5EV_Motor_Control_System_DW.move_state[1])) {
        AXU5EV_Motor_Control_System_DW.move_state[1] = rtb_clean[10];
        AXU5EV_Motor_Control_System_DW.move_state[18] = rtb_Software_Time_s;
        if (rtIsInf(rtb_TmpSignalConversionAtSFun_h[0]) || rtIsNaN
            (rtb_TmpSignalConversionAtSFun_h[0]) || (rtIsInf(rtb_clean[10]) ||
             rtIsNaN(rtb_clean[10])) || ((rtb_clean[10] != 0.0) && (rtb_clean[10]
              != 1.0))) {
          AXU5EV_Motor_Control_System_DW.move_state[9] = 4.0;
          AXU5EV_Motor_Control_System_DW.move_state[11]++;
        } else if (!rtb_Compare) {
          AXU5EV_Motor_Control_System_DW.move_state[9] = 6.0;
          AXU5EV_Motor_Control_System_DW.move_state[11]++;
        } else if (!rtb_LogicalOperator) {
          AXU5EV_Motor_Control_System_DW.move_state[9] = 3.0;
          AXU5EV_Motor_Control_System_DW.move_state[11]++;
        } else if (fabs(rtb_TmpSignalConversionAtSFun_h[0] -
                        AXU5EV_Motor_Control_System_DW.move_state[3]) <= 1.0E-12)
        {
          AXU5EV_Motor_Control_System_DW.move_state[9] = 5.0;
        } else {
          AXU5EV_Motor_Control_System_DW.move_state[22] = profile_idx_0;
          AXU5EV_Motor_Control_System_DW.move_state[23] = profile_idx_1;
          AXU5EV_Motor_Control_System_DW.move_state[24] = profile_idx_2;
          AXU5EV_Motor_Control_System_DW.move_state[25] = ki;

          /* Outport: '<Root>/v_plan_mm_s' */
          AXU5EV_Motor_Control_System_Y.v_plan_mm_s = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[2] =
            AXU5EV_Motor_Control_System_DW.move_state[3];
          AXU5EV_Motor_Control_System_DW.move_state[3] =
            rtb_TmpSignalConversionAtSFun_h[0];
          AXU5EV_Motor_Control_System_DW.move_state[4] = rtb_Software_Time_s;
          AXU5EV_Motor_Control_System_DW.move_state[5] = 1.0;
          AXU5EV_Motor_Control_System_DW.move_state[6] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[7] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[8] = 0.0;
          AXU5EV_Motor_Control_System_DW.move_state[9] = 2.0;
          AXU5EV_Motor_Control_System_DW.move_state[10]++;
          AXU5EV_Motor_Control_System_DW.move_state[18] = rtb_Software_Time_s;
          AXU5EV_Motor_Control_System_DW.move_state[19]++;
          AXU5EV_Motor_Control_System_DW.move_state[20] = 0.0;
          AXU5EV_Motor_Control_System_DW.x_ref_mm =
            AXU5EV_Motor_Control_System_DW.move_state[2];
        }
      }

      AXU5EV_Motor_Control_System_DW.move_state[14] =
        AXU5EV_Motor_Control_System_DW.x_ref_mm;
      if (AXU5EV_Motor_Control_System_DW.move_state[25] > 0.0) {
        /* Outport: '<Root>/v_pos_mm_s' */
        AXU5EV_Motor_Control_System_Y.v_pos_mm_s = fmin
          (AXU5EV_Motor_Control_System_Y.v_pos_mm_s,
           AXU5EV_Motor_Control_System_DW.move_state[25]);
      }

      AXU5EV_Motor_Control_System_DW.target_accepted_mm =
        AXU5EV_Motor_Control_System_DW.move_state[3];
      AXU5EV_Motor_Control_System_DW.move_busy =
        AXU5EV_Motor_Control_System_DW.move_state[5];
      AXU5EV_Motor_Control_System_DW.in_position =
        AXU5EV_Motor_Control_System_DW.move_state[7];
      AXU5EV_Motor_Control_System_DW.command_status =
        AXU5EV_Motor_Control_System_DW.move_state[9];
      AXU5EV_Motor_Control_System_DW.segment_start_mm =
        AXU5EV_Motor_Control_System_DW.move_state[2];
      AXU5EV_Motor_Control_System_DW.segment_start_s =
        AXU5EV_Motor_Control_System_DW.move_state[4];
      AXU5EV_Motor_Control_System_DW.trajectory_done =
        AXU5EV_Motor_Control_System_DW.move_state[6];
      AXU5EV_Motor_Control_System_DW.move_ready =
        AXU5EV_Motor_Control_System_DW.move_state[20];
      AXU5EV_Motor_Control_System_DW.accepted_count =
        AXU5EV_Motor_Control_System_DW.move_state[10];
      AXU5EV_Motor_Control_System_DW.rejected_count =
        AXU5EV_Motor_Control_System_DW.move_state[11];
      AXU5EV_Motor_Control_System_DW.segment_id =
        AXU5EV_Motor_Control_System_DW.move_state[19];
      AXU5EV_Motor_Control_System_DW.command_received_s =
        AXU5EV_Motor_Control_System_DW.move_state[18];
      AXU5EV_Motor_Control_System_DW.move_interrupted =
        AXU5EV_Motor_Control_System_DW.move_state[12];
      if ((rtb_clean[15] != 0.0) && !rtb_Alignment_Ready_p) {
        AXU5EV_Motor_Control_System_DW.Position_Loop_EN = 0.0;
        AXU5EV_Motor_Control_System_DW.Close_Loop_EN = 0.0;
        AXU5EV_Motor_Control_System_DW.iq_test_mode = 1.0;
        AXU5EV_Motor_Control_System_DW.iq_test_ref = 0.0;
      }

      AXU5EV_Motor_Control_System_DW.trajectory_config[0] =
        AXU5EV_Motor_Control_System_DW.move_state[22];
      AXU5EV_Motor_Control_System_DW.trajectory_config[1] =
        AXU5EV_Motor_Control_System_DW.move_state[23];
      AXU5EV_Motor_Control_System_DW.trajectory_config[2] =
        AXU5EV_Motor_Control_System_DW.move_state[24];
      AXU5EV_Motor_Control_System_DW.trajectory_config[3] = 0.2;
      AXU5EV_Motor_Control_System_DW.trajectory_config[4] = 0.0001;
      AXU5EV_Motor_Control_System_DW.PI_Reset_EN = d_0;

      /* Sum: '<S17>/Next_Tick' incorporates:
       *  Constant: '<S17>/One_Tick'
       *  UnitDelay: '<S17>/Software_Tick'
       */
      AXU5EV_Motor_Control_System_DW.Software_Tick_DSTATE++;

      /* RelationalOperator: '<S31>/Compare' incorporates:
       *  Constant: '<S24>/Constant1'
       *  Constant: '<S31>/Constant'
       *  Sum: '<S24>/Add1'
       *  UnitDelay: '<S24>/spd_cnt_z'
       */
      rtb_Compare = (AXU5EV_Motor_Control_System_DW.spd_cnt_z_DSTATE + 1.0 >=
                     10.0);

      /* RelationalOperator: '<S30>/Compare' incorporates:
       *  Constant: '<S24>/Constant3'
       *  Constant: '<S30>/Constant'
       *  Sum: '<S24>/Add2'
       *  UnitDelay: '<S24>/pos_cnt_z'
       */
      new_tick = (AXU5EV_Motor_Control_System_DW.pos_cnt_z_DSTATE + 1.0 >= 10.0);

      /* Logic: '<S24>/Logical Operator' */
      rtb_LogicalOperator = (rtb_Compare && new_tick);

      /* Outputs for Triggered SubSystem: '<S18>/Position_Loop' incorporates:
       *  TriggerPort: '<S22>/Trigger'
       */
      if (rtb_LogicalOperator &&
          (AXU5EV_Motor_Control_Sy_PrevZCX.Position_Loop_Trig_ZCE != POS_ZCSIG))
      {
        /* Sum: '<S22>/Sum1' incorporates:
         *  Outport: '<Root>/position_mm'
         *  Sum: '<S22>/Sum'
         */
        AXU5EV_Motor_Control_System_DW.obs_v_ref_pos =
          AXU5EV_Motor_Control_System_DW.x_ref_mm -
          AXU5EV_Motor_Control_System_Y.position_mm;

        /* MATLAB Function: '<S22>/PositionGain' incorporates:
         *  Inport: '<Root>/loop_tuning'
         */
        AXU5EV_Motor_Control_System_DW.kp =
          AXU5EV_Motor_Control_System_U.loop_tuning[5];
        if (AXU5EV_Motor_Control_System_U.loop_tuning[5] == 0.0) {
          AXU5EV_Motor_Control_System_DW.kp = 5.0;
        }

        /* DeadZone: '<S22>/Dead Zone' */
        if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos > 0.02) {
          ki = AXU5EV_Motor_Control_System_DW.obs_v_ref_pos - 0.02;
        } else if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos >= -0.02) {
          ki = 0.0;
        } else {
          ki = AXU5EV_Motor_Control_System_DW.obs_v_ref_pos - -0.02;
        }

        /* Sum: '<S22>/Sum1' incorporates:
         *  DeadZone: '<S22>/Dead Zone'
         *  MATLAB Function: '<S22>/PositionGain'
         */
        AXU5EV_Motor_Control_System_DW.obs_v_ref_pos =
          AXU5EV_Motor_Control_System_DW.kp * ki;

        /* Switch: '<S28>/Switch2' incorporates:
         *  Outport: '<Root>/v_pos_mm_s'
         *  RelationalOperator: '<S28>/LowerRelop1'
         *  RelationalOperator: '<S28>/UpperRelop'
         *  Switch: '<S28>/Switch'
         *  UnaryMinus: '<S22>/Negative_limit'
         */
        if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos >
            AXU5EV_Motor_Control_System_Y.v_pos_mm_s) {
          /* Sum: '<S22>/Sum1' */
          AXU5EV_Motor_Control_System_DW.obs_v_ref_pos =
            AXU5EV_Motor_Control_System_Y.v_pos_mm_s;
        } else if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos <
                   -AXU5EV_Motor_Control_System_Y.v_pos_mm_s) {
          /* Sum: '<S22>/Sum1' incorporates:
           *  Switch: '<S28>/Switch'
           *  UnaryMinus: '<S22>/Negative_limit'
           */
          AXU5EV_Motor_Control_System_DW.obs_v_ref_pos =
            -AXU5EV_Motor_Control_System_Y.v_pos_mm_s;
        }

        /* End of Switch: '<S28>/Switch2' */

        /* Saturate: '<S22>/Saturation' */
        if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos > 30.0) {
          /* Sum: '<S22>/Sum1' incorporates:
           *  Saturate: '<S22>/Saturation'
           */
          AXU5EV_Motor_Control_System_DW.obs_v_ref_pos = 30.0;
        } else if (AXU5EV_Motor_Control_System_DW.obs_v_ref_pos < -30.0) {
          /* Sum: '<S22>/Sum1' incorporates:
           *  Saturate: '<S22>/Saturation'
           */
          AXU5EV_Motor_Control_System_DW.obs_v_ref_pos = -30.0;
        }

        /* End of Saturate: '<S22>/Saturation' */
      }

      AXU5EV_Motor_Control_Sy_PrevZCX.Position_Loop_Trig_ZCE =
        rtb_LogicalOperator;

      /* End of Outputs for SubSystem: '<S18>/Position_Loop' */

      /* Switch: '<S18>/MIL_Init_Done_Vref_Gate' incorporates:
       *  Constant: '<S18>/Alignment_Speed_Zero'
       */
      if (rtb_Software_Alignment_Permit) {
        /* Switch: '<S23>/Switch9' incorporates:
         *  Constant: '<S23>/Constant15'
         */
        if (AXU5EV_Motor_Control_System_DW.Close_Loop_EN > 0.5) {
          /* Switch: '<S23>/v_ref_closed_sel' */
          if (AXU5EV_Motor_Control_System_DW.Position_Loop_EN > 0.5) {
            ki = AXU5EV_Motor_Control_System_DW.obs_v_ref_pos;
          } else {
            ki = AXU5EV_Motor_Control_System_DW.v_ref_cmd;
          }

          /* Sum: '<S29>/Subtract' incorporates:
           *  Switch: '<S23>/v_ref_closed_sel'
           *  UnitDelay: '<S29>/v_ref_set_lim_z'
           */
          rtb_Software_Time_s = ki -
            AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE;

          /* Saturate: '<S29>/Saturation' */
          if (rtb_Software_Time_s > 0.01) {
            rtb_Software_Time_s = 0.01;
          } else if (rtb_Software_Time_s < -0.01) {
            rtb_Software_Time_s = -0.01;
          }

          /* Sum: '<S29>/Add' incorporates:
           *  Saturate: '<S29>/Saturation'
           *  UnitDelay: '<S29>/v_ref_set_lim_z'
           */
          profile_idx_2 = rtb_Software_Time_s +
            AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE;

          /* Saturate: '<S23>/Saturation' */
          if (profile_idx_2 > 30.0) {
            profile_idx_2 = 30.0;
          } else if (profile_idx_2 < -30.0) {
            profile_idx_2 = -30.0;
          }

          /* End of Saturate: '<S23>/Saturation' */
        } else {
          profile_idx_2 = 0.0;
        }

        /* End of Switch: '<S23>/Switch9' */
      } else {
        profile_idx_2 = 0.0;
      }

      /* End of Switch: '<S18>/MIL_Init_Done_Vref_Gate' */

      /* Switch: '<S18>/Explicit_Travel_Fault_Clear' incorporates:
       *  Constant: '<S18>/Cleared_Travel_Fault'
       *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
       */
      if (rtb_LogicalOperator_b) {
        AXU5EV_Motor_Control_System_DW.Travel_Fault_State_DSTATE = 0.0;
      }

      /* MATLAB Function: '<S18>/Travel_Safety_Manager' incorporates:
       *  Constant: '<S18>/X_max_soft'
       *  Constant: '<S18>/X_min_soft'
       *  Outport: '<Root>/position_mm'
       *  Switch: '<S18>/Explicit_Travel_Fault_Clear'
       *  UnitDelay: '<S29>/v_ref_set_lim_z'
       *
       * Block description for '<S18>/Travel_Safety_Manager':
       *  Soft +/-110 mm acts on the final speed reference before Speed_Loop and
       *  permits inward motion. Direct Iq test does not share this soft-speed
       *  limiting path. Hard +/-120 mm inclusive latches until qualified
       *  explicit clear. Mechanical encoder origin is independent of the
       *  electrical alignment offset.
       */
      rtb_LogicalOperator3 =
        ((AXU5EV_Motor_Control_System_DW.Travel_Fault_State_DSTATE > 0.5) ||
         rtb_LogicalOperator3);
      rtb_LogicalOperator_b = (((AXU5EV_Motor_Control_System_Y.position_mm >=
        110.0) && (profile_idx_2 > 0.0)) ||
        ((AXU5EV_Motor_Control_System_Y.position_mm <= -110.0) && (profile_idx_2
        < -0.0)));
      tick = AXU5EV_Motor_Control_System_DW.blocked;
      if (rtb_Compare || (profile_idx_2 == 0.0)) {
        AXU5EV_Motor_Control_System_DW.blocked = 0.0;
      } else if (rtb_LogicalOperator_b) {
        AXU5EV_Motor_Control_System_DW.blocked = profile_idx_2;
        if (!rtIsNaN(AXU5EV_Motor_Control_System_DW.blocked)) {
          if (AXU5EV_Motor_Control_System_DW.blocked < 0.0) {
            AXU5EV_Motor_Control_System_DW.blocked = -1.0;
          } else {
            AXU5EV_Motor_Control_System_DW.blocked =
              (AXU5EV_Motor_Control_System_DW.blocked > 0.0);
          }
        }
      }

      if (rtb_LogicalOperator3) {
        AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE = 0.0;
      } else if (rtb_LogicalOperator_b) {
        AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE = 0.0;
      } else {
        AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE = profile_idx_2;
      }

      /* Switch: '<S18>/Explicit_Travel_Fault_Clear' incorporates:
       *  MATLAB Function: '<S18>/Travel_Safety_Manager'
       *  UnitDelay: '<S18>/Travel_Fault_State'
       *
       * Block description for '<S18>/Travel_Safety_Manager':
       *  Soft +/-110 mm acts on the final speed reference before Speed_Loop and
       *  permits inward motion. Direct Iq test does not share this soft-speed
       *  limiting path. Hard +/-120 mm inclusive latches until qualified
       *  explicit clear. Mechanical encoder origin is independent of the
       *  electrical alignment offset.
       */
      AXU5EV_Motor_Control_System_DW.Travel_Fault_State_DSTATE =
        rtb_LogicalOperator3;

      /* Outputs for Triggered SubSystem: '<S18>/Speed_Loop' incorporates:
       *  TriggerPort: '<S25>/Trigger'
       */
      if (rtb_Compare && (AXU5EV_Motor_Control_Sy_PrevZCX.Speed_Loop_Trig_ZCE !=
                          POS_ZCSIG)) {
        /* Sum: '<S25>/Sum' incorporates:
         *  Outport: '<Root>/speed_mm_s'
         *  UnitDelay: '<S29>/v_ref_set_lim_z'
         */
        rtb_Software_Time_s =
          AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE -
          AXU5EV_Motor_Control_System_Y.speed_mm_s;

        /* Logic: '<S34>/Logical Operator3' incorporates:
         *  DataStoreWrite: '<S18>/Set_Close_Loop_EN_cmd'
         *  DataStoreWrite: '<S18>/Set_Iq_Test_Mode_cmd'
         *  Logic: '<S10>/Effective_PI_Reset'
         *  Logic: '<S10>/PWM_Not_Requested'
         *  Logic: '<S34>/Logical Operator2'
         */
        rtb_LogicalOperator3 = ((AXU5EV_Motor_Control_System_DW.Angle_Init_EN !=
          0.0) || ((AXU5EV_Motor_Control_System_DW.PI_Reset_EN != 0.0) ||
                   !(AXU5EV_Motor_Control_System_DW.PWM_EN != 0.0) ||
                   rtb_Alignment_Fault_Active_g) ||
          (AXU5EV_Motor_Control_System_DW.iq_test_mode != 0.0) ||
          !(AXU5EV_Motor_Control_System_DW.Close_Loop_EN != 0.0));

        /* Signum: '<S34>/Sign' incorporates:
         *  UnitDelay: '<S29>/v_ref_set_lim_z'
         */
        if (rtIsNaN(AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE)) {
          ki = (rtNaN);
        } else if (AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE < 0.0)
        {
          ki = -1.0;
        } else {
          ki = (AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE > 0.0);
        }

        /* Logic: '<S34>/Logical Operator' incorporates:
         *  Abs: '<S25>/Abs'
         *  Constant: '<S35>/Constant'
         *  Constant: '<S37>/Constant'
         *  Logic: '<S34>/Logical Operator1'
         *  Product: '<S34>/Product2'
         *  RelationalOperator: '<S35>/Compare'
         *  RelationalOperator: '<S37>/Compare'
         *  Signum: '<S34>/Sign'
         *  UnitDelay: '<S29>/v_ref_set_lim_z'
         */
        rtb_LogicalOperator_b = (rtb_LogicalOperator3 || ((fabs
          (AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE) > 0.5) && (ki *
          rtb_Software_Time_s < -3.0)));
        for (d_0 = 0; d_0 < 6; d_0++) {
          /* SignalConversion generated from: '<S33>/ SFunction ' incorporates:
           *  Inport: '<Root>/loop_tuning'
           *  MATLAB Function: '<S25>/SpeedTerms'
           */
          rtb_TmpSignalConversionAtSFunct[d_0] =
            AXU5EV_Motor_Control_System_U.loop_tuning[d_0];
        }

        /* MATLAB Function: '<S25>/SpeedTerms' incorporates:
         *  Outport: '<Root>/speed_mm_s'
         *  SignalConversion generated from: '<S33>/ SFunction '
         *  UnitDelay: '<S25>/x_s_z'
         *  UnitDelay: '<S29>/v_ref_set_lim_z'
         */
        kp = rtb_TmpSignalConversionAtSFunct[0];
        ki = rtb_TmpSignalConversionAtSFunct[1];
        profile_idx_0 = rtb_TmpSignalConversionAtSFunct[2];
        enable = rtb_TmpSignalConversionAtSFunct[3];
        amp = rtb_TmpSignalConversionAtSFunct[4];
        if (rtb_TmpSignalConversionAtSFunct[2] == 0.0) {
          kp = 0.03;
          ki = 0.05;
          profile_idx_0 = 0.2;
          enable = 0.0;
          amp = 0.0;
        }

        profile_idx_1 = fmin(profile_idx_0, fmax(-profile_idx_0,
          AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE));
        V = kp * rtb_Software_Time_s;
        if (AXU5EV_Motor_Control_System_DW.v_ref_cmd < 0.0) {
          d_0 = -1;
        } else {
          d_0 = (AXU5EV_Motor_Control_System_DW.v_ref_cmd > 0.0);
        }

        if (d_0 != AXU5EV_Motor_Control_System_DW.last) {
          AXU5EV_Motor_Control_System_DW.armed = ((d_0 != 0) && ((fabs
            (AXU5EV_Motor_Control_System_Y.speed_mm_s) <= 1.0) && ((enable ==
            1.0) && (amp > 0.0) &&
            ((AXU5EV_Motor_Control_System_DW.Position_Loop_EN == 0.0) &&
             !rtb_LogicalOperator3))));
          AXU5EV_Motor_Control_System_DW.age = 0.0;
          AXU5EV_Motor_Control_System_DW.windows = 0.0;
          AXU5EV_Motor_Control_System_DW.fade = -1.0;
          AXU5EV_Motor_Control_System_DW.peak = 0.0;
        }

        AXU5EV_Motor_Control_System_DW.last = d_0;
        Tc = 0.0;
        if (rtb_LogicalOperator_b || rtb_LogicalOperator3 || (enable != 1.0) ||
            (amp <= 0.0)) {
          AXU5EV_Motor_Control_System_DW.armed = false;
        } else if (AXU5EV_Motor_Control_System_DW.Position_Loop_EN != 0.0) {
          AXU5EV_Motor_Control_System_DW.armed = false;
        } else if (d_0 == 0) {
          AXU5EV_Motor_Control_System_DW.armed = false;
        } else if ((profile_idx_2 !=
                    AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE) &&
                   ((double)d_0 * profile_idx_2 > 0.0)) {
          AXU5EV_Motor_Control_System_DW.armed = false;
        } else if (AXU5EV_Motor_Control_System_DW.age == 0.0) {
          if (fabs(AXU5EV_Motor_Control_System_Y.speed_mm_s) > 1.0) {
            AXU5EV_Motor_Control_System_DW.armed = false;
          } else if (tick == d_0) {
            AXU5EV_Motor_Control_System_DW.armed = false;
          } else {
            AXU5EV_Motor_Control_System_DW.armed =
              ((!(AXU5EV_Motor_Control_System_DW.age > 0.0) || !((double)d_0 *
                 AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE <= 0.5)) &&
               AXU5EV_Motor_Control_System_DW.armed);
          }
        } else {
          AXU5EV_Motor_Control_System_DW.armed =
            ((!(AXU5EV_Motor_Control_System_DW.age > 0.0) || !((double)d_0 *
               AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE <= 0.5)) &&
             AXU5EV_Motor_Control_System_DW.armed);
        }

        if (AXU5EV_Motor_Control_System_DW.armed && ((double)d_0 *
             AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE > 0.5)) {
          AXU5EV_Motor_Control_System_DW.age++;
          if (AXU5EV_Motor_Control_System_DW.fade < 0.0) {
            AXU5EV_Motor_Control_System_DW.peak = fmin(1.0,
              AXU5EV_Motor_Control_System_DW.age / 20.0) * amp;
            if (rtIsNaN(AXU5EV_Motor_Control_System_DW.age)) {
              profile_idx_2 = (rtNaN);
            } else if (rtIsInf(AXU5EV_Motor_Control_System_DW.age)) {
              profile_idx_2 = (rtNaN);
            } else {
              profile_idx_2 = fmod(AXU5EV_Motor_Control_System_DW.age, 5.0);
              if (profile_idx_2 == 0.0) {
                profile_idx_2 = 0.0;
              } else if (profile_idx_2 < 0.0) {
                profile_idx_2 += 5.0;
              }
            }

            if (profile_idx_2 == 0.0) {
              if ((double)d_0 * AXU5EV_Motor_Control_System_Y.speed_mm_s >= 3.0)
              {
                AXU5EV_Motor_Control_System_DW.windows++;
              } else {
                AXU5EV_Motor_Control_System_DW.windows = 0.0;
              }
            }

            if ((AXU5EV_Motor_Control_System_DW.windows >= 2.0) ||
                (AXU5EV_Motor_Control_System_DW.age >= 1000.0)) {
              AXU5EV_Motor_Control_System_DW.fade =
                AXU5EV_Motor_Control_System_DW.age;
            }

            Tc = (double)d_0 * AXU5EV_Motor_Control_System_DW.peak;
          } else {
            AXU5EV_Motor_Control_System_DW.peak = fmin
              (AXU5EV_Motor_Control_System_DW.peak, amp);
            profile_idx_2 = AXU5EV_Motor_Control_System_DW.age -
              AXU5EV_Motor_Control_System_DW.fade;
            Tc = fmax(0.0, 1.0 - profile_idx_2 / 200.0) * ((double)d_0 *
              AXU5EV_Motor_Control_System_DW.peak);
            AXU5EV_Motor_Control_System_DW.armed = !(profile_idx_2 >= 200.0);
          }
        }

        AXU5EV_Motor_Control_System_DW.obs[0] = kp;
        AXU5EV_Motor_Control_System_DW.obs[1] = ki;
        AXU5EV_Motor_Control_System_DW.obs[2] = profile_idx_0;
        AXU5EV_Motor_Control_System_DW.obs[3] = enable;
        AXU5EV_Motor_Control_System_DW.obs[4] = amp;
        AXU5EV_Motor_Control_System_DW.obs[5] =
          AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE;
        AXU5EV_Motor_Control_System_DW.obs[6] =
          AXU5EV_Motor_Control_System_Y.speed_mm_s;
        AXU5EV_Motor_Control_System_DW.obs[7] = rtb_Software_Time_s;
        AXU5EV_Motor_Control_System_DW.obs[8] = V;
        AXU5EV_Motor_Control_System_DW.obs[9] = profile_idx_1;
        AXU5EV_Motor_Control_System_DW.obs[10] = Tc;
        AXU5EV_Motor_Control_System_DW.obs[11] = rtb_LogicalOperator3;
        AXU5EV_Motor_Control_System_DW.obs[12] = rtb_LogicalOperator_b;

        /* Sum: '<S25>/Add1' incorporates:
         *  MATLAB Function: '<S25>/SpeedTerms'
         */
        profile_idx_2 = (Tc + V) + profile_idx_1;

        /* UnitDelay: '<S25>/Unit Delay' */
        tick = AXU5EV_Motor_Control_System_DW.UnitDelay_DSTATE;

        /* Saturate: '<S25>/Saturation1' */
        if (profile_idx_2 > 1.2) {
          /* Saturate: '<S25>/Saturation1' */
          AXU5EV_Motor_Control_System_DW.PI_Reset_Output = 1.2;
        } else if (profile_idx_2 < -1.2) {
          /* Saturate: '<S25>/Saturation1' */
          AXU5EV_Motor_Control_System_DW.PI_Reset_Output = -1.2;
        } else {
          /* Saturate: '<S25>/Saturation1' */
          AXU5EV_Motor_Control_System_DW.PI_Reset_Output = profile_idx_2;
        }

        /* End of Saturate: '<S25>/Saturation1' */

        /* Switch: '<S25>/PI_Reset_Output' incorporates:
         *  Constant: '<S25>/Constant4'
         *  Sum: '<S25>/Subtract'
         *  Switch: '<S25>/ResetDelayedDifference'
         *  UnitDelay: '<S25>/Unit Delay'
         */
        if (rtb_LogicalOperator3) {
          /* Saturate: '<S25>/Saturation1' incorporates:
           *  Constant: '<S25>/Constant4'
           *  Switch: '<S25>/PI_Reset_Output'
           */
          AXU5EV_Motor_Control_System_DW.PI_Reset_Output = 0.0;
          AXU5EV_Motor_Control_System_DW.UnitDelay_DSTATE = 0.0;
        } else {
          AXU5EV_Motor_Control_System_DW.UnitDelay_DSTATE = profile_idx_2 -
            AXU5EV_Motor_Control_System_DW.PI_Reset_Output;
        }

        /* End of Switch: '<S25>/PI_Reset_Output' */

        /* Switch: '<S25>/Switch1' */
        if (rtb_LogicalOperator_b) {
          /* Sum: '<S25>/Add2' incorporates:
           *  Constant: '<S25>/Constant1'
           */
          AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE = 0.0;
        } else {
          /* Sum: '<S25>/Add2' incorporates:
           *  Gain: '<S25>/Gain'
           *  MATLAB Function: '<S25>/SpeedTerms'
           */
          AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE = (ki * 0.001 *
            rtb_Software_Time_s + profile_idx_1) - 0.4 * tick;

          /* Switch: '<S32>/Switch2' incorporates:
           *  MATLAB Function: '<S25>/SpeedTerms'
           *  RelationalOperator: '<S32>/LowerRelop1'
           *  RelationalOperator: '<S32>/UpperRelop'
           *  Switch: '<S32>/Switch'
           */
          if (AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE > profile_idx_0) {
            /* Sum: '<S25>/Add2' incorporates:
             *  UnitDelay: '<S25>/x_s_z'
             */
            AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE = profile_idx_0;
          } else if (AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE <
                     -profile_idx_0) {
            /* Sum: '<S25>/Add2' incorporates:
             *  Switch: '<S32>/Switch'
             *  UnitDelay: '<S25>/x_s_z'
             */
            AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE = -profile_idx_0;
          }

          /* End of Switch: '<S32>/Switch2' */
        }

        /* End of Switch: '<S25>/Switch1' */
      }

      AXU5EV_Motor_Control_Sy_PrevZCX.Speed_Loop_Trig_ZCE = rtb_Compare;

      /* End of Outputs for SubSystem: '<S18>/Speed_Loop' */

      /* Switch: '<S18>/MIL_Fault_Id_Zero' incorporates:
       *  Switch: '<S18>/MIL_Align_Id_Select'
       *  Switch: '<S18>/MIL_Align_Iq_Select'
       *  Switch: '<S18>/MIL_Fault_Iq_Zero'
       */
      if (rtb_Alignment_Fault_Active_g) {
        /* Switch: '<S18>/MIL_Fault_Id_Zero' incorporates:
         *  Constant: '<S18>/Fault_Id_Zero_Value'
         */
        AXU5EV_Motor_Control_System_DW.MIL_Fault_Id_Zero = 0.0;

        /* Switch: '<S18>/MIL_Fault_Iq_Zero' incorporates:
         *  Constant: '<S18>/Fault_Iq_Zero_Value'
         */
        AXU5EV_Motor_Control_System_DW.MIL_Fault_Iq_Zero = 0.0;
      } else if (AXU5EV_Motor_Control_System_DW.Angle_Init_EN > 0.5) {
        /* Switch: '<S18>/MIL_Align_Id_Select' incorporates:
         *  Switch: '<S18>/MIL_Fault_Id_Zero'
         */
        AXU5EV_Motor_Control_System_DW.MIL_Fault_Id_Zero =
          AXU5EV_Motor_Control_System_DW.id_init_ref;

        /* Switch: '<S18>/MIL_Fault_Iq_Zero' incorporates:
         *  Switch: '<S18>/MIL_Align_Iq_Select'
         */
        AXU5EV_Motor_Control_System_DW.MIL_Fault_Iq_Zero =
          AXU5EV_Motor_Control_System_DW.iq_init_ref;
      } else {
        /* Switch: '<S18>/MIL_Fault_Id_Zero' incorporates:
         *  Switch: '<S18>/MIL_Align_Id_Select'
         */
        AXU5EV_Motor_Control_System_DW.MIL_Fault_Id_Zero =
          AXU5EV_Motor_Control_System_DW.id_ref_cmd;

        /* Switch: '<S23>/Switch' incorporates:
         *  Switch: '<S18>/MIL_Align_Iq_Select'
         */
        if (AXU5EV_Motor_Control_System_DW.iq_test_mode > 0.5) {
          /* Switch: '<S18>/MIL_Fault_Iq_Zero' */
          AXU5EV_Motor_Control_System_DW.MIL_Fault_Iq_Zero =
            AXU5EV_Motor_Control_System_DW.iq_test_ref;
        } else {
          /* Switch: '<S18>/MIL_Fault_Iq_Zero' */
          AXU5EV_Motor_Control_System_DW.MIL_Fault_Iq_Zero =
            AXU5EV_Motor_Control_System_DW.PI_Reset_Output;
        }

        /* End of Switch: '<S23>/Switch' */
      }

      /* End of Switch: '<S18>/MIL_Fault_Id_Zero' */

      /* Switch: '<S24>/pos_cnt_hold_sel' incorporates:
       *  Constant: '<S24>/Constant1'
       *  Constant: '<S24>/Constant2'
       *  Sum: '<S24>/Add1'
       *  Switch: '<S24>/spd_cnt_next_sel'
       *  UnitDelay: '<S24>/spd_cnt_z'
       */
      if (rtb_Compare) {
        /* Switch: '<S24>/pos_cnt_update_sel' incorporates:
         *  Constant: '<S24>/Constant3'
         *  Constant: '<S24>/Constant4'
         *  Sum: '<S24>/Add2'
         *  UnitDelay: '<S24>/pos_cnt_z'
         */
        if (new_tick) {
          AXU5EV_Motor_Control_System_DW.pos_cnt_z_DSTATE = 0.0;
        } else {
          AXU5EV_Motor_Control_System_DW.pos_cnt_z_DSTATE++;
        }

        /* End of Switch: '<S24>/pos_cnt_update_sel' */
        AXU5EV_Motor_Control_System_DW.spd_cnt_z_DSTATE = 0.0;
      } else {
        AXU5EV_Motor_Control_System_DW.spd_cnt_z_DSTATE++;
      }

      /* End of Switch: '<S24>/pos_cnt_hold_sel' */
    }

    /* End of Outputs for SubSystem: '<S10>/Host_New_Frame' */
    /* End of Outputs for SubSystem: '<S10>/Motion_Control' */

    /* Outport: '<Root>/runtime_frame' incorporates:
     *  DataTypeConversion: '<S10>/Status_Double_10'
     *  DataTypeConversion: '<S10>/Status_Double_11'
     *  DataTypeConversion: '<S10>/Status_Double_12'
     *  SignalConversion generated from: '<S10>/runtime_y'
     *  UnitDelay: '<S29>/v_ref_set_lim_z'
     */
    AXU5EV_Motor_Control_System_Y.runtime_frame[0] =
      AXU5EV_Motor_Control_System_DW.MIL_Fault_Id_Zero;
    AXU5EV_Motor_Control_System_Y.runtime_frame[1] =
      AXU5EV_Motor_Control_System_DW.MIL_Fault_Iq_Zero;
    AXU5EV_Motor_Control_System_Y.runtime_frame[2] =
      AXU5EV_Motor_Control_System_DW.v_ref_set_lim_z_DSTATE;
    AXU5EV_Motor_Control_System_Y.runtime_frame[3] =
      AXU5EV_Motor_Control_System_DW.Init_Done;
    AXU5EV_Motor_Control_System_Y.runtime_frame[4] =
      AXU5EV_Motor_Control_System_DW.Init_State_Num;
    AXU5EV_Motor_Control_System_Y.runtime_frame[5] =
      AXU5EV_Motor_Control_System_DW.id_init_ref;
    AXU5EV_Motor_Control_System_Y.runtime_frame[6] =
      AXU5EV_Motor_Control_System_DW.Angle_Init_EN;
    AXU5EV_Motor_Control_System_Y.runtime_frame[7] =
      AXU5EV_Motor_Control_System_DW.Theta_Offset_auto;
    AXU5EV_Motor_Control_System_Y.runtime_frame[8] =
      AXU5EV_Motor_Control_System_DW.x_align_mm_latch;
    AXU5EV_Motor_Control_System_Y.runtime_frame[9] = rtb_Alignment_Ready_p;
    AXU5EV_Motor_Control_System_Y.runtime_frame[10] =
      rtb_Software_Alignment_Permit;
    AXU5EV_Motor_Control_System_Y.runtime_frame[11] =
      rtb_Alignment_Fault_Active_g;
    AXU5EV_Motor_Control_System_Y.runtime_frame[12] =
      AXU5EV_Motor_Control_System_DW.x_ref_mm;
    AXU5EV_Motor_Control_System_Y.runtime_frame[13] =
      AXU5EV_Motor_Control_System_DW.vdc;
    AXU5EV_Motor_Control_System_Y.runtime_frame[14] =
      AXU5EV_Motor_Control_System_DW.load_N;
    AXU5EV_Motor_Control_System_Y.runtime_frame[15] =
      AXU5EV_Motor_Control_System_DW.Close_Loop_EN;
    AXU5EV_Motor_Control_System_Y.runtime_frame[16] =
      AXU5EV_Motor_Control_System_DW.Position_Loop_EN;
    AXU5EV_Motor_Control_System_Y.runtime_frame[17] =
      AXU5EV_Motor_Control_System_DW.PWM_EN;
    AXU5EV_Motor_Control_System_Y.runtime_frame[18] =
      AXU5EV_Motor_Control_System_DW.v_ref_cmd;
    AXU5EV_Motor_Control_System_Y.runtime_frame[19] =
      AXU5EV_Motor_Control_System_DW.id_ref_cmd;
    AXU5EV_Motor_Control_System_Y.runtime_frame[20] =
      AXU5EV_Motor_Control_System_DW.iq_test_mode;
    AXU5EV_Motor_Control_System_Y.runtime_frame[21] =
      AXU5EV_Motor_Control_System_DW.iq_test_ref;
    AXU5EV_Motor_Control_System_Y.runtime_frame[22] =
      AXU5EV_Motor_Control_System_DW.PI_Reset_EN;
    AXU5EV_Motor_Control_System_Y.runtime_frame[23] =
      AXU5EV_Motor_Control_System_DW.target_accepted_mm;
    AXU5EV_Motor_Control_System_Y.runtime_frame[24] =
      AXU5EV_Motor_Control_System_DW.move_busy;
    AXU5EV_Motor_Control_System_Y.runtime_frame[25] =
      AXU5EV_Motor_Control_System_DW.in_position;
    AXU5EV_Motor_Control_System_Y.runtime_frame[26] =
      AXU5EV_Motor_Control_System_DW.command_status;
    AXU5EV_Motor_Control_System_Y.runtime_frame[27] =
      AXU5EV_Motor_Control_System_DW.segment_start_mm;
    AXU5EV_Motor_Control_System_Y.runtime_frame[28] =
      AXU5EV_Motor_Control_System_DW.segment_start_s;
    AXU5EV_Motor_Control_System_Y.runtime_frame[29] =
      AXU5EV_Motor_Control_System_DW.trajectory_done;
    AXU5EV_Motor_Control_System_Y.runtime_frame[30] =
      AXU5EV_Motor_Control_System_DW.move_ready;
    AXU5EV_Motor_Control_System_Y.runtime_frame[31] =
      AXU5EV_Motor_Control_System_DW.accepted_count;
    AXU5EV_Motor_Control_System_Y.runtime_frame[32] =
      AXU5EV_Motor_Control_System_DW.rejected_count;
    AXU5EV_Motor_Control_System_Y.runtime_frame[33] =
      AXU5EV_Motor_Control_System_DW.segment_id;
    AXU5EV_Motor_Control_System_Y.runtime_frame[34] =
      AXU5EV_Motor_Control_System_DW.command_received_s;
    AXU5EV_Motor_Control_System_Y.runtime_frame[35] =
      AXU5EV_Motor_Control_System_DW.move_interrupted;
    for (d_0 = 0; d_0 < 5; d_0++) {
      AXU5EV_Motor_Control_System_Y.runtime_frame[d_0 + 36] =
        AXU5EV_Motor_Control_System_DW.trajectory_config[d_0];
    }
  }

  /* End of Logic: '<S2>/Runtime_Advance_Or_Safety' */
  /* End of Outputs for SubSystem: '<S2>/Qualified_Runtime' */

  /* MATLAB Function: '<S2>/Reference_Commit' incorporates:
   *  Inport: '<Root>/current_valid'
   *  Inport: '<Root>/sample_id'
   *  MATLAB Function: '<S2>/Alignment_Permit'
   *  MATLAB Function: '<S2>/Frame_And_Fault_Qualification'
   *  Outport: '<Root>/runtime_frame'
   *  Outport: '<Root>/speed_valid'
   *  UnitDelay: '<S18>/Travel_Fault_State'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  if (clear_allowed_tmp) {
    if (AXU5EV_Motor_Control_System_DW.version == UINT32_MAX) {
      AXU5EV_Motor_Control_System_DW.version = 0U;
    } else {
      AXU5EV_Motor_Control_System_DW.version++;
    }

    AXU5EV_Motor_Control_System_DW.last_id =
      AXU5EV_Motor_Control_System_U.sample_id;
  }

  for (d_0 = 0; d_0 < 41; d_0++) {
    c_0[d_0] = !rtIsInf(AXU5EV_Motor_Control_System_Y.runtime_frame[d_0]);
    d[d_0] = !rtIsNaN(AXU5EV_Motor_Control_System_Y.runtime_frame[d_0]);
  }

  rtb_LogicalOperator3 = true;
  d_0 = 0;
  while (d_0 < 41) {
    if (!c_0[d_0] || !d[d_0]) {
      rtb_LogicalOperator3 = false;
      break;
    } else {
      d_0++;
    }
  }

  command_valid = (clear_allowed_tmp && (clear_allowed_tmp && hard_fault &&
    clear_allowed_tmp_0 && clear_allowed_tmp_1 &&
    AXU5EV_Motor_Control_System_U.current_valid && command_valid && raw_fault) &&
                   AXU5EV_Motor_Control_System_Y.speed_valid &&
                   !AXU5EV_Motor_Control_System_DW.External_Fault_Latch_Z_DSTATE
                   && (AXU5EV_Motor_Control_System_DW.Travel_Fault_State_DSTATE <=
                       0.5) && rtb_LogicalOperator3);
  clear_allowed_tmp_0 = (command_valid &&
    ((AXU5EV_Motor_Control_System_Y.runtime_frame[17] != 0.0) && (fault_tmp &&
    (raw_fault && permit_tmp))));

  /* Outport: '<Root>/reference_commit' incorporates:
   *  Constant: '<S2>/Alignment_Id_Limit_A'
   *  Constant: '<S2>/Debug_Iq_Limit_A'
   *  MATLAB Function: '<S2>/Reference_Commit'
   *  Outport: '<Root>/runtime_frame'
   *
   * Block description for '<Root>/reference_commit':
   *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
   *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
   *  valid bool.
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_Y.reference_commit[0] = fmin(0.5, fmax(-0.5,
    AXU5EV_Motor_Control_System_Y.runtime_frame[0]));
  AXU5EV_Motor_Control_System_Y.reference_commit[1] = fmin(1.2, fmax(-1.2,
    AXU5EV_Motor_Control_System_Y.runtime_frame[1]));

  /* MATLAB Function: '<S2>/Reference_Commit' incorporates:
   *  Constant: '<S2>/Electrical_Period_mm'
   *  Outport: '<Root>/speed_mm_s'
   *  Outport: '<Root>/speed_valid'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  clear_allowed_tmp = !command_valid;
  if (clear_allowed_tmp) {
    /* Outport: '<Root>/reference_commit'
     *
     * Block description for '<Root>/reference_commit':
     *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
     *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
     *  valid bool.
     */
    AXU5EV_Motor_Control_System_Y.reference_commit[0] = 0.0;
    AXU5EV_Motor_Control_System_Y.reference_commit[1] = 0.0;
  }

  rtb_Software_Time_s = AXU5EV_Motor_Control_System_Y.speed_mm_s *
    0.20943951023931953;
  if (!AXU5EV_Motor_Control_System_Y.speed_valid) {
    rtb_Software_Time_s = 0.0;
  } else if (rtIsInf(rtb_Software_Time_s) || rtIsNaN(rtb_Software_Time_s)) {
    rtb_Software_Time_s = 0.0;
  }

  /* Outport: '<Root>/reference_commit' incorporates:
   *  MATLAB Function: '<S2>/Reference_Commit'
   *  Outport: '<Root>/runtime_frame'
   *
   * Block description for '<Root>/reference_commit':
   *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
   *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
   *  valid bool.
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_Y.reference_commit[3] =
    AXU5EV_Motor_Control_System_Y.runtime_frame[7];

  /* MATLAB Function: '<S2>/Reference_Commit' incorporates:
   *  Outport: '<Root>/runtime_frame'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  d_0 = ((AXU5EV_Motor_Control_System_Y.runtime_frame[6] != 0.0) &&
         (AXU5EV_Motor_Control_System_Y.runtime_frame[4] != 3.0));
  if (!rtb_LogicalOperator3) {
    /* Outport: '<Root>/reference_commit'
     *
     * Block description for '<Root>/reference_commit':
     *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
     *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
     *  valid bool.
     */
    AXU5EV_Motor_Control_System_Y.reference_commit[3] = 0.0;
    d_0 = 0;
  }

  /* Outport: '<Root>/reference_commit' incorporates:
   *  MATLAB Function: '<S2>/Reference_Commit'
   *  Outport: '<Root>/runtime_frame'
   *
   * Block description for '<Root>/reference_commit':
   *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
   *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
   *  valid bool.
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_Y.reference_commit[2] = rtb_Software_Time_s;
  AXU5EV_Motor_Control_System_Y.reference_commit[4] = d_0;
  AXU5EV_Motor_Control_System_Y.reference_commit[5] = clear_allowed_tmp_0;
  AXU5EV_Motor_Control_System_Y.reference_commit[6] =
    ((AXU5EV_Motor_Control_System_Y.runtime_frame[22] != 0.0) ||
     (!clear_allowed_tmp_0 || clear_allowed_tmp));
  AXU5EV_Motor_Control_System_Y.reference_commit[7] = command_valid;

  /* Outport: '<Root>/commit_sample_id' incorporates:
   *  MATLAB Function: '<S2>/Reference_Commit'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_Y.commit_sample_id =
    AXU5EV_Motor_Control_System_DW.last_id;

  /* Outport: '<Root>/reference_version' incorporates:
   *  MATLAB Function: '<S2>/Reference_Commit'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_Y.reference_version =
    AXU5EV_Motor_Control_System_DW.version;

  /* MATLAB Function: '<S2>/Capture_Latest_Observation' incorporates:
   *  DataStoreWrite: '<S2>/Store_Latest_Telemetry'
   *  Inport: '<Root>/sample_id'
   *  Outport: '<Root>/position_mm'
   *  Outport: '<Root>/reference_commit'
   *  Outport: '<Root>/reference_version'
   *  Outport: '<Root>/runtime_frame'
   *  Outport: '<Root>/speed_mm_s'
   *
   * Block description for '<Root>/reference_commit':
   *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
   *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
   *  valid bool.
   */
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[0] =
    AXU5EV_Motor_Control_System_U.sample_id;
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[1] =
    AXU5EV_Motor_Control_System_Y.reference_version;
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[2] =
    AXU5EV_Motor_Control_System_Y.position_mm;
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[3] =
    AXU5EV_Motor_Control_System_Y.speed_mm_s;
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[4] =
    AXU5EV_Motor_Control_System_Y.runtime_frame[4];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[5] =
    AXU5EV_Motor_Control_System_Y.reference_commit[0];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[6] =
    AXU5EV_Motor_Control_System_Y.reference_commit[1];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[7] =
    AXU5EV_Motor_Control_System_Y.reference_commit[2];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[8] =
    AXU5EV_Motor_Control_System_Y.reference_commit[3];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[9] =
    AXU5EV_Motor_Control_System_Y.reference_commit[5];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[10] =
    AXU5EV_Motor_Control_System_Y.reference_commit[7];
  AXU5EV_Motor_Control_System_DW.LatestTelemetry[11] = rtb_Control_Fault;

  /* Update for UnitDelay: '<S8>/Position_Hold' incorporates:
   *  Outport: '<Root>/position_mm'
   */
  AXU5EV_Motor_Control_System_DW.Position_Hold_DSTATE =
    AXU5EV_Motor_Control_System_Y.position_mm;

  /* Update for Delay: '<S8>/Speed_Window_Delay' incorporates:
   *  Sum: '<S8>/Continuous_Position_Count'
   */
  if (advance) {
    AXU5EV_Motor_Control_System_DW.icLoad = false;
    for (d_0 = 0; d_0 < 49; d_0++) {
      AXU5EV_Motor_Control_System_DW.Speed_Window_Delay_DSTATE[d_0] =
        AXU5EV_Motor_Control_System_DW.Speed_Window_Delay_DSTATE[d_0 + 1];
    }

    AXU5EV_Motor_Control_System_DW.Speed_Window_Delay_DSTATE[49] = delta;
  }

  /* End of Update for Delay: '<S8>/Speed_Window_Delay' */

  /* End of Outputs for RootInportFunctionCallGenerator generated from: '<Root>/PL_Frame_IRQ' */

  /* Outport: '<Root>/drive_outputs' incorporates:
   *  Inport: '<Root>/request_freset'
   *
   * Block description for '<Root>/drive_outputs':
   *  PL/driver command contract v1, 5 bools. RELCON, ENCON, F_Reset,
   *  OE_disable, external fault latch. true OE_disable prohibits physical
   *  output. Hardware drivers pending.
   */
  AXU5EV_Motor_Control_System_Y.drive_outputs[0] = rtb_restart_history;
  AXU5EV_Motor_Control_System_Y.drive_outputs[1] = rtb_System_Fault_Not;
  AXU5EV_Motor_Control_System_Y.drive_outputs[2] =
    AXU5EV_Motor_Control_System_U.request_freset;
  AXU5EV_Motor_Control_System_Y.drive_outputs[3] = LogicalOperator;
  AXU5EV_Motor_Control_System_Y.drive_outputs[4] =
    AXU5EV_Motor_Control_System_DW.External_Fault_Latch_Z_DSTATE;

  /* Outport: '<Root>/loop_observation' */
  memcpy(&AXU5EV_Motor_Control_System_Y.loop_observation[0],
         &AXU5EV_Motor_Control_System_DW.obs[0], 13U * sizeof(double));
  AXU5EV_Motor_Control_System_Y.loop_observation[13] =
    AXU5EV_Motor_Control_System_DW.kp;
}

/* Model step function */
void Service_Request(void)
{
  /* RootInportFunctionCallGenerator generated from: '<Root>/Service_Request' incorporates:
   *  SubSystem: '<Root>/NonRealtime_Service'
   *
   * Block description for RootInportFunctionCallGenerator generated from '<Root>/Service_Request':
   *  Externally scheduled non-real-time service. Copies latest 12-field
   *  telemetry and counts calls. IRQ preemption-consistent
   *  snapshot/communications binding pending in delivery B.
   *
   * Block description for '<Root>/NonRealtime_Service':
   *  Service_Request copies the latest 12-value telemetry and increments a
   *  software counter. Communication, long recording and
   *  preemption-consistent snapshots are HW_BINDING_PENDING.
   */
  /* Outport: '<Root>/telemetry' incorporates:
   *  DataStoreRead: '<S3>/Read_Latest_Telemetry'
   */
  memcpy(&AXU5EV_Motor_Control_System_Y.telemetry[0],
         &AXU5EV_Motor_Control_System_DW.LatestTelemetry[0], 12U * sizeof(double));

  /* MATLAB Function: '<S3>/Count_Service_Call' incorporates:
   *  UnitDelay: '<S3>/Service_Count_State'
   */
  if (AXU5EV_Motor_Control_System_DW.Service_Count_State_DSTATE == UINT32_MAX) {
    /* Outport: '<Root>/service_count' */
    AXU5EV_Motor_Control_System_Y.service_count = 0U;
  } else {
    /* Outport: '<Root>/service_count' */
    AXU5EV_Motor_Control_System_Y.service_count =
      AXU5EV_Motor_Control_System_DW.Service_Count_State_DSTATE + /*MW:OvSatOk*/
      1U;
  }

  /* End of MATLAB Function: '<S3>/Count_Service_Call' */

  /* Update for UnitDelay: '<S3>/Service_Count_State' incorporates:
   *  Outport: '<Root>/service_count'
   */
  AXU5EV_Motor_Control_System_DW.Service_Count_State_DSTATE =
    AXU5EV_Motor_Control_System_Y.service_count;

  /* End of Outputs for RootInportFunctionCallGenerator generated from: '<Root>/Service_Request' */
}

/* Model initialize function */
void AXU5EV_Motor_Control_System_initialize(void)
{
  /* Registration code */

  /* initialize error status */
  rtmSetErrorStatus(AXU5EV_Motor_Control_System_M, (NULL));

  /* states (dwork) */
  (void) memset((void *)&AXU5EV_Motor_Control_System_DW, 0,
                sizeof(DW_AXU5EV_Motor_Control_Syste_T));

  {
    AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
    AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
    AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
    AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
    AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
    AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
  }

  /* external inputs */
  (void)memset(&AXU5EV_Motor_Control_System_U, 0, sizeof
               (ExtU_AXU5EV_Motor_Control_Sys_T));

  /* external outputs */
  (void)memset(&AXU5EV_Motor_Control_System_Y, 0, sizeof
               (ExtY_AXU5EV_Motor_Control_Sys_T));
  AXU5EV_Motor_Control_Sy_PrevZCX.Position_Loop_Trig_ZCE = POS_ZCSIG;
  AXU5EV_Motor_Control_Sy_PrevZCX.Speed_Loop_Trig_ZCE = POS_ZCSIG;

  /* SystemInitialize for RootInportFunctionCallGenerator generated from: '<Root>/PL_Frame_IRQ' incorporates:
   *  SubSystem: '<Root>/Motor_Control_ISR'
   *
   * Block description for RootInportFunctionCallGenerator generated from '<Root>/PL_Frame_IRQ':
   *  External function-call entry at each accepted 100us ADC/QEP feedback
   *  frame. HW_BINDING_PENDING: physical PL IRQ/GIC registration and atomic
   *  driver binding.
   */
  /* Start for Delay: '<S8>/Speed_Window_Delay' */
  AXU5EV_Motor_Control_System_DW.Speed_Window_Delay = INT64_C(0);

  /* InitializeConditions for Delay: '<S8>/Speed_Window_Delay' */
  AXU5EV_Motor_Control_System_DW.icLoad = true;

  /* SystemInitialize for MATLAB Function: '<S8>/Frame_And_Count_Guard' */
  AXU5EV_Motor_Control_System_DW.initialized = false;
  AXU5EV_Motor_Control_System_DW.last_raw = 0U;
  AXU5EV_Motor_Control_System_DW.last_id_f = 0U;
  AXU5EV_Motor_Control_System_DW.last_tick = UINT64_C(0);
  AXU5EV_Motor_Control_System_DW.last_bad = 0U;
  AXU5EV_Motor_Control_System_DW.total = INT64_C(0);
  AXU5EV_Motor_Control_System_DW.origin = INT64_C(0);
  AXU5EV_Motor_Control_System_DW.old_zero = 0U;
  AXU5EV_Motor_Control_System_DW.old_reverse = false;
  AXU5EV_Motor_Control_System_DW.old_version = 0U;
  AXU5EV_Motor_Control_System_DW.old_scale = 0U;
  AXU5EV_Motor_Control_System_DW.filled = 0U;

  /* SystemInitialize for MATLAB Function: '<S2>/Frame_And_Fault_Qualification' */
  AXU5EV_Motor_Control_System_DW.fault = false;

  /* SystemInitialize for Enabled SubSystem: '<S2>/Qualified_Runtime' */
  /* SystemInitialize for Chart: '<S19>/Angle_Init' */
  AXU5EV_Motor_Control_System_DW.temporalCounter_i1 = 0U;
  AXU5EV_Motor_Control_System_DW.Init_Done = 0.0;
  AXU5EV_Motor_Control_System_DW.Init_State_Num = 0.0;
  AXU5EV_Motor_Control_System_DW.id_init_ref = 0.0;
  AXU5EV_Motor_Control_System_DW.Angle_Init_EN = 0.0;
  AXU5EV_Motor_Control_System_DW.Theta_Offset_auto = 0.0;
  AXU5EV_Motor_Control_System_DW.x_align_mm_latch = 0.0;
  AXU5EV_Motor_Control_System_DW.theta_offset_mem = 0.0;
  AXU5EV_Motor_Control_System_DW.Start_Armed = false;
  AXU5EV_Motor_Control_System_DW.k0 = 0.0;
  AXU5EV_Motor_Control_System_DW.iq_init_ref = 0.0;
  AXU5EV_Motor_Control_System_DW.is_active_c3_AXU5EV_Motor_Contr = 0U;
  AXU5EV_Motor_Control_System_DW.is_c3_AXU5EV_Motor_Control_Syst =
    AXU5EV_Motor_IN_NO_ACTIVE_CHILD;
  memset(&AXU5EV_Motor_Control_System_DW.probe[0], 0, 26U * sizeof(double));

  /* SystemInitialize for Enabled SubSystem: '<S10>/Host_New_Frame' */
  /* SystemInitialize for MATLAB Function: '<S17>/Host_Core' */
  memset(&AXU5EV_Motor_Control_System_DW.move_state[0], 0, 26U * sizeof(double));

  /* End of SystemInitialize for SubSystem: '<S10>/Host_New_Frame' */

  /* SystemInitialize for Enabled SubSystem: '<S10>/Motion_Control' */
  /* SystemInitialize for Triggered SubSystem: '<S18>/Speed_Loop' */
  /* SystemInitialize for MATLAB Function: '<S25>/SpeedTerms' */
  AXU5EV_Motor_Control_System_DW.last = 0.0;
  AXU5EV_Motor_Control_System_DW.armed = false;
  AXU5EV_Motor_Control_System_DW.age = 0.0;
  AXU5EV_Motor_Control_System_DW.windows = 0.0;
  AXU5EV_Motor_Control_System_DW.fade = -1.0;
  AXU5EV_Motor_Control_System_DW.peak = 0.0;

  /* End of SystemInitialize for SubSystem: '<S18>/Speed_Loop' */

  /* SystemInitialize for MATLAB Function: '<S18>/Travel_Safety_Manager'
   *
   * Block description for '<S18>/Travel_Safety_Manager':
   *  Soft +/-110 mm acts on the final speed reference before Speed_Loop and
   *  permits inward motion. Direct Iq test does not share this soft-speed
   *  limiting path. Hard +/-120 mm inclusive latches until qualified
   *  explicit clear. Mechanical encoder origin is independent of the
   *  electrical alignment offset.
   */
  AXU5EV_Motor_Control_System_DW.blocked = 0.0;

  /* End of SystemInitialize for SubSystem: '<S10>/Motion_Control' */
  /* End of SystemInitialize for SubSystem: '<S2>/Qualified_Runtime' */

  /* SystemInitialize for MATLAB Function: '<S2>/Reference_Commit'
   *
   * Block description for '<S2>/Reference_Commit':
   *  Packages Id[A], Iq[A], omega[rad/s], offset[rad], alignment angle
   *  selection, PWM permit, PI reset and reference valid plus
   *  frame/version. HW_BINDING_PENDING for atomic AXI submission.
   */
  AXU5EV_Motor_Control_System_DW.version = 0U;
  AXU5EV_Motor_Control_System_DW.last_id = 0U;

  /* SystemInitialize for Outport: '<Root>/reference_commit' incorporates:
   *  Outport: '<S2>/reference_commit'
   *
   * Block description for '<Root>/reference_commit':
   *  PL command contract v1, 8 doubles. Id[A], Iq[A], omega[rad/s],
   *  offset[rad], alignment-angle bool, PWM permit bool, PI reset bool,
   *  valid bool.
   */
  memcpy(&AXU5EV_Motor_Control_System_Y.reference_commit[0],
         &AXU5EV_Motor_Control_Sys_ConstP.reference_commit_Y0[0], sizeof(double)
         << 3U);

  /* SystemInitialize for Outport: '<Root>/drive_outputs' incorporates:
   *  Outport: '<S2>/drive_outputs'
   *
   * Block description for '<Root>/drive_outputs':
   *  PL/driver command contract v1, 5 bools. RELCON, ENCON, F_Reset,
   *  OE_disable, external fault latch. true OE_disable prohibits physical
   *  output. Hardware drivers pending.
   */
  AXU5EV_Motor_Control_System_Y.drive_outputs[0] = false;
  AXU5EV_Motor_Control_System_Y.drive_outputs[1] = false;
  AXU5EV_Motor_Control_System_Y.drive_outputs[2] = false;
  AXU5EV_Motor_Control_System_Y.drive_outputs[3] = true;
  AXU5EV_Motor_Control_System_Y.drive_outputs[4] = false;

  /* End of SystemInitialize for RootInportFunctionCallGenerator generated from: '<Root>/PL_Frame_IRQ' */

  /* SystemInitialize for Outport: '<Root>/loop_observation' */
  memcpy(&AXU5EV_Motor_Control_System_Y.loop_observation[0],
         &AXU5EV_Motor_Control_System_DW.obs[0], 13U * sizeof(double));
  AXU5EV_Motor_Control_System_Y.loop_observation[13] =
    AXU5EV_Motor_Control_System_DW.kp;

  /* Outputs for Atomic SubSystem: '<Root>/Initialize_Controller' */
  /* DataStoreWrite: '<S1>/Set_Controller_Initialized' incorporates:
   *  Constant: '<S1>/Initialization_Complete'
   */
  AXU5EV_Motor_Control_System_DW.Initialized = true;

  /* End of Outputs for SubSystem: '<Root>/Initialize_Controller' */
}

/* Model terminate function */
void AXU5EV_Motor_Control_System_terminate(void)
{
  /* (no terminate code required) */
}

/*
 * File trailer for generated code.
 *
 * [EOF]
 */
