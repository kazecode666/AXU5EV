#ifndef AX05A_ONLINE_H
#define AX05A_ONLINE_H

#include <stdbool.h>
#include <stdint.h>

#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
void t11_status_received(void);
#ifdef MBDL4_CONTROL
uint32_t mbdl4_status(void);
uint32_t mbdl4_position_flags(void);
#endif
#endif

#define AX05A_SCHEMA 1u
#define AX05A_TRACE_CAPACITY 256u
#define AX05A_DQ_IDENT UINT32_C(0x41583501)

typedef enum {
    AX05A_IDLE, AX05A_CURRENT, AX05A_SPEED, AX05A_POSITION, AX05A_ALIGNMENT
#ifdef E4_CONTROL
    , AX05A_VOLTAGE
#define AX05A_LAST_MODE AX05A_VOLTAGE
#else
#define AX05A_LAST_MODE AX05A_ALIGNMENT
#endif
} Ax05aMode;

typedef enum {
    AX05A_SELECT, AX05A_SETPOINT, AX05A_CONFIRM, AX05A_START, AX05A_STOP,
    AX05A_ARM, AX05A_ALIGN_START, AX05A_ALIGN_RESET, AX05A_CALIBRATE,
    AX05A_FINE_PHASE, AX05A_PI_RESET, AX05A_CLEAR, AX05A_DRIVER_RESET
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
    , AX05A_RELAY, AX05A_ENABLE
#ifdef MBDL4_CONTROL
    , AX05A_ARM_MBDL4, AX05A_REFERENCE, AX05A_PAUSE
#ifdef E4_CONTROL
    , AX05A_PRECHARGE, AX05A_CONTACT, AX05A_END, AX05A_CAUSE_CLEARED, AX05A_ACK_FAULT
    , AX05A_LAMP, AX05A_PREPARE, AX05A_CH5_ENTER, AX05A_CH5_RELAY, AX05A_CH5_EXIT
    , AX05A_LIMIT, AX05A_PTP, AX05A_CANCEL_PTP
    , AX05A_SERVO, AX05A_PWM_OFF, AX05A_HALT, AX05A_SPEED_CONFIG, AX05A_POSITION_CONFIG
#define AX05A_LAST_ACTION AX05A_POSITION_CONFIG
#else
#define AX05A_LAST_ACTION AX05A_PAUSE
#endif
#else
#define AX05A_LAST_ACTION AX05A_ENABLE
#endif
#else
#define AX05A_LAST_ACTION AX05A_DRIVER_RESET
#endif
} Ax05aAction;

#ifdef E4_CONTROL
#define E4_CH5_MODE 32768u
enum {
    E4_STOP, E4_FEEDBACK, E4_CALIBRATION, E4_PRECHARGE, E4_ARMED,
    E4_RELAY_ON, E4_DRIVE_ENABLED, E4_ALIGNMENT, E4_READY, E4_RUN, E4_STOPPING, E4_FAULT
};
bool e4_relay_requested(void);
/* Published as part of the versioned dual-core snapshot. Never put compiler-
 * sized enums, pointers or bitfields in the shared DDR ABI. */
typedef struct {
    /* Action-tagged extension. Config actions never carry motion fields. */
    union {
        struct { double b_mm, v_pos, v_traj, a_traj, j_traj; };
        double tuning[5];
    };
    uint32_t repeat, count, dwell_ms;
} E4Plan;

enum { PTP_IDLE, PTP_MOVING, PTP_DWELL, PTP_DONE, PTP_CANCELLED, PTP_REJECTED };
enum { PTP_SINGLE, PTP_TO_START, PTP_TO_B, PTP_TO_A };
typedef struct {
    E4Plan plan;
    double a_mm, target_mm;
    uint64_t tick; /* first matched P0 for this leg */
    uint32_t phase, cycles, leg, dwell_left_ms;
} E4Ptp;

typedef struct {
    int32_t speed_um_s;
    uint32_t sample;
    uint8_t state, step, trip_enabled, valid;
} E4Peak;

/* ABI 10. QEP relative to the referenced origin, in signed micrometres.
 * Index 0..3 is the fit, 4..5 are held out. Version zero is a valid wrap. */
typedef struct {
    int32_t count[6], response[6];
    uint32_t sample[6], version[6];
    double theta, bias;
    int32_t low, high, path;
    uint16_t seen, error;
} E4Probe;

typedef struct {
    uint32_t state, step, target, wait, flags;
    uint32_t healthy, arrival_leg, settled, heartbeat, cal_version; /* ABI 6 reserved slot */
    uint32_t first_reason, first_sample, first_peak_q24, first_i_limit_q24;
    uint32_t first_v_limit_um_s, first_fault;
    uint32_t align_frames, hold_count, drop_count, angle_switched;
    uint32_t arrival_revision, arrival_sample; /* ABI 6 reserved slots */
    uint32_t exit_sample, pwm_off_sample, en_off_sample, relay_off_sample;
    int32_t first_speed_um_s, hold_speed_um_s, drop_speed_um_s;
    uint32_t first_speed_valid, reset_fault, reset_epoch;
    uint32_t bus_version, bus_pending, bus_sample, first_stage, first_target, first_current_valid;
    uint32_t first_state, first_flags, first_detail, first_sample_flags, first_expected_enable;
    uint32_t first_cal_version, first_bus_version, first_sum_valid;
    int32_t first_sum_q24;
    int32_t bus_gain_q24; /* PL-active CH5 coefficient, independent of MC_U_Q24 */
    uint32_t first_phase;
    int32_t first_signed_q24;
    uint32_t exit_mode, break_mask, break_sample, alignment_exit_ok;
    double hold_position_mm, drop_position_mm, v_limit;
    E4Ptp ptp;
    E4Peak speed_peaks[21];
    uint32_t v_transition;
    E4Probe probe;
} E4Status;
bool ax05a_an706_bus(uint32_t version, uint32_t enable, int32_t bias, int32_t gain);
void e4_status(E4Status *s);

typedef struct {
    double obs[14], u, q, delta, dx, peak;
    uint64_t tick, speed_tick, position_tick, start_tick, end_tick;
    uint32_t sample, speed_sample, position_sample, speed_version, position_version;
    uint32_t speed_request, position_request, speed_active, position_active;
    uint32_t revision, version, target, committed, p0, saturated, hits, starts, ends;
    /* Appended in the matched app23 pair. Group masks: bit 0 speed, bit 1 position. */
    uint8_t pending, initial, source, end_reason;
} E4Loops;
void e4_loops(E4Loops *out);
#endif

typedef enum {
    AX05A_ACCEPTED, AX05A_BAD_REQUEST, AX05A_OUT_OF_RANGE, AX05A_STOP_FIRST,
    AX05A_NOT_READY, AX05A_REAL_INHIBITED, AX05A_PENDING, AX05A_PL_DENIED
} Ax05aDecision;

typedef struct {
    uint32_t schema, request_id;
    Ax05aAction action;
    Ax05aMode mode;
    uint32_t selected_revision;
    double position_mm, speed_mm_s, id_a, iq_a, fine_phase_rad;
#ifdef E4_CONTROL
    E4Plan plan;
#endif
} Ax05aRequest;

#ifdef E4_CONTROL
#include <float.h>
#include <math.h>
static inline bool e4_tuning_valid(const Ax05aRequest *r)
{
    const double *t = r->plan.tuning;
    if (r->mode || r->selected_revision) return false;
    if (r->action == AX05A_POSITION_CONFIG)
        return t[0] >= 4 && t[0] <= 6 && !t[1] && !t[2] && !t[3] && !t[4];
    /* Even the full signed 64-bit count span at 0.2 mm/s per count
     * plus the ramp is below 2^62. Reserve one bit for delayed Kaw. */
    return t[0] >= DBL_MIN && t[0] <= DBL_MAX / 0x1p63 &&
        isfinite(t[1]) && t[1] * .001 >= DBL_MIN && t[1] * .001 <= DBL_MAX / 0x1p63 &&
        t[2] >= .1 && t[2] <= .6 && (t[3] == 0 || t[3] == 1) &&
        t[4] >= 0 && t[4] <= .1;
}
#endif

typedef struct {
    uint32_t request_id, accepted_revision;
    Ax05aDecision decision;
} Ax05aReply;

typedef struct {
    uint32_t selected_revision, confirmed_revision, dispatched_revision;
#if defined(RO_CONTROL) || defined(RO_NETWORK)
    uint32_t selected_mode; /* Inter-core ABI, independent of GCC enum width. */
#else
    Ax05aMode selected_mode;
#endif
    bool selection_confirmed, armed, clear_confirmed, stop_pending;
} Ax05aControlStatus;

enum {
    AX05A_PS = 1u, AX05A_ADC = 2u, AX05A_FOC_REF = 4u, AX05A_DQ = 8u,
    AX05A_ALL = AX05A_PS | AX05A_ADC | AX05A_FOC_REF | AX05A_DQ
};

#ifdef E4_CONTROL
#define E4_ALIGN_TRACE (16u | AX05A_ALL)
#define E4_UNLOAD_TRACE (32u | AX05A_ALL)
bool e4_start_capture(uint32_t groups, uint32_t saved);
static inline bool e4_ready_read(const E4Status *s, uint32_t drive)
{
    return s->state == E4_READY && !s->wait && s->target == 1u && (drive & 127u) == 49u;
}
bool e4_trace_active(void);
void e4_fault_poll(void);
#endif

static inline bool ax05a_trace_mask_valid(uint32_t groups)
{
#ifdef E4_CONTROL
    if (groups == E4_ALIGN_TRACE || groups == E4_UNLOAD_TRACE) return true;
#endif
    return groups && !(groups & ~AX05A_ALL);
}

enum { AN706_LANES = 5, AN706_DIAG_SCHEMA = 2 };
#define AN706_DIAG_IDENT UINT32_C(0x41374331)
#define AN706_DIAG_EPOCH UINT32_C(0x41374301)

typedef struct {
    uint32_t valid_mask, active_enable, cal_samples, fault;
    uint32_t sample_version[AN706_LANES], active_version[AN706_LANES];
    int32_t active_bias_q16[AN706_LANES];
    int16_t raw[AN706_LANES];
    uint32_t convst_count, encoder_version, phase_count;
    int32_t qep_count, z_count;
    uint64_t z_tick;
    double idc_a, vdc_v, current_sum_a, foc_vdc_v;
    bool present, raw_valid, foc_vdc_valid, z_seen;
    bool qep_buffer_requested;
} Ax05aAn706;

typedef struct {
    uint32_t sample_id, qep_feedback_epoch;
    uint64_t tick;
    uint32_t command_revision, quality, fault, stop_reason, mode, alignment_state;
    uint32_t commit_version, commit_target, commit_result, accepted_version, accepted_target;
    uint32_t p0_version, p0_target, host_status, host_receipt_revision;
#ifdef E4_CONTROL
    bool sample_bus_valid;
    uint8_t stage_readback, control_state;
    bool pwm_receipt;
#endif
    double position_mm, speed_mm_s, position_ref_mm, speed_ref_mm_s, position_loop_speed_ref_mm_s;
    double selected_position_mm, selected_speed_mm_s, selected_id_a, selected_iq_a;
    double fine_phase_rad, auto_phase_rad;
    bool position_valid, speed_valid, reference_permitted, commit_accepted, p0_valid;
    bool host_ready, alignment_done;
    bool qep_feedback_qualified;
#ifdef E4_CONTROL
    /* Matching P0 adoption of the preceding accepted control packet.
     * The two dq slots are volts only in AX05A_VOLTAGE, amperes otherwise. */
    bool fixed_angle, voltage_ref, speed_trip_enabled;
    uint32_t adopted_revision, adopted_mode;
    double adopted_id_a, adopted_iq_a, adopted_angle_rad;
    double adopted_speed_mm_s, adopted_position_mm;
    double v_limit, v_pos, v_plan_mm_s;
    uint64_t adopted_tick, ptp_tick;
    uint32_t ptp_phase, ptp_cycles, ptp_leg;
#endif
} Ax05aPsFrame;

typedef struct {
    uint32_t schema, groups, pl_sequence, dq_extension_id;
    uint32_t sample_id;
#ifdef E4_CONTROL
    uint32_t duty_u_q30;
#endif
    uint64_t tick;
    Ax05aPsFrame ps;
    uint32_t adc_quality, adc_calibration_version;
    bool current_valid, calibration_done_a, calibration_done_b, encoder_angle_valid;
#ifdef E4_CONTROL
    uint32_t duty_v_q30;
#endif
    double ia_a, ib_a, ic_a, offset_a_counts, offset_b_counts;
    double encoder_angle_rad;
    uint32_t foc_reference_version;
#ifdef E4_CONTROL
    uint32_t duty_w_q30;
#endif
    double id_ref_a, iq_ref_a, electrical_angle_rad;
    double id_a, iq_a, ud_v, uq_v;
#ifdef MBDL4_CONTROL
    double ud_raw_v, uq_raw_v;
#endif
    Ax05aAn706 an706;
} Ax05aSample;

typedef struct {
    uint32_t sequence, words[82];
    uint32_t status, irq_frames, exact_ack_count, overruns, commits, rejects, stop_reason;
    uint32_t rt_sample_id, rt_quality, rt_fault, rt_drive_flags, rt_ctrl_enable;
    uint64_t rt_tick;
    uint32_t pwm_status, pwm_adopted_sequence, pwm_compare[3], pwm_period, pwm_deadtime, pwm_use_permission;
    bool pwm_receipt_coherent;
    uint32_t diagnostic_schema, diagnostic_epoch;
} Ax05aDiagnostics;

typedef struct {
    uint32_t schema, application_id, pl_interface_id, hardware_profile;
    uint32_t pl_ticks_hz, channel_mask, capture_id, count, missed, duplicates, dq_extension_id;
    uint32_t first_groups, first_mode, first_command_revision, first_foc_reference_version;
    double first_id_ref_a, first_iq_ref_a, first_offset_a_counts, first_offset_b_counts;
    bool active, full, discontinuous;
#ifdef E4_CONTROL
    bool triggered, ended_early, update_trigger, unload_trigger;
    uint32_t trigger_id, control_missing, trigger_revision;
    uint64_t trigger_tick;
#endif
} Ax05aTraceInfo;
#ifdef E4_CONTROL
bool e4_fault_read(uint32_t id, Ax05aSample *sample);
#endif

/* All calls belong to one foreground owner. They are not wire structs. */
/* Keep callable entry points in the target ELF for the no-power debugger. */
#define AX05A_API __attribute__((noinline))
AX05A_API Ax05aReply ax05a_submit(const Ax05aRequest *request);
AX05A_API Ax05aControlStatus ax05a_control_status(void);
AX05A_API bool ax05a_read_sample(Ax05aSample *sample);
AX05A_API bool ax05a_read_diagnostics(Ax05aDiagnostics *diagnostics);
AX05A_API bool ax05a_trace_start(uint32_t groups);
AX05A_API bool ax05a_trace_poll(void);
AX05A_API void ax05a_trace_stop(void);
AX05A_API Ax05aTraceInfo ax05a_trace_info(void);
AX05A_API bool ax05a_trace_read(uint32_t capture_id, uint32_t index, Ax05aSample *sample);
AX05A_API bool ax05a_an706_configure(uint32_t version, uint32_t enable,
    const int32_t bias[AN706_LANES], const int32_t gain[AN706_LANES]);
AX05A_API bool ax05a_an706_calibration(uint32_t operation, uint32_t version);
AX05A_API uint64_t ax05a_an706_receipt_tick(void);
#undef AX05A_API

#endif
