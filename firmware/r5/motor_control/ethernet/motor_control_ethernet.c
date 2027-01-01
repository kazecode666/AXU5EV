#include "motor_control_ethernet.h"
#if defined(RO_NETWORK) && defined(E4_CONTROL)
#include "eth_service.h"
#endif
#include "ax04b_registers.h"
#ifdef AX04B_TIMING
#include "ax04b_timing.h"
#endif
#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef MBDL4_CONTROL
#include "motor_params.h"
#ifdef E2_DUAL
#include "e2_proxy.inc"
#endif
#endif

enum { PROTOCOL_VERSION = 1, TRACE_BATCH = 2, TRACE_INTERVAL_MS = 2 };
#ifdef E4_CONTROL
enum { LINE_SIZE = 384 }; /* PTP includes two endpoints and motion limits */
#else
enum { LINE_SIZE = 192 };
#endif

typedef struct {
    char *buffer;
    size_t capacity, used;
} Response;

static uint32_t app_id, hardware_profile, link_speed;

static void append(Response *response, const char *format, ...)
{
    if (response->used >= response->capacity) {
        return;
    }
    const size_t available = response->capacity - response->used;
    va_list args;
    va_start(args, format);
    const int result = vsnprintf(response->buffer + response->used, available, format, args);
    va_end(args);
    if (result < 0 || (size_t)result >= available) {
        response->used = response->capacity;
    } else {
        response->used += (size_t)result;
    }
}

static void number(Response *response, const char *name, double value)
{
    if (isfinite(value)) {
        append(response, ",\"%s\":%.17g", name, value);
    } else {
        append(response, ",\"%s\":null", name);
    }
}

#define UINT_FIELD(obj, field) append(response, ",\"" #field "\":%" PRIu32, (uint32_t)(obj)->field)
#define REAL_FIELD(obj, field) number(response, #field, (obj)->field)
#define BOOL_FIELD(obj, field) append(response, ",\"" #field "\":%s", (obj)->field ? "true" : "false")

static void write_status(Response *response, const Ax05aControlStatus *status)
{
    UINT_FIELD(status, selected_revision);
    UINT_FIELD(status, confirmed_revision);
    UINT_FIELD(status, dispatched_revision);
    UINT_FIELD(status, selected_mode);
    BOOL_FIELD(status, selection_confirmed);
    BOOL_FIELD(status, armed);
    BOOL_FIELD(status, clear_confirmed);
    BOOL_FIELD(status, stop_pending);
#ifdef MBDL4_CONTROL
    append(response, ",\"position_flags\":%" PRIu32, mbdl4_position_flags());
    append(response, ",\"drive_status\":%" PRIu32, mbdl4_status());
#endif
}

#if defined(E4_CONTROL) && defined(RO_NETWORK)
static void write_loops(Response *response, const E4Loops *l)
{
    static const char *const names[] = {"kp_asr", "ki_asr", "iq_int_limit", "assist", "amplitude",
        "r", "v", "e", "p", "i", "f", "reset", "clear_i", "kp_pos"};
    append(response, ",\"loops\":{\"tick\":%" PRIu64, l->tick);
    for (unsigned i = 0; i < 14; ++i) number(response, names[i], l->obs[i]);
    REAL_FIELD(l, u);
    REAL_FIELD(l, q);
    REAL_FIELD(l, delta);
    REAL_FIELD(l, dx);
    REAL_FIELD(l, peak);
    append(response, ",\"speed_tick\":%" PRIu64, l->speed_tick);
    append(response, ",\"position_tick\":%" PRIu64, l->position_tick);
    append(response, ",\"start_tick\":%" PRIu64, l->start_tick);
    append(response, ",\"end_tick\":%" PRIu64, l->end_tick);
    UINT_FIELD(l, sample);
    UINT_FIELD(l, speed_sample);
    UINT_FIELD(l, position_sample);
    UINT_FIELD(l, speed_version);
    UINT_FIELD(l, position_version);
    UINT_FIELD(l, speed_request);
    UINT_FIELD(l, position_request);
    UINT_FIELD(l, speed_active);
    UINT_FIELD(l, position_active);
    UINT_FIELD(l, revision);
    UINT_FIELD(l, version);
    UINT_FIELD(l, target);
    UINT_FIELD(l, committed);
    UINT_FIELD(l, p0);
    UINT_FIELD(l, saturated);
    UINT_FIELD(l, hits);
    UINT_FIELD(l, starts);
    UINT_FIELD(l, ends);
    UINT_FIELD(l, pending);
    UINT_FIELD(l, initial);
    UINT_FIELD(l, source);
    UINT_FIELD(l, end_reason);
    append(response, "}");
}
#endif

static void write_sample(Response *response, const Ax05aSample *sample)
{
    append(response, "{\"sample_id\":%" PRIu32, sample->sample_id);
#if defined(E4_CONTROL) && defined(RO_NETWORK)
    if (sample == &view.sample) write_loops(response, &view.loops);
#endif
#ifdef E4_CONTROL
    if (sample->tick == UINT64_MAX) append(response, ",\"tick\":null");
    else
#endif
        append(response, ",\"tick\":%" PRIu64, sample->tick);
    UINT_FIELD(sample, schema);
    UINT_FIELD(sample, groups);
    UINT_FIELD(sample, pl_sequence);
    UINT_FIELD(sample, dq_extension_id);
    UINT_FIELD(sample, adc_quality);
    UINT_FIELD(sample, adc_calibration_version);
    UINT_FIELD(sample, foc_reference_version);
    BOOL_FIELD(sample, current_valid);
    BOOL_FIELD(sample, calibration_done_a);
    BOOL_FIELD(sample, calibration_done_b);
    BOOL_FIELD(sample, encoder_angle_valid);
    const Ax05aAn706 *adc = &sample->an706;
    number(response, "ia_a", !adc->present || (adc->valid_mask & 1u) ? sample->ia_a : NAN);
    number(response, "ib_a", !adc->present || (adc->valid_mask & 2u) ? sample->ib_a : NAN);
    number(response, "ic_a", !adc->present || (adc->valid_mask & 4u) ? sample->ic_a : NAN);
#ifdef E4_CONTROL
    const bool voltage = sample->ps.voltage_ref;
    const bool ref = (sample->groups & AX05A_FOC_REF) != 0;
    const bool dq = (sample->groups & AX05A_DQ) != 0;
    number(response, "ud_ref_v", voltage && (sample->groups & AX05A_FOC_REF) ? sample->id_ref_a : NAN);
    number(response, "uq_ref_v", voltage && (sample->groups & AX05A_FOC_REF) ? sample->iq_ref_a : NAN);
    number(response, "id_ref_a", voltage || !ref ? NAN : sample->id_ref_a);
    number(response, "iq_ref_a", voltage || !ref ? NAN : sample->iq_ref_a);
    number(response, "id_a", dq ? sample->id_a : NAN);
    number(response, "iq_a", dq ? sample->iq_a : NAN);
    number(response, "ud_raw_v", dq ? sample->ud_raw_v : NAN);
    number(response, "uq_raw_v", dq ? sample->uq_raw_v : NAN);
    number(response, "ud_v", dq ? sample->ud_v : NAN);
    number(response, "uq_v", dq ? sample->uq_v : NAN);
    number(response, "electrical_angle_rad", ref ? sample->electrical_angle_rad : NAN);
#else
    REAL_FIELD(sample, id_ref_a);
    REAL_FIELD(sample, iq_ref_a);
    REAL_FIELD(sample, id_a);
    REAL_FIELD(sample, iq_a);
#ifdef MBDL4_CONTROL
    REAL_FIELD(sample, ud_raw_v);
    REAL_FIELD(sample, uq_raw_v);
#endif
    REAL_FIELD(sample, ud_v);
    REAL_FIELD(sample, uq_v);
    REAL_FIELD(sample, electrical_angle_rad);
#endif
    REAL_FIELD(sample, offset_a_counts);
    REAL_FIELD(sample, offset_b_counts);
    REAL_FIELD(sample, encoder_angle_rad);
    if (adc->present) {
        append(response, ",\"adc_schema\":%u", AN706_DIAG_SCHEMA);
#ifdef MOTOR_CONTROL_AN706_NOMINAL
        if (adc->active_enable != 0u) {
            append(response, ",\"gain_source\":\"nominal\"");
        }
#endif
        UINT_FIELD(adc, valid_mask);
        UINT_FIELD(adc, active_enable);
        UINT_FIELD(adc, cal_samples);
        append(response, ",\"measurement_fault\":%" PRIu32, adc->fault);
        UINT_FIELD(adc, convst_count);
        UINT_FIELD(adc, encoder_version);
        UINT_FIELD(adc, phase_count);
        BOOL_FIELD(adc, raw_valid);
        BOOL_FIELD(adc, foc_vdc_valid);
        BOOL_FIELD(adc, z_seen);
        BOOL_FIELD(adc, qep_buffer_requested);
        append(response, ",\"qep_receiver_ready\":%s",
            (sample->groups & AX05A_PS) == 0u ? "null" :
            (sample->ps.quality & AX04B_ENCODER_READY) != 0u ? "true" : "false");
        BOOL_FIELD(&sample->ps, qep_feedback_qualified);
        UINT_FIELD(&sample->ps, qep_feedback_epoch);
        append(response, ",\"qep_count\":%" PRId32 ",\"z_count\":%" PRId32 ",\"z_tick\":%" PRIu64,
            adc->qep_count, adc->z_count, adc->z_tick);
        number(response, "idc_a", (adc->valid_mask & 8u) != 0u ? adc->idc_a : NAN);
        number(response, "vdc_v", (adc->valid_mask & 16u) != 0u ? adc->vdc_v : NAN);
        number(response, "current_sum_a", (adc->valid_mask & 32u) != 0u ? adc->current_sum_a : NAN);
        number(response, "foc_vdc_v", adc->foc_vdc_valid ? adc->foc_vdc_v : NAN);
        append(response, ",\"adc_lanes\":[");
        for (unsigned i = 0u; i < AN706_LANES; ++i) {
            append(response, "%s{\"raw\":%d,\"bias_q16\":%" PRId32
                ",\"active_version\":%" PRIu32 ",\"sample_version\":%" PRIu32 "}",
                i == 0u ? "" : ",", (int)adc->raw[i], adc->active_bias_q16[i],
                adc->active_version[i], adc->sample_version[i]);
        }
        append(response, "]");
    }
    const Ax05aPsFrame *ps = &sample->ps;
#ifdef E4_CONTROL
    if (sample->groups & AX05A_PS) {
        UINT_FIELD(ps, speed_trip_enabled);
        number(response, "v_trip", ps->speed_trip_enabled ? MC_V_TRIP : 0.0);
        REAL_FIELD(ps, v_limit);
        REAL_FIELD(ps, v_pos);
        REAL_FIELD(ps, v_plan_mm_s);
        UINT_FIELD(ps, ptp_phase);
        UINT_FIELD(ps, ptp_cycles);
        UINT_FIELD(ps, ptp_leg);
        append(response, ",\"ptp_tick\":%" PRIu64, ps->ptp_tick);
        UINT_FIELD(ps, adopted_mode);
        UINT_FIELD(ps, adopted_revision);
        append(response, ",\"adopted_tick\":%" PRIu64, ps->adopted_tick);
        const bool test = ps->adopted_mode == AX05A_VOLTAGE;
        number(response, "adopted_ud_v", test ? ps->adopted_id_a : NAN);
        number(response, "adopted_uq_v", test ? ps->adopted_iq_a : NAN);
        number(response, "adopted_id_a", test ? NAN : ps->adopted_id_a);
        number(response, "adopted_iq_a", test ? NAN : ps->adopted_iq_a);
        REAL_FIELD(ps, adopted_speed_mm_s);
        REAL_FIELD(ps, adopted_position_mm);
        REAL_FIELD(ps, adopted_angle_rad);
        BOOL_FIELD(ps, fixed_angle);
        UINT_FIELD(ps, stage_readback);
        UINT_FIELD(ps, control_state);
        BOOL_FIELD(ps, pwm_receipt);
        if (ps->pwm_receipt && dq) {
            UINT_FIELD(sample, duty_u_q30);
            UINT_FIELD(sample, duty_v_q30);
            UINT_FIELD(sample, duty_w_q30);
        } else {
            append(response, ",\"duty_u_q30\":null,\"duty_v_q30\":null,\"duty_w_q30\":null");
        }
    }
#endif
    UINT_FIELD(ps, command_revision);
    UINT_FIELD(ps, mode);
    UINT_FIELD(ps, alignment_state);
    UINT_FIELD(ps, quality);
    UINT_FIELD(ps, fault);
    UINT_FIELD(ps, stop_reason);
    UINT_FIELD(ps, host_status);
    UINT_FIELD(ps, host_receipt_revision);
    UINT_FIELD(ps, commit_version);
    UINT_FIELD(ps, commit_target);
    UINT_FIELD(ps, commit_result);
    UINT_FIELD(ps, accepted_version);
    UINT_FIELD(ps, accepted_target);
    UINT_FIELD(ps, p0_version);
    UINT_FIELD(ps, p0_target);
    BOOL_FIELD(ps, position_valid);
    BOOL_FIELD(ps, speed_valid);
    BOOL_FIELD(ps, reference_permitted);
    BOOL_FIELD(ps, host_ready);
    BOOL_FIELD(ps, alignment_done);
    BOOL_FIELD(ps, commit_accepted);
    BOOL_FIELD(ps, p0_valid);
    number(response, "position_mm", !adc->present || ps->position_valid ? ps->position_mm : NAN);
    number(response, "speed_mm_s", !adc->present || ps->speed_valid ? ps->speed_mm_s : NAN);
#ifdef E4_CONTROL
    if (!(sample->groups & AX05A_PS)) {
        append(response, ",\"position_ref_mm\":null,\"speed_ref_mm_s\":null,"
               "\"position_loop_speed_ref_mm_s\":null,\"fine_phase_rad\":null,\"auto_phase_rad\":null}");
        return;
    }
#endif
    REAL_FIELD(ps, position_ref_mm);
    REAL_FIELD(ps, speed_ref_mm_s);
    REAL_FIELD(ps, position_loop_speed_ref_mm_s);
    REAL_FIELD(ps, fine_phase_rad);
    REAL_FIELD(ps, auto_phase_rad);
    append(response, "}");
}

#if defined(RO_NETWORK) && defined(E4_CONTROL)
static void write_task(Response *response, const E4Status *e)
{
    const E4Ptp *p = &e->ptp;
    append(response, ",\"ptp\":{\"tick\":%" PRIu64, p->tick);
    UINT_FIELD(p, phase);
    UINT_FIELD(p, cycles);
    UINT_FIELD(p, leg);
    UINT_FIELD(e, arrival_revision);
    UINT_FIELD(e, arrival_leg);
    UINT_FIELD(e, arrival_sample);
    UINT_FIELD(p, dwell_left_ms);
    REAL_FIELD(p, target_mm);
    REAL_FIELD(p, a_mm);
    REAL_FIELD(&p->plan, b_mm);
    REAL_FIELD(&p->plan, v_pos);
    REAL_FIELD(&p->plan, v_traj);
    REAL_FIELD(&p->plan, a_traj);
    REAL_FIELD(&p->plan, j_traj);
    UINT_FIELD(&p->plan, repeat);
    UINT_FIELD(&p->plan, count);
    UINT_FIELD(&p->plan, dwell_ms);
    append(response, "}");
}

static void write_evidence(Response *response, const E4Status *e)
{
    UINT_FIELD(e, first_flags);
    UINT_FIELD(e, first_detail);
    UINT_FIELD(e, first_sample_flags);
    UINT_FIELD(e, first_expected_enable);
    UINT_FIELD(e, first_cal_version);
    UINT_FIELD(e, first_bus_version);
    UINT_FIELD(e, first_sum_valid);
    append(response, ",\"first_sum_q24\":%" PRId32, e->first_sum_q24);
    UINT_FIELD(e, first_stage);
    UINT_FIELD(e, first_target);
    UINT_FIELD(e, first_current_valid);
    UINT_FIELD(e, first_peak_q24);
    UINT_FIELD(e, first_phase);
    append(response, ",\"first_signed_q24\":%" PRId32, e->first_signed_q24);
    UINT_FIELD(e, first_i_limit_q24);
    UINT_FIELD(e, first_v_limit_um_s);
    UINT_FIELD(e, first_fault);
    UINT_FIELD(e, first_speed_valid);
    UINT_FIELD(e, hold_count);
    UINT_FIELD(e, drop_count);
    REAL_FIELD(e, hold_position_mm);
    REAL_FIELD(e, drop_position_mm);
    append(response, ",\"speed_peaks\":[");
    const char *sep = "";
    for (unsigned i = 0; i < sizeof(e->speed_peaks) / sizeof(E4Peak); ++i) {
        const E4Peak *peak = &e->speed_peaks[i];
        if (!peak->valid) continue;
        append(response, "%s{\"speed_um_s\":%" PRId32, sep, peak->speed_um_s);
        UINT_FIELD(peak, state);
        UINT_FIELD(peak, step);
        UINT_FIELD(peak, sample);
        UINT_FIELD(peak, trip_enabled);
        append(response, "}");
        sep = ",";
    }
    append(response, "]");
    append(response, ",\"first_speed_um_s\":%" PRId32 ",\"hold_speed_um_s\":%" PRId32
        ",\"drop_speed_um_s\":%" PRId32, e->first_speed_um_s, e->hold_speed_um_s, e->drop_speed_um_s);
}

static void write_link(Response *response, const char *key, const volatile EthLink *link)
{
    append(response, ",\"%s\":{\"received_id\":%" PRIu32, key, link->received_id);
    UINT_FIELD(link, completed_id);
    UINT_FIELD(link, ipc_error_id);
    UINT_FIELD(link, tx_id);
    UINT_FIELD(link, session);
    UINT_FIELD(link, mss);
    UINT_FIELD(link, tx_bytes);
    UINT_FIELD(link, tx_written);
    append(response, ",\"tx_remaining\":%" PRIu32, link->tx_bytes - link->tx_written);
    UINT_FIELD(link, tx_acked);
    UINT_FIELD(link, sndbuf_zero);
    UINT_FIELD(link, stack_unsent);
    UINT_FIELD(link, write_blocked_id);
    UINT_FIELD(link, output_error_id);
    UINT_FIELD(link, tx_output_mem_errors);
    UINT_FIELD(link, tx_output_retries);
    append(response, ",\"output_error\":%d,\"retry_output\":%d}", link->output_error, link->retry_output);
}
#endif

static void write_diagnostics(Response *response, const Ax05aDiagnostics *diag)
{
    UINT_FIELD(diag, sequence);
    if (diag->diagnostic_schema == AN706_DIAG_SCHEMA) {
        UINT_FIELD(diag, diagnostic_schema);
        UINT_FIELD(diag, diagnostic_epoch);
    }
    UINT_FIELD(diag, status);
    UINT_FIELD(diag, irq_frames);
    UINT_FIELD(diag, exact_ack_count);
    UINT_FIELD(diag, overruns);
    UINT_FIELD(diag, commits);
    UINT_FIELD(diag, rejects);
    UINT_FIELD(diag, stop_reason);
    UINT_FIELD(diag, rt_sample_id);
    append(response, ",\"rt_tick\":%" PRIu64, diag->rt_tick);
    UINT_FIELD(diag, rt_quality);
    UINT_FIELD(diag, rt_fault);
    UINT_FIELD(diag, rt_drive_flags);
    UINT_FIELD(diag, rt_ctrl_enable);
    UINT_FIELD(diag, pwm_status);
    UINT_FIELD(diag, pwm_adopted_sequence);
    UINT_FIELD(diag, pwm_period);
    UINT_FIELD(diag, pwm_deadtime);
    UINT_FIELD(diag, pwm_use_permission);
    BOOL_FIELD(diag, pwm_receipt_coherent);
    append(response, ",\"pwm_compare\":[%" PRIu32 ",%" PRIu32 ",%" PRIu32 "],\"words\":[",
        diag->pwm_compare[0], diag->pwm_compare[1], diag->pwm_compare[2]);
    for (size_t i = 0; i < 80u /* stable wire format */; ++i) {
        append(response, "%s%" PRIu32, i ? "," : "", diag->words[i]);
    }
    append(response, "]");
}

#if !defined(RO_NETWORK) || defined(E2_DUAL)
static void write_trace_info(Response *response, const Ax05aTraceInfo *info)
{
    UINT_FIELD(info, schema);
    UINT_FIELD(info, application_id);
    UINT_FIELD(info, pl_interface_id);
    UINT_FIELD(info, hardware_profile);
    UINT_FIELD(info, pl_ticks_hz);
    UINT_FIELD(info, dq_extension_id);
    UINT_FIELD(info, channel_mask);
    UINT_FIELD(info, capture_id);
    UINT_FIELD(info, count);
    UINT_FIELD(info, missed);
    UINT_FIELD(info, duplicates);
    UINT_FIELD(info, first_groups);
    UINT_FIELD(info, first_mode);
    UINT_FIELD(info, first_command_revision);
    UINT_FIELD(info, first_foc_reference_version);
#ifdef E4_CONTROL
    const bool volts = info->first_mode == AX05A_VOLTAGE;
    const bool ref = (info->first_groups & AX05A_FOC_REF) != 0;
    number(response, "first_ud_ref_v", ref && volts ? info->first_id_ref_a : NAN);
    number(response, "first_uq_ref_v", ref && volts ? info->first_iq_ref_a : NAN);
    number(response, "first_id_ref_a", ref && !volts ? info->first_id_ref_a : NAN);
    number(response, "first_iq_ref_a", ref && !volts ? info->first_iq_ref_a : NAN);
#else
    REAL_FIELD(info, first_id_ref_a);
    REAL_FIELD(info, first_iq_ref_a);
#endif
    REAL_FIELD(info, first_offset_a_counts);
    REAL_FIELD(info, first_offset_b_counts);
    BOOL_FIELD(info, active);
    BOOL_FIELD(info, full);
    BOOL_FIELD(info, discontinuous);
#ifdef E4_CONTROL
    BOOL_FIELD(info, triggered);
    BOOL_FIELD(info, ended_early);
    BOOL_FIELD(info, update_trigger);
    BOOL_FIELD(info, unload_trigger);
    UINT_FIELD(info, trigger_id);
    UINT_FIELD(info, control_missing);
    UINT_FIELD(info, trigger_revision);
    append(response, ",\"trigger_tick\":%" PRIu64, info->trigger_tick);
#endif
}

#endif
static const char *skip_space(const char *text)
{
    while (isspace((unsigned char)*text)) {
        ++text;
    }
    return text;
}

static bool uint_arg(const char **text, uint32_t *value)
{
    const char *begin = skip_space(*text);
    if (!isdigit((unsigned char)*begin)) {
        return false;
    }
    char *end;
    errno = 0;
    const uintmax_t result = strtoumax(begin, &end, 10);
    if (errno != 0 || result > UINT32_MAX || (*end && !isspace((unsigned char)*end))) {
        return false;
    }
    *text = skip_space(end);
    *value = (uint32_t)result;
    return true;
}

#ifdef AX04B_TIMING
static void write_timing_identity(Response *response, const TimingIdentity *id)
{
    append(response, "{\"pl_tick\":%" PRIu64, id->pl_tick);
    UINT_FIELD(id, seq);
    UINT_FIELD(id, sample_id);
    UINT_FIELD(id, version);
    UINT_FIELD(id, target);
    UINT_FIELD(id, entry_phase);
    UINT_FIELD(id, mode);
    UINT_FIELD(id, result);
    UINT_FIELD(id, stop_reason);
    UINT_FIELD(id, rate);
    append(response, "}");
}

static void write_timing_frame(Response *response, const TimingFrame *f)
{
    append(response, "{\"frame\":");
    write_timing_identity(response, &f->id);
    UINT_FIELD(f, events);
    BOOL_FIELD(f, valid);
    BOOL_FIELD(f, model_ran);
    BOOL_FIELD(f, safety_reentry);
    BOOL_FIELD(f, read_done_valid);
    BOOL_FIELD(f, ack_done_valid);
    BOOL_FIELD(f, attempted);
    BOOL_FIELD(f, accepted);
    UINT_FIELD(f, entry);
    UINT_FIELD(f, read_done);
    UINT_FIELD(f, model_done);
    UINT_FIELD(f, accept_done);
    UINT_FIELD(f, ack_begin);
    UINT_FIELD(f, ack_done);
    UINT_FIELD(f, irq_end);
    UINT_FIELD(f, safety_begin);
    UINT_FIELD(f, safety_done);
    UINT_FIELD(f, before_phase);
    UINT_FIELD(f, after_phase);
    UINT_FIELD(f, before_id);
    UINT_FIELD(f, after_id);
    UINT_FIELD(f, accepted_version);
    UINT_FIELD(f, accepted_target);
    UINT_FIELD(f, expected_version);
    UINT_FIELD(f, expected_target);
    UINT_FIELD(f, applied_version);
    UINT_FIELD(f, applied_target);
    UINT_FIELD(f, overrun_delta);
    UINT_FIELD(f, pl_status);
    UINT_FIELD(f, feedback_status);
    UINT_FIELD(f, quality);
    UINT_FIELD(f, fault);
    BOOL_FIELD(f, applied_coherent);
    append(response, "}");
}

static void write_timing_summary(Response *response, const TimingWindow *w)
{
    static const char *const ends[] = {"open", "not_started", "early_stop", "elapsed"};
    uint32_t divisor;
    const uint32_t cpu_hz = motor_control_timing_clock(&divisor);
    append(response, ",\"timing_schema\":%u,\"cpu_hz\":%" PRIu32 ",\"pmu_divisor\":%" PRIu32
        ",\"pl_hz\":%u,\"irq_phase\":%u,\"deadline_phase\":%u,\"start_tick\":%" PRIu64
        ",\"end_reason\":\"%s\"",
        AX04B_TIMING_SCHEMA, cpu_hz, divisor, AX04B_PL_HZ, AX04B_IRQ_PHASE,
        AX04B_DEADLINE_PHASE, w->start_tick, ends[w->end_reason]);
    UINT_FIELD(w, delay_ms);
    UINT_FIELD(w, duration_ms);
    UINT_FIELD(w, planned_frames);
    UINT_FIELD(w, frames);
    UINT_FIELD(w, valid);
    UINT_FIELD(w, missing);
    UINT_FIELD(w, discontinuities);
    UINT_FIELD(w, rejects);
    UINT_FIELD(w, late_or_target);
    UINT_FIELD(w, overruns);
    UINT_FIELD(w, invalid);
    UINT_FIELD(w, transitions);
    UINT_FIELD(w, unbracketed);
    UINT_FIELD(w, applied);
    UINT_FIELD(w, receipt_errors);
    UINT_FIELD(w, receipt_unresolved);
    UINT_FIELD(w, spurious);
    UINT_FIELD(w, bad_snapshots);
    append(response, ",\"first_events\":%" PRIu32, w->first_anomaly.events);
    UINT_FIELD(w, max_foreground_mask);
    BOOL_FIELD(w, detailed);
    append(response, ",\"first\":");
    write_timing_identity(response, &w->first);
    append(response, ",\"last\":");
    write_timing_identity(response, &w->last);
    append(response, ",\"first_event\":");
    write_timing_identity(response, &w->first_anomaly.id);
    if (w->applied != 0u || w->receipt_errors != 0u) {
        append(response, ",\"last_checked\":");
        write_timing_identity(response, &w->last_checked);
        append(response, ",\"receipt_frame\":");
        write_timing_identity(response, &w->receipt_frame);
        UINT_FIELD(w, receipt_version);
        UINT_FIELD(w, receipt_target);
        BOOL_FIELD(w, receipt_coherent);
    }
}

static void write_timing_evidence(Response *response, const char *key, const TimingFrame *f)
{
    append(response, ",\"%s\":", key);
    if (f->events == 0u) {
        append(response, "null");
    } else {
        write_timing_frame(response, f);
    }
}

static const char *timing_dispatch(Response *response, const char *verb, const char *args)
{
    if (strcmp(verb, "timing-start") == 0) {
        uint32_t delay, duration, detail;
        if (!uint_arg(&args, &delay) || !uint_arg(&args, &duration) ||
            !uint_arg(&args, &detail) || *args || duration == 0u ||
            duration > UINT32_MAX / AX04B_FRAMES_PER_MS || detail > 1u) {
            return "BAD_REQUEST";
        }
        if (!motor_control_timing_start(delay, duration, detail != 0u)) {
            return "TRACE_BUSY";
        }
    } else if (strcmp(verb, "timing-stop") == 0) {
        if (*args) {
            return "BAD_REQUEST";
        }
        motor_control_timing_freeze();
    }
    uint32_t id, count;
    const bool active = motor_control_timing_info(&id, &count);
    append(response, ",\"capture_id\":%" PRIu32 ",\"count\":%" PRIu32 ",\"active\":%s",
        id, count, active ? "true" : "false");
    const TimingWindow *w = active ? NULL : motor_control_timing_summary();
    if (strcmp(verb, "timing-rate") == 0 || strcmp(verb, "timing-read") == 0) {
        uint32_t requested, index;
        if (!uint_arg(&args, &requested) || !uint_arg(&args, &index) || *args) {
            return "BAD_REQUEST";
        }
        if (w == NULL || requested != id) {
            return "TRACE_UNAVAILABLE";
        }
        if (strcmp(verb, "timing-rate") == 0) {
            if (index >= TIMING_RATES) {
                return "BAD_REQUEST";
            }
            append(response, ",\"rate\":%" PRIu32 ",\"metrics\":[", index);
            for (unsigned i = 0; i < TIMING_METRICS; ++i) {
                const TimingRange *r = &w->ranges[index][i];
                append(response, "%s{\"sum\":%" PRIu64, i ? "," : "", r->sum);
                UINT_FIELD(r, count);
                UINT_FIELD(r, min);
                UINT_FIELD(r, max);
                append(response, ",\"peak\":");
                write_timing_identity(response, &r->peak);
                append(response, "}");
            }
        } else {
            if (index > count) {
                return "TRACE_UNAVAILABLE";
            }
            append(response, ",\"index\":%" PRIu32 ",\"records\":[", index);
            const uint32_t end = count - index < TRACE_BATCH ? count : index + TRACE_BATCH;
            for (uint32_t i = index; i < end; ++i) {
                if (i != index) {
                    append(response, ",");
                }
                write_timing_frame(response, motor_control_timing_read(id, i));
            }
            append(response, "],\"next_index\":%" PRIu32, end);
            return NULL;
        }
        append(response, "]");
    } else if (strcmp(verb, "timing-evidence") == 0) {
        uint32_t requested;
        if (!uint_arg(&args, &requested) || *args) {
            return "BAD_REQUEST";
        }
        if (w == NULL || requested != id) {
            return "TRACE_UNAVAILABLE";
        }
        write_timing_evidence(response, "first_anomaly", &w->first_anomaly);
        write_timing_evidence(response, "anomaly_peak", &w->anomaly_peak);
        write_timing_evidence(response, "transition_peak", &w->transition_peak);
    } else if (strcmp(verb, "timing-status") == 0) {
        if (*args) {
            return "BAD_REQUEST";
        }
        if (w != NULL) {
            write_timing_summary(response, w);
        }
    } else if (strcmp(verb, "timing-start") != 0 && strcmp(verb, "timing-stop") != 0) {
        return "BAD_REQUEST";
    }
    return NULL;
}
#endif

#if defined(MOTOR_CONTROL_AN706) && (!defined(RO_NETWORK) || defined(E2_DUAL))
static bool i32_arg(const char **text, int32_t *value)
{
    char *end;
    errno = 0;
    const intmax_t word = strtoimax(*text, &end, 10);
    if (end == *text || errno != 0 || word < INT32_MIN || word > INT32_MAX ||
        (*end && !isspace((unsigned char)*end))) {
        return false;
    }
    *text = skip_space(end);
    *value = (int32_t)word;
    return true;
}

static void write_an706_receipt_tick(Response *response)
{
    append(response, ",\"receipt_tick\":%" PRIu64, ax05a_an706_receipt_tick());
}

static const char *an706_dispatch(Response *response, const char *verb, const char *args)
{
    uint32_t version, enable;
#ifdef E4_CONTROL
    if (strcmp(verb, "an706-bus") == 0) {
        int32_t bias, gain;
        if (!uint_arg(&args, &version) || !uint_arg(&args, &enable) ||
            !i32_arg(&args, &bias) || !i32_arg(&args, &gain) || *args) return "BAD_REQUEST";
        if ((enable & 16u) ? gain <= 0 : (gain || bias)) return "NOT_READY";
        Call call = {.op = E2_CONFIG, .arg = version, .value = enable, .revision = 16u};
        call.bias[4] = bias;
        call.gain[4] = gain;
        if (!send_call(call)) return "NOT_READY";
        append(response, ",\"submitted\":true,\"version\":%" PRIu32 ",\"mask\":%" PRIu32, version, enable);
    } else
#endif
    if (strcmp(verb, "an706-config") == 0) {
        int32_t bias[AN706_LANES], gain[AN706_LANES];
#ifdef MOTOR_CONTROL_AN706_NOMINAL
        const char source[] = "nominal ";
        const char *gain_source = "nominal";
#else
        const char source[] = "measured ";
        const char *gain_source = "operator_measured";
#endif
        if (!uint_arg(&args, &version) || !uint_arg(&args, &enable) ||
            strncmp(args, source, sizeof(source) - 1u) != 0) {
            return "BAD_REQUEST";
        }
        args = skip_space(args + sizeof(source) - 1u);
        for (unsigned i = 0u; i < AN706_LANES; ++i) {
            if (!i32_arg(&args, &bias[i]) || !i32_arg(&args, &gain[i])) {
                return "BAD_REQUEST";
            }
        }
#ifdef MOTOR_CONTROL_AN706_NOMINAL
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
        if ((enable & 7u) != 7u ||
            (!(enable & 8u) && (bias[3] || gain[3])) ||
            (!(enable & 16u) && (bias[4] || gain[4]))) {
#else
        if (enable != 7u || bias[3] != 0 || gain[3] != 0 || bias[4] != 0 || gain[4] != 0) {
#endif
            return "AN706_CONFIG_DENIED";
        }
#ifdef E4_CONTROL
        /* Full configuration starts a new calibration and always clears CH5. */
        if (enable & 16u) return "AN706_CONFIG_DENIED";
#endif
        for (unsigned i = 0u; i < 3u; ++i) {
#ifdef MBDL4_CONTROL
            const int signs[3] = MC_PHASE_SIGN;
            if (gain[i] != signs[i] * (int32_t)MC_I_Q24 ||
                ((enable & 8u) && gain[3] != (int32_t)MC_DC_Q24) ||
                ((enable & 16u) && gain[4] != (int32_t)MC_U_Q24)) {
#elif defined(MOTOR_CONTROL_AN706_UNIFIED)
            if (gain[i] != 58182 && gain[i] != -58182) {
#else
            if (gain[i] != 58182) {
#endif
                return "AN706_CONFIG_DENIED";
            }
        }
#endif
        if (*args || !ax05a_an706_configure(version, enable, bias, gain)) {
            return "AN706_CONFIG_DENIED";
        }
        append(response, ",\"submitted\":true,\"gain_source\":\"%s\",\"version\":%" PRIu32, gain_source, version);
    } else if (strcmp(verb, "an706-zero") == 0) {
        if (!uint_arg(&args, &version) || strcmp(args, "isolated zero-current") != 0) {
            return "ZERO_CONFIRMATION_REQUIRED";
        }
        if (!ax05a_an706_calibration(2u, version)) {
            return "AN706_CALIBRATION_DENIED";
        }
        append(response, ",\"submitted\":true,\"version\":%" PRIu32, version);
    } else if (strcmp(verb, "an706-abort") == 0 || strcmp(verb, "an706-clear") == 0) {
        if (*args || !ax05a_an706_calibration(strcmp(verb, "an706-abort") == 0 ? 4u : 8u, 0u)) {
            return "BAD_REQUEST";
        }
        append(response, ",\"submitted\":true");
    } else {
        return "BAD_REQUEST";
    }
    write_an706_receipt_tick(response);
    return NULL;
}
#endif

#if defined(RO_NETWORK) && !defined(E2_DUAL)
#include "link_ro.h"
static Snapshot view;

uint32_t mbdl4_position_flags(void) { return view.position; }
uint32_t mbdl4_status(void) { return view.drive; }

static const char *dispatch(Response *response, const char *verb, const char *args)
{
    if (!strcmp(verb, "command")) {
        uint32_t action;
        if (!uint_arg(&args, &action) || action != AX05A_STOP) return "READ_ONLY";
        uint32_t mode, revision;
        if (!uint_arg(&args, &mode) || !uint_arg(&args, &revision)) return "BAD_REQUEST";
        for (unsigned i = 0; i < 5; ++i) {
            char *end;
            double v = strtod(args, &end);
            if (end == args || !isfinite(v) || (*end && !isspace((unsigned char)*end)))
                return "BAD_REQUEST";
            args = skip_space(end);
        }
        if (*args) return "BAD_REQUEST";
        if (!ro_stop(&view)) return "STOP_UNCONFIRMED";
        append(response, ",\"decision\":0,\"firmware_request_id\":%" PRIu32
            ",\"accepted_revision\":0,\"receipt_tick\":%" PRIu64, view.ack, view.diag.rt_tick);
        write_status(response, &view.status);
        return NULL;
    }
    if (*args) return "READ_ONLY";
    bool version = !strcmp(verb, "version");
    bool valid = ro_read(&view, version);
    if (version) {
        append(response, ",\"transport_core\":\"A53_0\",\"control_core\":\"R5F_0\","
            "\"build_id\":\"" RO_BUILD "\",\"read_only\":true,\"data_valid\":%s",
            valid ? "true" : "false");
        if (!valid) return NULL;
        append(response, ",\"protocol\":%u,\"schema\":%u,\"application_id\":%" PRIu32
            ",\"hardware_profile\":%" PRIu32 ",\"pl_interface_id\":%" PRIu32
            ",\"dq_extension_id\":%" PRIu32 ",\"link_mbps\":%" PRIu32
            ",\"params\":\"%.64s\",\"pl_hash\":%" PRIu32 ",\"adc_schema\":%" PRIu32
            ",\"an706_nominal\":true,\"qep_feedback\":true,\"mbdl4_control\":true,\"external_outputs\":false",
            PROTOCOL_VERSION, view.sample.schema, view.app, view.profile, view.pl,
            view.sample.dq_extension_id, link_speed, view.params, view.hash, view.diag.diagnostic_schema);
    } else if (!valid) {
        return "R5_INVALID";
    } else if (!strcmp(verb, "sample")) {
        append(response, ",\"sample\":");
        write_sample(response, &view.sample);
    } else if (!strcmp(verb, "status")) {
        write_status(response, &view.status);
    } else if (!strcmp(verb, "diagnostics")) {
        write_diagnostics(response, &view.diag);
    } else {
        return "READ_ONLY";
    }
    append(response, ",\"boot\":%" PRIu32 ",\"net_boot\":%" PRIu32 ",\"r5_frame\":%" PRIu32,
        view.boot, view.peer, view.diag.irq_frames);
    return NULL;
}
#else
static const char *dispatch_control(Response *response, const char *verb, const char *args)
{
#ifdef MBDL4_CONTROL
    if (ax05a_control_status().armed) {
        if (!strcmp(verb, "trace-read")
#ifdef E4_CONTROL
            && !e4_ready_read(&view.e4, view.drive)
#endif
            ) return "STOP_FIRST";
        if (!strcmp(verb, "timing-read") || !strcmp(verb, "timing-rate") ||
            !strcmp(verb, "timing-evidence")) return "STOP_FIRST";
    }
#endif
#ifdef AX04B_TIMING
    if (strncmp(verb, "timing-", 7) == 0) {
        return timing_dispatch(response, verb, args);
    }
#endif
#if defined(AX04B_QEP_FEEDBACK) || defined(MOTOR_CONTROL_AN706_UNIFIED) || (defined(MOTOR_CONTROL_AN706) && !defined(MOTOR_CONTROL_AN706_NOMINAL))
    if (strcmp(verb, "qep-feedback") == 0) {
        if (strcmp(args, "enable") != 0) {
            return "BAD_REQUEST";
        }
        if (!motor_control_qep_feedback_enable()) {
            return "QEP_FEEDBACK_DENIED";
        }
        append(response, ",\"rt_ctrl_enable\":1");
#ifdef MOTOR_CONTROL_AN706
        write_an706_receipt_tick(response);
#endif
        return NULL;
    }
#endif
#ifdef MOTOR_CONTROL_AN706
    if (strncmp(verb, "an706-", 6) == 0) {
        return an706_dispatch(response, verb, args);
    }
#endif
    if (strcmp(verb, "calibration-gains") == 0) {
#ifdef AX04B_QEP_FEEDBACK
        return "REAL_INHIBITED";
#else
        if (!motor_control_stage_real_gains(args)) {
            return "BAD_GAINS";
        }
        append(response, ",\"staged\":true");
        return NULL;
#endif
    }
    if (strcmp(verb, "command") == 0) {
        Ax05aRequest request;
        if (!motor_control_parse_request(args, &request)) {
            return "BAD_REQUEST";
        }
#ifdef E4_CONTROL
        if ((request.action == AX05A_SPEED_CONFIG || request.action == AX05A_POSITION_CONFIG)
            && !e4_tuning_valid(&request)) return "OUT_OF_RANGE";
#endif
        const Ax05aReply reply = motor_control_submit(request);
        const Ax05aControlStatus status = ax05a_control_status();
        append(response, ",\"firmware_request_id\":%" PRIu32, reply.request_id);
        UINT_FIELD(&reply, decision);
        UINT_FIELD(&reply, accepted_revision);
        write_status(response, &status);
#ifdef MOTOR_CONTROL_AN706
        bool exit_receipt = request.action == AX05A_STOP;
#ifdef E4_CONTROL
        exit_receipt = exit_receipt || request.action == AX05A_END;
#endif
        if (exit_receipt && reply.decision == AX05A_ACCEPTED) {
            write_an706_receipt_tick(response);
        }
#endif
        return NULL;
    }
    if (strcmp(verb, "trace-start") == 0) {
        uint32_t groups;
        if (!uint_arg(&args, &groups) || !ax05a_trace_mask_valid(groups)) return "BAD_REQUEST";
#ifdef E4_CONTROL
        uint32_t saved = 0;
        if (*args && (!uint_arg(&args, &saved) || *args)) return "BAD_REQUEST";
        if (!e4_start_capture(groups, saved)) return "TRACE_BUSY";
#else
        if (*args) return "BAD_REQUEST";
        if (!ax05a_trace_start(groups)) return "TRACE_BUSY";
#endif
        const Ax05aTraceInfo info = ax05a_trace_info();
        write_trace_info(response, &info);
        return NULL;
    }
    if (strcmp(verb, "trace-read") == 0) {
        uint32_t id, index;
        if (!uint_arg(&args, &id) || !uint_arg(&args, &index) || *args) {
            return "BAD_REQUEST";
        }
        const Ax05aTraceInfo info = ax05a_trace_info();
        if (info.schema != AX05A_SCHEMA || info.active || id != info.capture_id || index > info.count) {
            return "TRACE_UNAVAILABLE";
        }
        append(response, ",\"capture_id\":%" PRIu32 ",\"index\":%" PRIu32 ",\"records\":[", id, index);
        unsigned count = 0;
        const unsigned batch = hardware_profile == AX04B_AN706 ? 1u : TRACE_BATCH;
        while (index < info.count && count < batch) {
            Ax05aSample sample;
            if (!ax05a_trace_read(id, index, &sample)) {
                return "TRACE_UNAVAILABLE";
            }
            if (count) {
                append(response, ",");
            }
            write_sample(response, &sample);
            ++count;
            ++index;
        }
        append(response, "],\"next_index\":%" PRIu32, index);
        return NULL;
    }
    if (*args) {
        return "BAD_REQUEST";
    }
    if (strcmp(verb, "version") == 0) {
        append(response, ",\"protocol\":%u,\"schema\":%u,\"application_id\":%" PRIu32
            ",\"hardware_profile\":%" PRIu32 ",\"pl_interface_id\":%" PRIu32
            ",\"dq_extension_id\":%" PRIu32 ",\"link_mbps\":%" PRIu32,
            PROTOCOL_VERSION, AX05A_SCHEMA, app_id, hardware_profile, AX04B_INTERFACE_ID,
            AX05A_DQ_IDENT, link_speed);
#ifdef AX04B_QEP_FEEDBACK
        append(response, ",\"qep_feedback\":true");
#endif
#ifdef MBDL4_CONTROL
        append(response, ",\"params\":\"%s\",\"pl_hash\":%u", MC_FINGERPRINT, MC_PL_HASH);
#ifdef E3_PROFILE
        append(response, ",\"mbdl4_control\":false,\"external_outputs\":true,\"single_action\":\"" E3_ACTION "\"");
#else
        append(response, ",\"mbdl4_control\":true,\"external_outputs\":true");
#ifdef E4_CONTROL
        append(response, ",\"firmware_commit\":\"" E4_COMMIT "\",\"a53_commit\":\"" E4_COMMIT
            "\",\"r5_commit\":\"%s\",\"u_q24\":%u,\"e4_abi\":%u", view.r5_commit, MC_U_Q24, RO_ABI);
        append(response, ",\"e4_schema\":10,\"trip_ready\":%s,\"trip_q24\":%u,"
            "\"protection_source\":\"" MC_PROTECTION_SOURCE "\","
            "\"protection_record\":\"" MC_PROTECTION_RECORD "\"",
            MC_TRIP_READY ? "true" : "false", MC_TRIP_Q24);
        number(response, "i_trip", MC_I_TRIP);
        number(response, "v_trip", MC_V_TRIP);
        number(response, "v_margin", MC_V_MARGIN);
        number(response, "v_max", MC_V_MAX);
#endif
#endif
#elif defined(T11_PREVIEW)
        append(response, ",\"t11_preview\":true,\"external_outputs\":false");
#endif
#ifdef MOTOR_CONTROL_AN706_UNIFIED
        append(response, ",\"adc_schema\":%u,\"an706_nominal\":true,\"qep_feedback\":true", AN706_DIAG_SCHEMA);
#elif defined(MOTOR_CONTROL_AN706_NOMINAL)
        append(response, ",\"adc_schema\":%u,\"an706_nominal\":true,\"qep_feedback\":false", AN706_DIAG_SCHEMA);
#elif defined(MOTOR_CONTROL_AN706)
        append(response, ",\"adc_schema\":%u,\"qep_feedback\":true", AN706_DIAG_SCHEMA);
#endif
#ifdef AX04B_TIMING
        append(response, ",\"timing_schema\":%u", AX04B_TIMING_SCHEMA);
#endif
#ifdef MBDL4_CONTROL
    } else if (strcmp(verb, "drive-heartbeat") == 0) {
        if (*args) return "BAD_REQUEST";
#ifdef E2_DUAL
        if (!heartbeat_required(&view) || !send_call((Call){.op = E2_HEARTBEAT})) return "NOT_ARMED";
#else
        t11_status_received();
#endif
        const Ax05aControlStatus state = ax05a_control_status();
        write_status(response, &state);
#endif
    } else if (strcmp(verb, "status") == 0) {
#ifdef T11_PREVIEW
        if (*args) return "BAD_REQUEST";
        t11_status_received();
#endif
        const Ax05aControlStatus status = ax05a_control_status();
        write_status(response, &status);
    } else if (strcmp(verb, "sample") == 0) {
        Ax05aSample sample;
        if (!ax05a_read_sample(&sample)) {
            return "NO_SAMPLE";
        }
        append(response, ",\"sample\":");
#if defined(E4_CONTROL) && defined(RO_NETWORK)
        write_sample(response, &view.sample);
#else
        write_sample(response, &sample);
#endif
#if defined(E4_CONTROL) && defined(RO_NETWORK)
    } else if (!strcmp(verb, "fault-sample")) {
        if (*args || !view.e4.first_reason || !send_call((Call){.op = E4_FAULT_READ, .arg = view.e4.first_sample}))
            return "FAULT_UNAVAILABLE";
        append(response, ",\"sample\":");
        write_sample(response, &view.result.record);
#endif
    } else if (strcmp(verb, "diagnostics") == 0) {
        Ax05aDiagnostics diag;
        if (!ax05a_read_diagnostics(&diag)) {
            return "NO_DIAGNOSTICS";
        }
        write_diagnostics(response, &diag);
#if defined(RO_NETWORK) && defined(E4_CONTROL)
        write_link(response, "a53_link", &eth_link);
        write_link(response, "a53_previous_link", &eth_previous);
#endif
    } else if (strcmp(verb, "trace-status") == 0 || strcmp(verb, "trace-stop") == 0) {
        if (strcmp(verb, "trace-stop") == 0) {
            ax05a_trace_stop();
        }
        const Ax05aTraceInfo info = ax05a_trace_info();
        write_trace_info(response, &info);
    } else {
        return "BAD_REQUEST";
    }
    return NULL;
}

#ifdef E2_DUAL
#ifdef E3_PROFILE
static uint32_t e3_action(const char *verb)
{
#if E3_PROFILE == 3
    if (!strcmp(verb, "e3-relcon")) return E3_REL;
    if (!strcmp(verb, "e3-encon")) return E3_EN;
    if (!strcmp(verb, "e3-f-reset")) return E3_RESET;
#else
    if (!strcmp(verb, E3_ACTION)) return E3_PROFILE;
#endif
    return 0;
}
#endif

static bool is_stop(const char *verb, const char *args)
{
#ifdef E3_PROFILE
    if (!strcmp(verb, "e3-revoke") && !*args) return true;
#endif
    Ax05aRequest r;
    return !strcmp(verb, "command") && motor_control_parse_request(args, &r) &&
           r.action == AX05A_STOP;
}

bool e2_stop_line(const uint8_t *bytes, size_t length)
{
    if (length >= LINE_SIZE || memchr(bytes, 0, length)) return false;
    char line[LINE_SIZE];
    memcpy(line, bytes, length);
    line[length] = 0;
    const char *p = line;
    uint32_t id;
    if (!uint_arg(&p, &id) || !id) return false;
#ifdef E3_PROFILE
    if (!strncmp(p, "e3-revoke", 9) && !*skip_space(p + 9)) return true;
#endif
    return !strncmp(p, "command", 7) &&
           isspace((unsigned char)p[7]) && is_stop("command", p + 7);
}

static const char *dispatch(Response *response, const char *verb, const char *args)
{
    const bool version = !strcmp(verb, "version") && !*args;
    const bool stop = is_stop(verb, args);
#ifdef E3_PROFILE
    // Only the immediately preceding sample on this TCP session can be
    // offered once. Polls, retries, STOP and a new handshake consume it.
    static Call issued;
    const Call previous = issued;
    issued = (Call){0};
#endif
    transport_error = NULL;
    if (!e2_ordered(pc_id) && !stop) return "STALE_REQUEST";
    if (!stop) {
        bool valid = ro_read(&view, version);
#ifdef E4_CONTROL
        if (r5_build_error) {
            mbdl4_disconnected();
            return r5_build_error;
        }
#endif
#ifdef E3_PROFILE
        const uint32_t expected_app = E3_APP_ID;
#elif defined(E4_CONTROL)
        const uint32_t expected_app = E4_APP_ID;
#else
        const uint32_t expected_app = 0x4158520dU;
#endif
        if (valid && (view.app != expected_app || view.profile != AX04B_AN706 ||
            view.pl != AX04B_INTERFACE_ID || view.hash != MC_PL_HASH ||
            memcmp(view.params, MC_FINGERPRINT, sizeof(view.params)) ||
            view.sample.schema != AX05A_SCHEMA || view.sample.dq_extension_id != AX05A_DQ_IDENT ||
            view.diag.diagnostic_schema != AN706_DIAG_SCHEMA)) {
            mbdl4_disconnected();
            return "R5_IDENTITY";
        }
        if (version) {
            append(response, ",\"transport_core\":\"A53_0\",\"control_core\":\"R5F_0\","
                "\"build_id\":\"" RO_BUILD "\",\"read_only\":false,\"data_valid\":%s",
                valid ? "true" : "false");
            if (!valid) return NULL;
            app_id = view.app;
            hardware_profile = view.profile;
        } else if (!valid) {
            mbdl4_disconnected();
            return "R5_INVALID";
        }
    }
#ifdef E3_PROFILE
    const char *error = NULL;
    if (stop) {
        // Both manual cancellation and STOP use the priority cancellation slot.
        error = dispatch_control(response, "command", "4 0 0 0 0 0 0 0");
    } else if (!strcmp(verb, "e3-open") || e3_action(verb)) {
        Call call = {.op = !strcmp(verb, "e3-open") ? E3_OPEN : E3_ONCE,
                     .arg = e3_action(verb), .revision = previous.revision};
        if (!uint_arg(&args, &call.ticket.boot) || !uint_arg(&args, &call.ticket.peer) ||
            !uint_arg(&args, &call.ticket.stop) || !uint_arg(&args, &call.ticket.sample) ||
            !uint_arg(&args, &call.ticket.lo) || !uint_arg(&args, &call.ticket.hi))
            return "BAD_REQUEST";
        if (call.arg == E3_RESET) {
            if (strcmp(args, "CAUSE_CLEARED")) return "E3_CONFIRM";
            call.value = 1;
        } else if (*args) return "BAD_REQUEST";
        if (!previous.pc || memcmp(&previous.ticket, &call.ticket, sizeof(call.ticket)) ||
            (call.op == E3_ONCE && previous.op != E3_ONCE)) return "E3_TICKET";
        if (!send_call(call)) return transport_error ? transport_error : "E3_REJECTED";
        append(response, ",\"action_mask\":%" PRIu32, call.arg);
        append(response, ",\"decision\":%" PRIu32 ",\"receipt_tick\":%" PRIu64
            ",\"input_fault\":%" PRIu32 ",\"before\":%" PRIu32,
            view.result.decision, view.result.tick, view.result.revision, view.result.firmware_id);
    } else if (version || !strcmp(verb, "status") || !strcmp(verb, "sample") ||
               !strcmp(verb, "diagnostics") || !strncmp(verb, "trace-", 6)) {
        error = dispatch_control(response, verb, args);
        if (!error && !strcmp(verb, "sample")) {
            append(response, ",\"irq_sample\":%" PRIu32 ",\"irq_tick\":%" PRIu64
                ",\"irq_fault\":%" PRIu32 ",\"irq_buffer\":%" PRIu32,
                view.diag.rt_sample_id, view.diag.rt_tick, view.diag.rt_fault, view.diag.rt_ctrl_enable);
            issued = (Call){.pc = pc_id, .revision = view.sample.an706.fault,
                .op = (view.drive & 32u) ? E3_ONCE : E3_OPEN,
                .ticket = {view.boot, view.peer, view.ack, view.sample.sample_id,
                    (uint32_t)view.sample.tick, (uint32_t)(view.sample.tick >> 32)}};
        }
    } else return "E3_INHIBITED";
    append(response, ",\"e3_status\":%" PRIu32 ",\"e3_reason\":%" PRIu32
        ",\"stop_epoch\":%" PRIu32, view.drive & 255u, view.drive >> 8, view.ack);
#else
    const char *error = dispatch_control(response, verb, args);
#endif
    if (transport_error) return transport_error;
    if (error) return error;
    append(response, ",\"boot\":%" PRIu32 ",\"net_boot\":%" PRIu32 ",\"r5_frame\":%" PRIu32,
           view.boot, view.peer, view.diag.irq_frames);
#ifdef E4_CONTROL
    const E4Status *e = &view.e4;
#ifdef RO_NETWORK
    if (version) append(response, ",\"tcp_session\":%" PRIu32, eth_link.session);
#endif
    append(response, ",\"e4\":{\"drive_status\":%" PRIu32, view.drive);
    UINT_FIELD(e, state);
    UINT_FIELD(e, step);
    UINT_FIELD(e, target);
    UINT_FIELD(e, wait);
    UINT_FIELD(e, flags);
    UINT_FIELD(e, healthy);
    append(response, ",\"stable\":0");
    UINT_FIELD(e, settled);
    UINT_FIELD(e, heartbeat);
    UINT_FIELD(e, cal_version);
    UINT_FIELD(e, bus_version);
    append(response, ",\"bus_gain_q24\":%" PRId32, e->bus_gain_q24);
    UINT_FIELD(e, bus_pending);
    UINT_FIELD(e, bus_sample);
    if (!strcmp(verb, "sample") && (view.sample.groups & AX05A_PS))
        BOOL_FIELD(&view.sample.ps, sample_bus_valid);
    UINT_FIELD(e, first_state);
    UINT_FIELD(e, first_reason);
    UINT_FIELD(e, first_sample);
    UINT_FIELD(e, reset_fault);
    UINT_FIELD(e, reset_epoch);
    UINT_FIELD(e, align_frames);
    UINT_FIELD(e, angle_switched);
    UINT_FIELD(e, exit_mode);
    UINT_FIELD(e, break_mask);
    UINT_FIELD(e, break_sample);
    UINT_FIELD(e, alignment_exit_ok);
    REAL_FIELD(e, v_limit);
    UINT_FIELD(e, v_transition);
    UINT_FIELD(e, exit_sample);
    UINT_FIELD(e, pwm_off_sample);
    UINT_FIELD(e, en_off_sample);
    UINT_FIELD(e, relay_off_sample);
    /* Renewals carry a fresh control snapshot. Keep latched faults complete.
     * Samples, commands and explicit status still include the full evidence. */
    const bool brief = !strcmp(verb, "drive-heartbeat") && !e->first_reason;
    if (brief && !e->ptp.phase)
        append(response, ",\"ptp\":{\"phase\":0}");
    else
        write_task(response, e);
    if (!brief) write_evidence(response, e);
    if (strcmp(verb, "drive-heartbeat") && (e->align_frames || e->probe.error)) {
        const E4Probe *p = &e->probe;
        append(response, ",\"probe\":{\"seen\":%u,\"error\":%u,\"low\":%" PRId32
            ",\"high\":%" PRId32 ",\"path\":%" PRId32, (unsigned)p->seen, (unsigned)p->error,
            p->low, p->high, p->path);
        REAL_FIELD(p, theta);
        REAL_FIELD(p, bias);
        append(response, ",\"windows\":[");
        for (unsigned i=0; i<6; ++i)
            append(response, "%s[%" PRId32 ",%" PRId32 ",%" PRIu32 ",%" PRIu32 "]",
                i ? "," : "", p->count[i], p->response[i], p->sample[i], p->version[i]);
        append(response, "]}");
    }
    append(response, "}");
#endif
    if (view.result.pc == pc_id)
        append(response, ",\"ipc_request_id\":%" PRIu32, view.result.serial);
    return NULL;
}
#else
#define dispatch dispatch_control
#endif
#endif
size_t motor_control_reply(char *out, size_t capacity, const uint8_t *bytes, size_t length)
{
    uint32_t id = 0;
    const char *error = "BAD_REQUEST";
    Response reply = {out, capacity, 0};
    if (length < LINE_SIZE && memchr(bytes, '\0', length) == NULL) {
        char line[LINE_SIZE];
        memcpy(line, bytes, length);
        line[length] = '\0';
        const char *text = line;
        if (uint_arg(&text, &id) && id && *text) {
            char *verb = line + (text - line);
            char *end = verb;
            while (*end && !isspace((unsigned char)*end)) {
                ++end;
            }
            const char *args = skip_space(end);
            *end = '\0';
            append(&reply, "{\"id\":%" PRIu32, id);
#ifdef E2_DUAL
            pc_id = id;
#if defined(RO_NETWORK) && defined(E4_CONTROL)
            eth_link.received_id = id;
#endif
#endif
            error = dispatch(&reply, verb, args);
        }
    }
    if (error) {
        reply.used = 0;
        append(&reply, "{\"id\":%" PRIu32 ",\"error\":\"%s\"", id, error);
    }
    append(&reply, "}\n");
#if defined(RO_NETWORK) && defined(E4_CONTROL)
    if (id && reply.used < capacity) eth_link.completed_id = id;
#endif
    return reply.used < capacity ? reply.used : 0;
}

void motor_control_net_identity(uint32_t application, uint32_t profile, uint32_t link_mbps)
{
    app_id = application;
    hardware_profile = profile;
    link_speed = link_mbps;
}

void motor_control_record_poll(uint32_t now_ms)
{
#ifdef RO_NETWORK
    (void)now_ms;
#else
    static uint32_t previous;
    if (now_ms - previous >= TRACE_INTERVAL_MS) {
        previous = now_ms;
        (void)ax05a_trace_poll();
    }
#endif
}
