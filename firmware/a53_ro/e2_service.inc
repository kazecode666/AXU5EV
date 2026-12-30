/* R5 foreground only. The IRQ retains all deadlines and host timeout logic. */
extern Ax05aReply motor_control_submit(Ax05aRequest request);
extern bool motor_control_qep_feedback_enable(void);

static void execute(Snapshot *s, const Call *c, uint32_t frame, bool stop)
{
    Result *out = &s->result;
    out->serial = c->serial;
    out->pc = c->pc;
    out->ok = out->firmware_id = out->revision = 0;
    out->decision = AX05A_BAD_REQUEST;
    /* Do not execute a delayed request after a foreground stall. */
    if (!stop && (frame - c->frame >= 500U || !s->ready)) return;
#ifdef E3_PROFILE
    if (c->op == E3_OPEN || c->op == E3_ONCE) {
        extern uint32_t e3_request(const Call *, Result *);
        out->ok = 1;  // A decision is available, including an interlock refusal.
        out->tick = s->sample.tick;
        out->revision = s->sample.ps.fault & 15u;
        out->firmware_id = s->drive;
        if (c->ticket.boot != s->boot || c->ticket.peer != s->peer || c->ticket.stop != s->ack)
            out->decision = E3_SESSION;
        // Separate snapshot reads can straddle one IRQ. Require coherent
        // time and identity progression and no change of fault state.
        else if (c->op == E3_ONCE &&
                 !((s->diag.rt_tick == s->sample.tick && s->diag.rt_sample_id == s->sample.sample_id) ||
                   (s->diag.rt_tick - s->sample.tick == AX04B_TICK_STEP &&
                    s->diag.rt_sample_id - s->sample.sample_id == AX04B_ID_STEP)))
            out->decision = E3_STALE;
        else if (c->op == E3_ONCE && ((s->sample.groups & 3u) != 3u ||
                 s->diag.rt_ctrl_enable != 1u || s->diag.rt_fault != s->sample.an706.fault ||
                 !s->sample.an706.present || !s->sample.an706.qep_buffer_requested ||
                 s->sample.an706.fault != (s->sample.ps.fault & 15u)))
            out->decision = E3_INVALID;
        else if (c->op == E3_ONCE && c->arg == E3_RESET) {
            // The human confirmation is specific to this fault snapshot.
            // A low latched input blocks both power commands, not a reset.
            if (E3_PROFILE != 3 || c->value != 1u || c->revision != s->sample.an706.fault)
                out->decision = E3_INVALID;
            else out->decision = e3_request(c, out);
        }
        else if (c->op == E3_ONCE && s->sample.an706.fault != 8u) {
            const uint32_t fault = s->sample.an706.fault;
            out->decision = !(fault & 8u) ? E3_INVALID :
                (fault & 3u) ? E3_ERRI + (fault & 3u) - 1u : E3_AGGREGATE;
        } else out->decision = e3_request(c, out);
        return;
    }
    if (!stop && c->op != E2_TRACE_START && c->op != E2_TRACE_STOP &&
        c->op != E2_TRACE_READ) return;
#endif
#ifdef E4_CONTROL
    // Reject mutations throughout relay hold and stopping even if a caller
    // bypasses the Studio controls. Recovery uses explicit controller actions.
    if (ax05a_control_status().armed &&
        (c->op == E2_QEP || c->op == E2_CONFIG || c->op == E2_CAL)) return;
#endif
    switch (c->op) {
    case E2_COMMAND: {
        if (c->arg > AX05A_LAST_ACTION || c->value > AX05A_LAST_MODE ||
            stop != (c->arg == AX05A_STOP)) break;
        Ax05aReply reply = motor_control_submit((Ax05aRequest){
            .schema = AX05A_SCHEMA, .action = (Ax05aAction)c->arg,
            .mode = (Ax05aMode)c->value, .selected_revision = c->revision,
            .position_mm = c->position, .speed_mm_s = c->speed,
#ifdef E4_CONTROL
            .plan = c->plan,
#endif
            .id_a = c->id, .iq_a = c->iq, .fine_phase_rad = c->phase
        });
        out->firmware_id = reply.request_id;
        out->decision = reply.decision;
        out->revision = reply.accepted_revision;
        out->ok = 1;
        break;
    }
    case E2_HEARTBEAT:
        if (ax05a_control_status().armed
#ifdef E4_CONTROL
            || e4_relay_requested()
#endif
        ) {
            t11_status_received();
            out->ok = 1;
        }
        break;
    case E2_QEP:
        out->ok = motor_control_qep_feedback_enable();
        break;
    case E2_CONFIG:
#ifdef E4_CONTROL
        if (c->revision == 16u) {
            out->ok = ax05a_an706_bus(c->arg, c->value, c->bias[4], c->gain[4]);
            break;
        }
        if (c->revision) break;
#endif
        out->ok = ax05a_an706_configure(c->arg, c->value, c->bias, c->gain);
        break;
    case E2_CAL:
        out->ok = ax05a_an706_calibration(c->arg, c->value);
        break;
#ifdef E4_CONTROL
    case E4_FAULT_READ:
        out->ok = e4_fault_read(c->arg, &out->record);
        break;
#endif
    case E2_TRACE_START:
#ifdef E4_CONTROL
        out->ok = e4_start_capture(c->arg, c->value);
#else
        out->ok = ax05a_trace_start(c->arg);
#endif
        break;
    case E2_TRACE_STOP:
        ax05a_trace_stop();
        out->ok = 1;
        break;
    case E2_TRACE_READ:
#ifndef E4_CONTROL
        if (ax05a_control_status().armed) break;
#endif
        /* E4 checks live ARM, stage and capture ownership on R5 itself. */
        out->ok = ax05a_trace_read(c->arg, c->value, &out->record);
        break;
    }
    out->tick = ax05a_an706_receipt_tick();
}

static bool service_request(Snapshot *s, const Request *r, uint32_t frame)
{
    if (r->peer != s->boot) return false;
    if (s->peer != r->boot) {
        mbdl4_disconnected();
        s->peer = r->boot;
        s->ack = 0;
        s->result = (Result){0};
        /* The first exchange establishes ownership, never inherits a command. */
        if (!r->stop) {
            s->result.serial = r->call.serial;
            return true;
        }
    }
    const Call *c = &r->call;
    if (r->stop != s->ack) {
        if (!r->stop) return false;
        if (c->op == E2_COMMAND && c->arg == AX05A_STOP)
            execute(s, c, frame, true);
        else {
            mbdl4_disconnected();
            s->result = (Result){.serial = c->serial};
        }
        s->ack = r->stop;
        return true;
    }
    if (!c->op || !c->serial || c->serial == s->result.serial ||
        c->serial - s->result.serial >= 0x80000000U) return false;
    execute(s, c, frame, false);
    return true;
}
