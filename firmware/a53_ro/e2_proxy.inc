/* Bind the existing line dispatcher to A53 snapshots and synchronous calls.
 * One TCP owner, one outstanding request. Never retry a timed-out mutation. */
#include "link_ro.h"
#define motor_control_parse_request e2_parse
#include "ax05a_parse.h"
static Snapshot view;
static uint32_t pc_id;
static const char *transport_error;
extern void mbdl4_disconnected(void);

static bool send_call(Call call)
{
    call.pc = pc_id;
    if (!e2_exchange(&view, call)) {
#if defined(RO_NETWORK) && defined(E4_CONTROL)
        eth_link.ipc_error_id = pc_id;
#endif
        transport_error = call.op == E2_COMMAND && call.arg == AX05A_STOP ?
            "STOP_UNCONFIRMED" : "R5_INVALID";
        return false;
    }
    return view.result.ok;
}

static Ax05aReply remote_submit(Ax05aRequest r)
{
    if (!send_call((Call){
        .op = E2_COMMAND, .arg = r.action, .value = r.mode, .revision = r.selected_revision,
        .position = r.position_mm, .speed = r.speed_mm_s, .id = r.id_a, .iq = r.iq_a,
#ifdef E4_CONTROL
        .plan = r.plan,
#endif
        .phase = r.fine_phase_rad
    })) {
        if (!transport_error) transport_error = "R5_INVALID";
        return (Ax05aReply){.decision = AX05A_BAD_REQUEST};
    }
    return (Ax05aReply){view.result.firmware_id, view.result.revision, view.result.decision};
}

static bool remote_configure(uint32_t version, uint32_t enable, const int32_t *bias, const int32_t *gain)
{
    Call call = {.op = E2_CONFIG, .arg = version, .value = enable};
    memcpy(call.bias, bias, sizeof(call.bias));
    memcpy(call.gain, gain, sizeof(call.gain));
    return send_call(call);
}

static bool remote_read(uint32_t id, uint32_t index, Ax05aSample *sample)
{
    if (!send_call((Call){.op = E2_TRACE_READ, .arg = id, .value = index})) return false;
    *sample = view.result.record;
    return true;
}

#define mbdl4_position_flags() view.position
#define mbdl4_status() view.drive
#define ax05a_control_status() view.status
#define motor_control_submit remote_submit
#define motor_control_qep_feedback_enable() send_call((Call){.op = E2_QEP})
#define ax05a_an706_configure remote_configure
#define ax05a_an706_calibration(operation, version) \
    send_call((Call){.op = E2_CAL, .arg = (operation), .value = (version)})
#define ax05a_an706_receipt_tick() view.result.tick
#ifdef E4_CONTROL
#define e4_start_capture(groups, saved) send_call((Call){.op = E2_TRACE_START, .arg = (groups), .value = (saved)})
#endif
#define ax05a_trace_start(groups) send_call((Call){.op = E2_TRACE_START, .arg = (groups)})
#define ax05a_trace_stop() send_call((Call){.op = E2_TRACE_STOP})
#define ax05a_trace_info() view.result.capture
#define ax05a_trace_read remote_read
#define ax05a_read_sample(dest) ((*(dest) = view.sample), true)
#define ax05a_read_diagnostics(dest) ((*(dest) = view.diag), true)
#define motor_control_stage_real_gains(line) false
