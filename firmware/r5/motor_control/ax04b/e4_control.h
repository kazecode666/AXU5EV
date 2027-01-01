/* E4 supervisor, included once by ax04b_main.c. No feedback, PI or trajectory
 * calculations are substituted here. A foreground request is a single
 * transaction under irq_lock. All phase progression belongs to the PL IRQ. */
_Static_assert(AX04B_APPLICATION_ID == E4_APP_ID, "E4 BSP mismatch");
_Static_assert(MC_SETTLE_N > 1 && MC_EXIT_N > MC_SETTLE_N && MC_HEARTBEAT_N > 0,
               "Invalid E4 time budgets");
/* Match adc_observer_0.CAL_WINDOW_FRAMES in the paired XSA. */
enum { E4_ZERO_SAMPLES = 1024, E4_CAL_WINDOW = 2048, E4_FEEDBACK_LIMIT = 5000 };
_Static_assert(MC_TRIP_READY && MC_TRIP_Q24 > 21810381u, "Missing E4 PL trip");
_Static_assert(MC_U_Q24 > 0 && MC_U_Q24 <= INT32_MAX, "Invalid CH5 slope");
enum { E4_IDLE, E4_DECEL, E4_UNLOAD, E4_PWM_OFF, E4_EN_OFF, E4_RELAY_OFF };
enum {
    E4_HEALTHY = 1, E4_CALIBRATED = 2, E4_REFERENCED = 4, E4_BUS_VALID = 8,
    E4_PRECHARGED = 32, E4_CONTACT = 64, E4_ALIGNED = 128,
    E4_RESET_LOW = 256, E4_RESET_SPENT = 512, E4_LATCHED = 1024, E4_HOLD = 2048,
    E4_LAMP = 8192, E4_REOPEN = 16384, E4_PRECHARGE_REMINDER = 65536,
    E4_SERVO = 1u << 17, E4_PWM_ONLY = 1u << 18, E4_HALTING = 1u << 19,
    E4_TAKEN_OVER = 1u << 20,
    E4_RESET_ACCEPTED = 4096  /* PL toggle, independent of subsequent recovery */
};

static E4Status e4 = {.v_limit = MC_V_LIMIT};
/* Kept across STOP/reconnect. Never reuse an old confirmation on a new low. */
static uint32_t reset_counter;
static bool same_power;  /* history only, never inherits lamp/config or a reset ticket */
static struct {
    uint32_t id, fault, phase, sample_flags, config, expected_enable;
    uint32_t peak, low_count, precharge_age, cal_age, previous_state;
    uint32_t sent, adopted, version;
    uint32_t sent_revision, adopted_revision, sent_mode, adopted_mode;
    uint64_t adopted_tick, sample_tick;
    uint32_t position_id_q24;
    uint32_t ptp_revision, dwell_frames;
    double position_id_a;
    bool sent_fixed, adopted_fixed;
    uint32_t alignment_start_id;
    uint8_t stage_readback, first_pl_reason;
    uint32_t feedback_age, detail, cal_version, bus_version;
    int32_t sum_q24;
    bool expect, calibration_seen, first_pwm, speed_valid, feedback_seen, recovered;
    int32_t bus_bias, bus_gain, phase_bias[3];
    uint32_t bus_age;
    bool phase_saved, config_pending, expected_tag, speed_reset_pending;
    double speed, speed_ref;
} drive;

/* Bit 3 is the PWM output readback, including the 55 -> 63 transition.
 * e4_adoption sets RUN before measurement so its speed trip applies at P0. */
static double speed_trip_limit(void)
{
    return (drive.stage_readback & 8u) && e4.state != E4_ALIGNMENT ? MC_V_TRIP : 0.0;
}

static bool ptp_active(void)
{
    return e4.ptp.phase == PTP_MOVING || e4.ptp.phase == PTP_DWELL;
}

static void cancel_ptp(void)
{
    if (ptp_active()) {
        e4.ptp.phase = PTP_CANCELLED;
        e4.ptp.dwell_left_ms = 0;
    }
}

static void e4_flag(uint32_t bit, bool on)
{
    if (on) e4.flags |= bit;
    else e4.flags &= ~bit;
}

static int32_t um_s(double speed)
{
    if (!isfinite(speed) || fabs(speed) > 2147483.0) return INT32_MIN;
    return (int32_t)(speed * 1000.0 + (speed < 0.0 ? -0.5 : 0.5));
}

/* first_detail wire values. Keep in sync with diagnostic_values.py. */
enum {
    E4_CONFIG_TIMEOUT = 1, E4_CONFIG_REJECT, E4_CAL_TIMEOUT, E4_CAL_REJECT,
    E4_COUNT, E4_PHASE_VERSION, E4_BUS_VERSION, E4_MASK, E4_PHASE_FLAGS,
    E4_PEAK_INVALID, E4_SUM_LIMIT, E4_GAIN_MISMATCH
};

static StopReason e4_issue(StopReason reason, uint32_t detail)
{
    drive.detail = detail;
    return reason;
}

/* The operator confirms precharge by requesting RELCON for this calibration.
 * PL permission, relay request and logical output remain distinct readbacks. */
static bool ch5_matches(uint32_t word, uint32_t control)
{
    const bool close = (control & E4_CH5_REQUEST) != 0;
    const uint32_t expected = control | (close ? E4_CH5_PERMIT | E4_CH5_LOGIC : 0u);
    return word == expected && (mbdl4_status() & 0x5fu) == (uint32_t)close;
}

static bool ch5_write(uint32_t control)
{
    write_rt(E4_CH5_CONTROL, control);
    completion_barrier();
    return ch5_matches(read_rt(E4_CH5_CONTROL), control);
}

bool e4_relay_requested(void)
{
    return (e4.flags & E4_CH5_MODE) && e4.target == 1u;
}

void e4_status(E4Status *s)
{
    const uint32_t lock = irq_lock();
    *s = e4;
    if (referenced) s->flags |= E4_REFERENCED;
    if (aligned) s->flags |= E4_ALIGNED;
    if (mbdl4_status() & 64u) s->flags |= E4_RESET_LOW;
    s->heartbeat = host_required() ? host_frames : 0;
    irq_unlock(lock);
}

static void e4_cancel_motion(void)
{
    cancel_ptp();
    if (move_pending_revision != 0) {
        host_receipt_revision = move_pending_revision;
        host_receipt_status = 7;  /* cancelled, not adopted */
        move_pending_revision = 0;
    }
}

static void e4_forget_selection(void)
{
    e4_cancel_motion();
    selected = (Ax04bCommand){0};
    confirmed_revision = 0;
    have_selection = selection_confirmed = false;
}

static void interrupt_loops(StopReason reason);

/* Invoke after the urgent PL STOP write. A later STOP/disconnect keeps
 * this record. The PL preserves its pre-ARM-loss cause across that write. */
static void e4_revoke(StopReason reason)
{
    const bool coherent = reason != AX04B_STOP_SNAPSHOT;
    const uint32_t pl_reason = safety.armed ? read_rt(E4_TRIP_REASON) : 0;
    if (pl_reason == 1) reason = AX04B_STOP_PHASE_CURRENT;
    else if (pl_reason == 2) reason = AX04B_STOP_MEASUREMENT;
    interrupt_loops(reason);
    if (reason != AX04B_STOP_REQUEST && !e4.first_reason) {
        e4.first_reason = reason;
        e4.first_sample = pl_reason ? read_rt(E4_TRIP_ID) : drive.id;
        e4.first_peak_q24 = pl_reason ? read_rt(E4_TRIP_PEAK) : drive.peak;
        /* Before CLEAR, PL may still hold a trip from an earlier session.
         * Only supplement an independent R5F overcurrent verdict when the
         * latched cause, sample and 27-bit peak all match this IRQ. */
        drive.first_pl_reason = pl_reason;
        if (!safety.armed && reason == AX04B_STOP_PHASE_CURRENT &&
            read_rt(E4_TRIP_REASON) == 1u && read_rt(E4_TRIP_ID) == drive.id &&
            read_rt(E4_TRIP_PEAK) == drive.peak)
            drive.first_pl_reason = 1u;
        if (drive.first_pl_reason == 1u) {
            /* Read the independent PL latch only after STOP. A missing
             * phase must not be reconstructed from a later live sample. */
            e4.first_phase = read_rt(E4_TRIP_PHASE) & 3u;
            if (e4.first_phase) {
                e4.first_signed_q24 = (int32_t)read_rt(E4_TRIP_SIGNED);
                e4.first_peak_q24 = e4.first_signed_q24 < 0 ?
                    0u - (uint32_t)e4.first_signed_q24 : (uint32_t)e4.first_signed_q24;
            }
        }
        e4.first_fault = drive.fault;
        const bool same = coherent && drive.id == e4.first_sample;
        e4.first_state = e4.state;
        e4.first_flags = e4.flags;
        e4.first_detail = pl_reason ? 0 : drive.detail;
        e4.first_sample_flags = same ? drive.sample_flags : 0;
        e4.first_expected_enable = drive.expected_enable;
        e4.first_cal_version = same ? drive.cal_version : 0;
        e4.first_bus_version = same ? drive.bus_version : 0;
        e4.first_sum_valid = same && (drive.sample_flags & 7u) == 7u && (drive.phase & 0x80000000u);
        e4.first_sum_q24 = e4.first_sum_valid ? drive.sum_q24 : 0;
        e4.first_stage = drive.adopted;
        e4.first_target = e4.target;
        e4.first_current_valid = pl_reason ? pl_reason == 1 : same && (drive.phase & 0x80000000u);
        /* Early vetoes precede the estimator. Do not delay STOP for speed. */
        const int32_t speed = drive.speed_valid && same
            ? um_s(drive.speed) : INT32_MIN;
        e4.first_speed_valid = speed != INT32_MIN;
        e4.first_speed_um_s = e4.first_speed_valid ? speed : 0;
        e4.first_v_limit_um_s = (uint32_t)um_s(speed_trip_limit());
        e4.first_i_limit_q24 = MC_TRIP_Q24;
        trip_latch = reason;
    }
    end_trigger(e4.first_reason ? e4.first_sample : drive.id);
    if (e4.flags & E4_CH5_MODE) (void)ch5_write(0);
    if (reason != AX04B_STOP_REQUEST) same_power = false;
    else if (e4.state != E4_STOP) same_power = !e4.first_reason && drive.recovered;
    e4.bus_pending = 0;
    e4.state = e4.first_reason ? E4_FAULT : E4_STOP;
    e4.flags &= E4_RESET_SPENT | E4_RESET_ACCEPTED;
    if (e4.first_reason) e4.flags |= E4_LATCHED;
    e4.target = e4.healthy = drive.precharge_age = e4.v_transition = 0;
    e4.reset_fault = e4.reset_epoch = 0;
    if (!e4.first_reason) e4.wait = e4.step = 0;
    drive.expect = false;
    host_frames = 0;
    e4_forget_selection();
    Ax04bCommand idle = stopped_command();
    consumed_pi_reset = idle.pi_reset_ticket;
    consumed_init_reset = idle.init_reset_ticket;
    publish_command(&idle);
}

static bool e4_idle_outputs(void)
{
    return !safety.armed && !safety.stop_pending && !(mbdl4_status() & 0x5fu) &&
        (read_rt(AX04B_STATUS) & (AX04B_ARMED | AX04B_INHIBIT_LATCHED)) == AX04B_INHIBIT_LATCHED;
}

static bool e4_feedback_only(void)
{
    return e4.state == E4_FEEDBACK && !(e4.flags & E4_CH5_MODE) && (e4.flags & E4_HEALTHY) &&
        (e4.flags & E4_LAMP) && !e4.bus_pending && !drive.config_pending &&
        e4_idle_outputs() && read_rt(AX04B_IO_CONTROL) == 1;
}

static void e4_step(uint32_t step, uint32_t target)
{
    e4.step = step;
    e4.target = target;
    e4.settled = 0;
}

static void e4_exit(bool hold)
{
    const bool motion = drive.sent == 7;
    const uint32_t mode = command_slots[active_command].online_mode;
    const bool alignment = mode == AX05A_ALIGNMENT;
    const bool decelerate = mode == AX05A_SPEED || mode == AX05A_POSITION;
    e4.state = E4_STOPPING;
    e4.wait = 0;
    e4.exit_sample = drive.id;
    e4.exit_mode = mode;
    e4.flags &= ~(E4_SERVO | E4_PWM_ONLY);
    e4.v_transition = 0;
    e4.break_mask = e4.break_sample = 0;
    if (!motion || !trigger.unload) end_trigger(drive.id);
    e4.pwm_off_sample = e4.en_off_sample = e4.relay_off_sample = 0;
    e4_flag(E4_HOLD, hold);
    if (e4.flags & E4_HALTING) e4_cancel_motion();
    else e4_forget_selection();
    /* Cancel a still-unsubmitted upward request. END has already revoked
     * any in-flight start which could produce its first PWM edge. */
    consumed_start = command_slots[active_command].start_ticket;
    if (alignment && !aligned) forget_alignment();
    if (motion) e4_step(decelerate ? E4_DECEL : E4_UNLOAD, 7);
    else if (drive.sent == 3) e4_step(E4_PWM_OFF, 3);
    else if (drive.sent == 1) e4_step(E4_EN_OFF, 1);
    else e4_step(E4_RELAY_OFF, 0);
}

/* Keep the normal AXI stream alive until the final relay-off receipt.
 * Position exits drop the position loop and its MOVE edge first. The
 * generated speed reference limiter decelerates both modes toward zero.
 * Independent voltage/current runs retain their own angle and command zero
 * in their own units. Never engage ASR during direct-test withdrawal. */
static void e4_exit_command(Ax04bCommand *c)
{
    if (e4.state != E4_STOPPING) return;
    c->online_revision = 0;
    c->ud_v = c->uq_v = 0;
    c->frame[AX04B_CMD_POSITION_LOOP] = 0;
    c->frame[AX04B_CMD_POSITION] = 0;
    c->frame[AX04B_CMD_SPEED_LOOP] = e4.step == E4_DECEL;
    c->frame[AX04B_CMD_IQ_TEST] = e4.step != E4_DECEL;
    c->frame[AX04B_CMD_SPEED] = c->frame[AX04B_CMD_ID_REF] = 0;
    c->frame[AX04B_CMD_IQ_TEST_REF] = c->frame[AX04B_CMD_ALIGN_ENABLE] = 0;
    c->frame[AX04B_CMD_PI_RESET] = c->online_mode == AX05A_VOLTAGE ||
        (c->online_mode == AX05A_ALIGNMENT && !aligned);
    c->frame[AX04B_CMD_PWM] = e4.target == 7;
    c->relcon = e4.target != 0;
    c->encon = e4.target >= 3;
    c->oe_disable = !c->relcon;
    if (e4.target != 7) c->frame[AX04B_CMD_PI_RESET] = 1;
}

/* Called before the model. On the first stage-7 P300 the first FOC result
 * is still in flight. Only that frame can legally report PWM_EN low. */
static StopReason e4_adoption(uint32_t status, uint64_t tick)
{
    if (!drive.expect) return AX04B_STOP_NONE;
    const uint32_t d = drive.stage_readback;
    const uint32_t stage = drive.sent;
    const bool first_pwm = stage == 7 && drive.adopted != 7;
    const bool last = e4.state == E4_STOPPING && !stage;
    const uint32_t expected = last ? 32u : (48u | stage | (stage == 7 ? 8u : 0u));
    if (!(status & AX04B_ACTIVE_VALID) || read_rt(AX04B_APPLIED_TARGET) != drive.id ||
        read_rt(AX04B_APPLIED_VERSION) != drive.version ||
        (d != expected && !(first_pwm && d == 55u))) return AX04B_STOP_STAGE;
    if (first_pwm && drive.sent_mode == AX05A_ALIGNMENT) drive.alignment_start_id = drive.id;
    drive.first_pwm = first_pwm;
    drive.adopted = stage;
    if (drive.adopted_revision != drive.sent_revision)
        drive.adopted_tick = drive.sent_revision ? tick : 0;
    drive.adopted_revision = drive.sent_revision;
    drive.adopted_mode = drive.sent_mode;
    drive.adopted_fixed = drive.sent_fixed;
    if (e4.state == E4_STOPPING) {
        if (++e4.wait > MC_EXIT_N) return AX04B_STOP_TIMEOUT;
        if (stage != e4.target) return AX04B_STOP_NONE;
        if (e4.step == E4_PWM_OFF) {
            e4.pwm_off_sample = drive.id;
            if (!(e4.flags & E4_PWM_ONLY)) e4_step(E4_EN_OFF, 1);
        } else if (e4.step == E4_EN_OFF && !e4.en_off_sample) {
            e4.en_off_sample = drive.id;
        } else if (e4.step == E4_RELAY_OFF) {
            e4.relay_off_sample = drive.id;
        }
    } else if (e4.wait) {
        if (++e4.wait > MC_EXIT_N) return AX04B_STOP_TIMEOUT;
        if (stage == e4.target && d == expected) {
            e4.wait = 0;
            if (stage == 1) e4.state = E4_RELAY_ON;
            if (stage == 3) e4.state = E4_DRIVE_ENABLED;
            if (stage == 7)
                e4.state = drive.adopted_mode == AX05A_ALIGNMENT ? E4_ALIGNMENT : E4_RUN;
            if (e4.state == E4_RUN) e4.flags &= ~E4_SERVO;
        }
    } else if (stage != e4.target) return AX04B_STOP_STAGE;
    if (e4.state == E4_ALIGNMENT && aligned && drive.adopted_mode != AX05A_ALIGNMENT) {
        if (drive.adopted_mode != selected.online_mode || stage != 7) return AX04B_STOP_STAGE;
        e4.state = E4_RUN;
        /* Keep SERVO pending until this same IRQ verifies the sample. */
    }
    return AX04B_STOP_NONE;
}

static bool position_rejected(uint32_t status)
{
    return status == 3 || status == 4 || status == 6 || status == 7;
}

/* The position Host can withdraw Ready in the IRQ that receives a MOVE.
 * The ERT routes id independently. Keep the entire rejected transaction
 * out of the PL, while leaving the old position loop's iq response live.
 * Status 5 (same target) still permits an intentional id-only update. */
static void e4_bind_position(Ax04bCommand *c, const Ax04bModelResult *r, Ax04bReference *ref)
{
    if (c->online_mode != AX05A_POSITION || !c->online_revision ||
        !(ref->word[6] & AX04B_PWM_ENABLE)) return;
    if (position_rejected(r->host_status)) {
        ref->word[0] = drive.position_id_q24;
        c->frame[AX04B_CMD_ID_REF] = drive.position_id_a;
        c->online_revision = drive.adopted_revision;
    } else {
        drive.position_id_q24 = ref->word[0];
        drive.position_id_a = c->frame[AX04B_CMD_ID_REF];
    }
}

/* This IRQ's ERT inputs describe the *next* packet. A request receipt,
 * matched dispatch or COMMIT alone says nothing about the active pair.
 * Attribute it only to the exact previous packet now active at P0. */
static void e4_publish_adoption(Ax05aPsFrame *s, const Ax04bCommand *c,
                                const Ax04bModelResult *r)
{
    if (c->online_mode == AX05A_VOLTAGE) {
        s->selected_id_a = c->ud_v;
        s->selected_iq_a = c->uq_v;
    }
    if (c->online_mode == AX05A_POSITION) {
        /* Before a MOVE this is the current hold point, not the zero
         * placeholder in SELECT. A rejected MOVE keeps the old target. */
        s->selected_position_mm = r->target_accepted_mm;
    }
    if (!ps_count || !s->p0_valid || (s->stage_readback & 7u) != 7u) return;
    const Ax05aPsFrame *p = &ps_history[(ps_next + PS_HISTORY - 1u) % PS_HISTORY];
    if (!p->commit_accepted || p->accepted_version != s->p0_version ||
        p->accepted_target != s->sample_id || s->tick - p->tick != AX04B_TICK_STEP)
        return;
    s->adopted_revision = drive.adopted_revision;
    s->adopted_tick = drive.adopted_tick;
    s->adopted_mode = drive.adopted_mode;
    s->fixed_angle = drive.adopted_fixed;
    s->adopted_angle_rad = p->fine_phase_rad;
    s->adopted_id_a = p->selected_id_a;
    s->adopted_iq_a = p->selected_iq_a;
    s->adopted_speed_mm_s = p->selected_speed_mm_s;
    s->adopted_position_mm = p->selected_position_mm;
}

static StopReason e4_check_frame(const Ax04bFeedback *fb, uint32_t status)
{
    if (e4.state == E4_STOP || e4.state == E4_FAULT) return AX04B_STOP_NONE;
    const uint32_t f = drive.sample_flags;
    const bool control = (f & 64u) && read_rt(AX04B_IO_CONTROL) == 1;
    const bool healthy = control && fb->fault == 8u && (f & 128u);
    const bool consecutive = fb->id - last_feedback.id == AX04B_ID_STEP &&
        fb->tick - last_feedback.tick == AX04B_TICK_STEP;
    const bool known = control && (fb->fault == 8u || fb->fault >= 13u);
    const bool preparing = e4.state == E4_FEEDBACK && !(e4.flags & E4_CALIBRATED);
    if (preparing) {
        /* The first P0 may predate CTRL_EN. After acquisition, losing even
         * one feedback frame invalidates the operator's observation. */
        if (drive.feedback_seen && (!known || !consecutive))
            return AX04B_STOP_STARTUP_FEEDBACK;
        if (known) drive.feedback_seen = true;
        if (known && (fb->fault & 2u))
            return AX04B_STOP_STARTUP_FEEDBACK;
        /* A healthy first frame (including 13 -> 8 before a request)
         * starts the same dwell without spending or acknowledging a reset.
         * Never offer a new low ticket after the high run has begun. */
        if (known && !healthy && !(e4.flags & E4_RESET_SPENT) &&
            ((e4.flags & E4_REOPEN) || fb->fault != 13u))
            return AX04B_STOP_STARTUP_FEEDBACK;
        if ((drive.recovered || e4.healthy) && !healthy)
            return AX04B_STOP_STARTUP_FEEDBACK;
        /* Diagnostic deadline only, never a retry or a power permission.
         * A stable startup latch can wait for a human indefinitely. */
        if (!known || ((e4.flags & E4_RESET_SPENT) && !drive.recovered)) {
            if (++drive.feedback_age > E4_FEEDBACK_LIMIT)
                return AX04B_STOP_STARTUP_FEEDBACK;
        }
    }
    if (!healthy || !consecutive) e4.healthy = 0;
    else if (e4.healthy < MC_SETTLE_N) ++e4.healthy;
    e4_flag(E4_HEALTHY, e4.healthy == MC_SETTLE_N);
    if (preparing && e4.healthy == MC_SETTLE_N) drive.recovered = true;
    const bool bus_match = e4.bus_version && fb->config_version == e4.bus_version &&
        ((f >> 10) & 31u) == drive.expected_enable;
    const bool gain_match = e4.bus_gain_q24 == drive.bus_gain;
    e4_flag(E4_BUS_VALID, bus_match && gain_match && !e4.bus_pending && (drive.expected_enable & 16u) && (f & 8u));
    const bool coherent_low = preparing && !(e4.flags & E4_RESET_SPENT) &&
        control && (f & 128u) && !(f & 16u) &&
        fb->fault == 13u && !(e4.flags & E4_REOPEN);
    if (!coherent_low || fb->fault != last_feedback.fault || !consecutive) {
        drive.low_count = 0;
        e4.reset_fault = e4.reset_epoch = 0;
    } else if (drive.low_count < MC_SETTLE_N && ++drive.low_count == MC_SETTLE_N) {
        if (!++reset_counter) ++reset_counter;
        e4.reset_fault = fb->fault;
        e4.reset_epoch = reset_counter;
    }
    if (drive.config_pending) {
        /* IRQ data can already be frozen when foreground writes APPLY. Its
         * tag must advance before either success or sticky errors belong to
         * this transaction. Busy and the original deadline always apply. */
        if (++drive.bus_age > 4) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_TIMEOUT);
        if (f & 16u) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_REJECT);
        if (!!(read_rt(E4_SAMPLE_AUX) & 2u) != drive.expected_tag)
            return AX04B_STOP_NONE;
        if (f & 0x300u) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_REJECT);
        if (fb->calibration_version == drive.config && ((f >> 10) & 31u) == drive.expected_enable)
            drive.config_pending = false;
    }
    /* A rejection pulse may follow the first tagged IRQ by one PL clock.
     * A retained version from before STOP must never make it successful. */
    if (preparing && drive.config && (f & 0x200u)) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_REJECT);
    if (preparing) return AX04B_STOP_NONE;
    if (!healthy || !consecutive) return AX04B_STOP_FEEDBACK;
    if (!fb->qep_feedback_qualified || fb->illegal_count != last_feedback.illegal_count ||
        ((fb->quality ^ last_feedback.quality) & AX04B_ENCODER_REVERSE) ||
        (e4.state >= E4_PRECHARGE && !referenced)) return AX04B_STOP_MEASUREMENT;
    if (e4.state == E4_CALIBRATION) {
        if (f & 16u) drive.calibration_seen = true;
        if (f & 0x300u) return e4_issue(AX04B_STOP_CAL, E4_CAL_REJECT);
        if (++drive.cal_age > E4_CAL_WINDOW) return e4_issue(AX04B_STOP_CAL, E4_CAL_TIMEOUT);
        /* CH5 can be just below its bias with the bus disconnected. Require
         * CH1-3, CAL done and not busy. Qualify CH5 separately for precharge. */
        if (!drive.calibration_seen || (f & 0x37u) != 0x27u) return AX04B_STOP_NONE;
        if ((f >> 16) != E4_ZERO_SAMPLES) return e4_issue(AX04B_STOP_CAL, E4_COUNT);
    }
    if (e4.bus_pending) {
        // One AXI switch slot may have no result. Never stitch old data onto a new mask.
        if (++drive.bus_age > 4) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_TIMEOUT);
        if (f & 0x300u) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_REJECT);
        if ((f & 0x30u) != 32u) return e4_issue(AX04B_STOP_PHASE_SAMPLE, E4_PHASE_FLAGS);
        if ((f >> 16) != E4_ZERO_SAMPLES) return e4_issue(AX04B_STOP_PHASE_SAMPLE, E4_COUNT);
        if (!bus_match || (f & 7u) != 7u) return AX04B_STOP_NONE;
        if (!gain_match) return e4_issue(AX04B_STOP_CONFIG, E4_GAIN_MISMATCH);
        e4.bus_pending = 0;
        e4.bus_sample = fb->id;
        e4_flag(E4_BUS_VALID, (drive.expected_enable & 16u) && (f & 8u));
    }
    if (((f >> 10) & 31u) != drive.expected_enable) return e4_issue(AX04B_STOP_CONFIG, E4_MASK);
    if (fb->calibration_version != e4.cal_version) return e4_issue(AX04B_STOP_CONFIG, E4_PHASE_VERSION);
    if (e4.bus_version && !bus_match) return e4_issue(AX04B_STOP_CONFIG, E4_BUS_VERSION);
    if (e4.bus_version && !gain_match) return e4_issue(AX04B_STOP_CONFIG, E4_GAIN_MISMATCH);
    if (e4.state >= E4_PRECHARGE && !(e4.flags & E4_BUS_VALID)) {
        /* Only the known half-count crossing may wait with all outputs off.
         * This is not a valid CH5 sample for CLEAR or ARM. */
        if (e4.state != E4_PRECHARGE || (e4.flags & E4_PRECHARGED) ||
            !(e4.flags & E4_CALIBRATED) || !bus_match || !(drive.expected_enable & 16u) ||
            (f & 8u) || !(read_rt(E4_SAMPLE_AUX) & 1u) || !e4_idle_outputs())
            return AX04B_STOP_BUS;
    }
    if ((f >> 16) != E4_ZERO_SAMPLES) return e4_issue(AX04B_STOP_PHASE_SAMPLE, E4_COUNT);
    if (f & 0x200u) return e4_issue(AX04B_STOP_CONFIG, E4_CONFIG_REJECT);
    if ((f & 0x137u) != 0x27u) return e4_issue(AX04B_STOP_PHASE_SAMPLE, E4_PHASE_FLAGS);
    if (!(drive.phase & 0x80000000u)) return e4_issue(AX04B_STOP_PHASE_SAMPLE, E4_PEAK_INVALID);
#if MC_TRIP_READY
    if (drive.peak >= MC_TRIP_Q24) return AX04B_STOP_PHASE_CURRENT;
    if (e4.state == E4_CALIBRATION) {
        /* Only this completed 1024-sample result is subject to the sum
         * limit. Subsequent samples are telemetry, including under power. */
        if (fabs(drive.sum_q24 * 0x1p-24) * 1000.0 > MC_SUM_MA)
            return e4_issue(AX04B_STOP_CAL, E4_SUM_LIMIT);
        e4.state = E4_FEEDBACK;
        e4.flags |= E4_CALIBRATED;
    }
    if (e4.flags & E4_CH5_MODE) {
        const uint32_t word = read_rt(E4_CH5_CONTROL);
        e4_flag(E4_PRECHARGED, word & E4_CH5_PERMIT);
        if (e4.target && !(e4.flags & E4_PRECHARGED)) return AX04B_STOP_BUS;
        const uint32_t expected = E4_CH5_ACTIVE | (e4.target ? E4_CH5_REQUEST : 0u);
        if (!ch5_matches(word, expected) || safety.armed || (status & AX04B_ARMED))
            return AX04B_STOP_STAGE;
        return AX04B_STOP_NONE;
    }
    /* One advisory per PREPARE, across ARM. Never grants or revokes power. */
    if ((e4.state == E4_PRECHARGE || e4.state == E4_ARMED) && !(e4.flags & E4_PRECHARGED) &&
        drive.precharge_age < MC_PRECHARGE_TIMEOUT && ++drive.precharge_age == MC_PRECHARGE_TIMEOUT)
        e4.flags |= E4_PRECHARGE_REMINDER;
    if ((safety.armed || (e4.flags & E4_PRECHARGED)) && !ax04b_current_qualified(fb))
        return AX04B_STOP_MEASUREMENT;
#endif
    return safety.armed ? e4_adoption(status, fb->tick) : AX04B_STOP_NONE;
}

/* Constant-time stage index. Store the first occurrence of the greatest
 * absolute valid speed, keeping its direction and the matching sample. */
static void e4_record_peak(const Ax04bModelResult *r)
{
    uint32_t index = e4.state - 1, step = 0;
    switch (e4.state) {
    case E4_ALIGNMENT:
        step = r->alignment_state;
        if (step < 1 || step > 4) return;
        index = 5 + step;
        break;
    case E4_READY: index = 10; break;
    case E4_RUN:
        step = selected.online_mode;
        if (step < 1 || step > AX05A_LAST_MODE) return;
        index = 10 + step;
        break;
    case E4_STOPPING:
        step = e4.step;
        if (step < E4_DECEL || step > E4_RELAY_OFF) return;
        index = 15 + step;
        break;
    default:
        if (index >= 6) return;
    }
    E4Peak *p = &e4.speed_peaks[index];
    const int32_t speed = um_s(r->speed_mm_s);
    if (speed != INT32_MIN && (!p->valid || abs(speed) > abs(p->speed_um_s)))
        *p = (E4Peak){speed, drive.id, e4.state, step, speed_trip_limit() > 0.0, 1};
}

static uint32_t next_revision(void);
static bool e4_mode_ready(uint32_t mode);
static bool e4_start_feedback(void);

/* No MOVE edge, stale goal, fixed test angle or PI reset across handover.
 * The generated Host captures measured position on position-loop entry. */
static void e4_zero_start(uint32_t mode)
{
    Ax04bCommand c = stopped_command();
    c.online_mode = mode;
    c.online_revision = next_revision();
    c.relcon = c.encon = true;
    c.oe_disable = false;
    c.frame[AX04B_CMD_PWM] = 1;
    c.frame[AX04B_CMD_PI_RESET] = 0;
    c.frame[AX04B_CMD_IQ_TEST] = mode == AX05A_CURRENT;
    c.frame[AX04B_CMD_SPEED_LOOP] = mode == AX05A_SPEED || mode == AX05A_POSITION;
    c.frame[AX04B_CMD_POSITION_LOOP] = mode == AX05A_POSITION;
    if (mode == AX05A_ALIGNMENT) {
        forget_alignment();
        c.frame[AX04B_CMD_ALIGN_ENABLE] = 1;
        ++c.start_ticket;
    }
    drive.ptp_revision = 0;
    publish_command(&c);
}

/* The chart alone decides whether motion identifies a pole. Here bind
 * each window to the receipt already checked by e4_adoption on this IRQ.
 * No I/O, retries, or floating point fitting inside the supervisor. */
static StopReason e4_probe_sample(const Ax04bModelResult *r)
{
    E4Probe *p = &e4.probe;
    const double *s = r->probe;
    const uint32_t n = r->probe_frame - 1u;
    if (n == 0) {
        *p = (E4Probe){0};
        e4.angle_switched = e4.alignment_exit_ok = 0;
    }
    if (!s || n >= MC_ALIGN_N || !isfinite(s[18]) || s[18] < 0 || s[18] > 9)
        return e4_issue(AX04B_STOP_STAGE, 30);
    /* Never narrow non-finite/out-of-range diagnostic data, including
     * on the same frame that reports a bad encoder. */
    if (!(fabs(s[11]) <= INT32_MAX && fabs(s[12]) <= INT32_MAX &&
          s[22] >= 0 && s[22] <= INT32_MAX))
        return e4_issue(AX04B_STOP_STAGE, 30);
    p->low = (int32_t)s[11];
    p->high = (int32_t)s[12];
    p->path = (int32_t)s[22];
    /* 7 and 9 are verdicts on a complete window. Preserve that
     * observation before reporting the fault on this same IRQ. */
    const bool rejected = s[18] == 7 || s[18] == 9;
    if (s[18] != 0 && !rejected) {
        p->error = (uint16_t)s[18];
        return e4_issue(AX04B_STOP_STAGE, 20u + p->error);
    }
    if (n == 30000u) {
        if (!isfinite(s[19]) || !isfinite(s[17])) return e4_issue(AX04B_STOP_STAGE, 30);
        p->theta = s[19];
        p->bias = s[17];
    }
    if (n && (drive.adopted != 7 || drive.adopted_fixed != (n <= 30000u)))
        return e4_issue(AX04B_STOP_STAGE, 30);
    /* One window endpoint per IRQ. Store the actual P0 of the first
     * sample, not the version of the request queued on that sample. */
    static const uint16_t starts[6] = {9301,10501,11701,12901,30051,40051};
    for (unsigned i = 0; i < 6; ++i) {
        if (n == starts[i]) {
            const double count = s[i < 4 ? 5+i : 9];
            if (!(fabs(count) <= INT32_MAX)) return e4_issue(AX04B_STOP_STAGE, 30);
            p->count[i] = (int32_t)count;
            p->sample[i] = drive.id;
            p->version[i] = drive.version;
        } else if (n == starts[i] + (i < 4 ? 205u : 220u)) {
            const double response = s[i < 4 ? i : 4];
            if (!(fabs(response) <= INT32_MAX)) return e4_issue(AX04B_STOP_STAGE, 30);
            /* Publish integer micrometres. The model checks the unrounded mean. */
            p->response[i] = (int32_t)round(response);
            p->seen |= 1u << i;
        }
    }
    if (rejected) {
        p->error = (uint16_t)s[18];
        return e4_issue(AX04B_STOP_STAGE, 20u + p->error);
    }
    return AX04B_STOP_NONE;
}

static StopReason e4_measure(const Ax04bModelResult *r, StopReason trip)
{
    drive.speed = r->speed_mm_s;
    if (e4.state != E4_STOPPING) drive.speed_ref = r->speed_ref_mm_s;
    if (e4.state == E4_STOP || e4.state == E4_FAULT) return AX04B_STOP_NONE;
    if (drive.speed_valid) e4_record_peak(r);
    e4.v_transition = e4.state == E4_RUN && selected.online_mode == AX05A_SPEED &&
        fabs(r->speed_ref_mm_s) > e4.v_limit;
    if (e4.state >= E4_PRECHARGE && (!r->position_valid || !r->speed_valid ||
        !isfinite(r->speed_mm_s))) return AX04B_STOP_MEASUREMENT;
    if (referenced && fabs(r->position_mm) >= 120.0) return AX04B_STOP_TRAVEL;
    if (trip == AX04B_STOP_SPEED || (trip == AX04B_STOP_PHASE_CURRENT && drive.config)) return trip;
    if (!safety.armed) return AX04B_STOP_NONE;
    if (trip != AX04B_STOP_NONE) return trip;
    if (!r->value[7] || r->model_sample != drive.id || r->drives[4])
        return AX04B_STOP_LIVE;
    if ((e4.state == E4_DRIVE_ENABLED || e4.state == E4_ALIGNMENT) &&
        r->alignment_state >= 1 && r->alignment_state <= 3) {
        const StopReason failure = e4_probe_sample(r);
        if (failure) return failure;
    }
    /* DONE request and its P0 are outside the last chart evaluation.
     * Keep the 2-count settle band until actual takeover. */
    const bool takeover = e4.state == E4_RUN && (e4.flags & E4_SERVO);
    if ((takeover || (e4.state == E4_ALIGNMENT && r->alignment_done)) &&
        (!r->alignment_done || !drive.speed_valid || !r->probe || fabs(drive.speed)*1000.0 > MC_ZERO_UM_S ||
         !(fabs(r->position_mm*1000.0 - r->probe[13]) <= 2.000001)))
        return e4_issue(AX04B_STOP_STAGE, 28);
    if (takeover) e4.flags = (e4.flags & ~E4_SERVO) | E4_TAKEN_OVER;
    if (e4.state == E4_READY && aligned != r->alignment_done) return AX04B_STOP_LIVE;
    if (r->speed_pi_reset) drive.speed_reset_pending = false;
    if (e4.state == E4_DRIVE_ENABLED && !e4.wait && (e4.flags & E4_SERVO)) {
        const uint32_t mode = aligned ? selected.online_mode : AX05A_ALIGNMENT;
        if (!feedback_safe || !e4_mode_ready(mode) || !selection_confirmed ||
            !(e4.flags & E4_CONTACT)) return e4_issue(AX04B_STOP_STAGE, 13);
        /* SERVO was accepted before this stage-3 receipt. Cancel rather
         * than waiting for a slower sample to start PWM without a new request. */
        if (!e4_start_feedback()) {
            e4_exit(true);
            return AX04B_STOP_NONE;
        }
        /* Keep the stage-3 reset command until the 1 kHz PI has sampled it.
         * A reset already consumed during withdrawal or READY needs no wait. */
        if (drive.speed_reset_pending && (mode == AX05A_SPEED || mode == AX05A_POSITION))
            return AX04B_STOP_NONE;
        e4_zero_start(mode);
        e4.target = 7;
        e4.wait = 1;
    }
    if (e4.state != E4_STOPPING) return AX04B_STOP_NONE;
    /* The paired e4_10 speed limiter takes 0.01 mm/s off the reference
     * per 100 us frame. Follow that ramp, never extend it on residuals.
     * During deceleration the speed loop owns Iq, including HALT. */
    if (e4.step == E4_DECEL && r->speed_ref_mm_s &&
        e4.wait * 0.01 < fmin(fabs(drive.speed_ref), MC_V_MAX)) return AX04B_STOP_NONE;

    uint32_t warning = 0;
    if (fabs(drive.speed) * 1000.0 > MC_ZERO_UM_S) warning |= 2u;
    if (fabs(r->speed_ref_mm_s) * 1000.0 > MC_ZERO_UM_S) warning |= 4u;
    if (e4.step != E4_DECEL && (r->value[0] || r->value[1])) warning |= 8u;
    if (warning & ~e4.break_mask) {
        e4.break_sample = drive.id;
        e4.break_mask |= warning;
    }
    if (e4.step == E4_RELAY_OFF && drive.adopted == 0)
        return AX04B_STOP_REQUEST;
    if (e4.step == E4_DECEL) {
        if (e4.flags & E4_HALTING) {
            e4_zero_start(e4.exit_mode);
            e4.state = E4_RUN;
            e4.step = e4.wait = 0;
            e4.flags &= ~(E4_HALTING | E4_HOLD);
        } else {
            drive.speed_reset_pending = true;
            e4_step(E4_UNLOAD, 7);
        }
    } else if (e4.step == E4_UNLOAD) {
        /* This frame submits zero. The next submits PWM off. */
        e4_step(E4_PWM_OFF, 3);
    } else if (e4.step == E4_PWM_OFF && drive.adopted == 3 && (e4.flags & E4_PWM_ONLY)) {
        Ax04bCommand idle = stopped_command();
        idle.relcon = idle.encon = true;
        idle.oe_disable = false;
        publish_command(&idle);
        end_trigger(drive.id);
        e4.state = E4_DRIVE_ENABLED;
        e4.step = e4.wait = 0;
        e4.flags &= ~(E4_HOLD | E4_PWM_ONLY);
    } else if (e4.step == E4_EN_OFF && drive.adopted == 1) {
        if (e4.flags & E4_HOLD) {
            if (aligned != r->alignment_done || !(e4.flags & E4_CONTACT))
                return AX04B_STOP_STAGE;
            Ax04bCommand hold = stopped_command();
            hold.relcon = true;
            hold.oe_disable = false;
            publish_command(&hold);
            if (e4.exit_mode == AX05A_ALIGNMENT && aligned && e4.angle_switched)
                e4.alignment_exit_ok = 1;
            if (trigger.unload) end_trigger(drive.id);
            e4.state = E4_READY;
            e4.step = e4.wait = 0;
            e4.flags &= ~E4_HOLD;
        } else e4_step(E4_RELAY_OFF, 0);
    }
    return AX04B_STOP_NONE;
}

/* First IRQ processing a stage-7 command creates RAMP frame 1. Count
 * completed PWM periods. The first P300 precedes initial FOC adoption.
 * Do not accept DONE until its exact packet and angle switch were adopted. */
static void e4_alignment(const Ax04bModelResult *r, const FrameRecord *rec,
                         const Ax04bCommand *command, uint32_t status, bool was_done)
{
    /* On the final withdrawal IRQ command still points to the preceding
     * slot, even if e4_measure has already published the READY hold. */
    if (aligned || command->online_mode != AX05A_ALIGNMENT ||
        (e4.state != E4_DRIVE_ENABLED && e4.state != E4_ALIGNMENT)) return;
    if (drive.adopted == 7 && !drive.first_pwm) {
        ++running_frames;
        e4.align_frames = running_frames;
    }
    if (r->alignment_state <= 4) alignment_stages |= 1u << r->alignment_state;
    if (r->alignment_state == 3 && drive.previous_state == 2) {
        e4.hold_count = read_rt(AX04B_FB_COUNT);
        e4.hold_position_mm = r->position_mm;
        e4.hold_speed_um_s = um_s(r->speed_mm_s);
    }
    drive.previous_state = r->alignment_state;
    if (pending_done) {
        if (running_frames != MC_ALIGN_N || !r->alignment_done || r->alignment_state != 4 ||
            drive.adopted != 7 || drive.adopted_fixed || drive.version != done_version || e4.state != E4_ALIGNMENT)
            revoke_permission(AX04B_STOP_STAGE, status, command);
        else {
            aligned = true;
            pending_done = false;
            e4.angle_switched = 1;
            if (!(e4.flags & E4_SERVO) || selected.online_mode == AX05A_ALIGNMENT) {
                e4_exit(true);
            } else if (!selection_confirmed || !feedback_safe || !e4_mode_ready(selected.online_mode) ||
                       !(e4.flags & E4_CONTACT) || !(rec->flags & AX04B_PWM_ENABLE) ||
                       (rec->flags & AX04B_FIXED_ANGLE) || r->value[0] || r->value[1]) {
                revoke_permission(e4_issue(AX04B_STOP_STAGE, 14), status, command);
            } else {
                e4_zero_start(selected.online_mode);
            }
        }
    } else if (!was_done && r->alignment_done) {
        if (e4.probe.seen != 63u || alignment_stages != 30u || running_frames != MC_ALIGN_N - 1 ||
            !(rec->flags & AX04B_PWM_ENABLE) || (rec->flags & AX04B_FIXED_ANGLE))
            revoke_permission(AX04B_STOP_STAGE, status, command);
        else {
            pending_done = true;
            done_version = rec->offered_version;
            e4.drop_count = read_rt(AX04B_FB_COUNT);
            e4.drop_position_mm = r->position_mm;
            e4.drop_speed_um_s = um_s(r->speed_mm_s);
        }
    } else if (running_frames >= MC_ALIGN_N || !r->alignment_state)
        revoke_permission(AX04B_STOP_STAGE, status, command);
}

/* A CAL success indication alone is not permission. The foreground checks
 * every active lane against the requested configuration and zeroing epoch,
 * then the IRQ keeps checking that epoch. The sum belongs to zeroing only. */
static bool e4_snapshot_matches(bool calibrated)
{
    Ax05aSample s;
    if (!ax05a_read_sample(&s) || !s.an706.present || !s.an706.raw_valid ||
        (s.adc_quality & 0x1f000u) || !drive.config || s.an706.active_enable != drive.expected_enable) return false;
    for (unsigned i = 0; i < AN706_LANES; ++i) {
        if (!(drive.expected_enable & (1u << i)) && !(i == 4 && e4.bus_version)) continue;
        uint32_t expected = calibrated && i < 3 ? e4.cal_version : i == 4 ? e4.bus_version : drive.config;
        if (i == 4 && (s.an706.active_bias_q16[i] != drive.bus_bias ||
                       e4.bus_gain_q24 != drive.bus_gain)) return false;
        if (i < 3 && calibrated && drive.phase_saved &&
            s.an706.active_bias_q16[i] != drive.phase_bias[i]) return false;
        if (s.an706.active_version[i] != expected || s.an706.sample_version[i] != expected)
            return false;
    }
    if (calibrated && (!(e4.flags & E4_CALIBRATED) || !e4.cal_version || !s.current_valid ||
        s.an706.cal_samples != E4_ZERO_SAMPLES))
        return false;
    if (calibrated && !drive.phase_saved) {
        for (unsigned i = 0; i < 3; ++i) drive.phase_bias[i] = s.an706.active_bias_q16[i];
        drive.phase_saved = true;
    }
    return true;
}

bool ax05a_an706_bus(uint32_t version, uint32_t enable, int32_t bias, int32_t gain)
{
    if (!version || enable > 31u || ((enable & 16u) ? gain <= 0 : (gain || bias)) ||
        !e4_feedback_only() || !(e4.flags & E4_CALIBRATED) || !e4_snapshot_matches(true)) return false;
    const uint32_t lock = irq_lock();
    const bool ok = e4_feedback_only() && an706_qep.qualified && !(drive.sample_flags & 16u) &&
        (e4.flags & E4_CALIBRATED) && (enable & 15u) == (drive.expected_enable & 15u) &&
        version != drive.config && version != e4.cal_version && version != e4.bus_version;
    if (ok) {
        e4.flags &= ~(E4_BUS_VALID | E4_PRECHARGED | E4_CONTACT);
        e4.bus_pending = 1;
        e4.bus_version = version;
        e4.bus_sample = drive.bus_age = 0;
        drive.bus_bias = bias;
        drive.bus_gain = gain;
        drive.expected_enable = enable;
        write_diag(0x110u, (uint32_t)bias);
        write_diag(0x124u, (uint32_t)gain);
        write_diag(0x128u, enable);
        write_diag(0x12cu, version);
        barrier();
        write_diag(0x130u, 16u);
        completion_barrier();
    }
    irq_unlock(lock);
    return ok;
}

static bool e4_accept_config(uint32_t version, uint32_t enable, const int32_t *gain)
{
    const int signs[3] = MC_PHASE_SIGN;
    if (!e4_feedback_only() || !an706_qep.qualified || (drive.sample_flags & 16u) ||
        (enable != 7u && enable != 15u) ||
        version == drive.config || version == e4.cal_version ||
        gain[4] || version == e4.bus_version ||
        ((enable & 8u) && gain[3] != (int32_t)MC_DC_Q24))
        return false;
    for (unsigned i = 0; i < 3; ++i)
        if (gain[i] != signs[i] * (int32_t)MC_I_Q24) return false;
    drive.phase_saved = false;
    e4.bus_sample = e4.bus_version = 0;
    drive.bus_bias = drive.bus_gain = 0;
    drive.config = version;
    drive.expected_tag = !(read_rt(E4_SAMPLE_AUX) & 4u);
    drive.config_pending = true;
    drive.bus_age = 0;
    drive.expected_enable = enable;
    e4.flags &= ~(E4_CALIBRATED | E4_BUS_VALID);
    e4.cal_version = 0;
    return true;
}

static bool e4_calibration(uint32_t op, uint32_t version)
{
    if (op == 2 && (!version || !e4_snapshot_matches(false))) return false;
    const uint32_t lock = irq_lock();
    bool ok = false;
    if (op == 2 && e4_feedback_only() && an706_qep.qualified && !(drive.sample_flags & 16u) &&
        version != drive.config && version != e4.cal_version) {
        drive.phase_saved = false;
        e4.cal_version = version;
        e4.flags &= ~E4_CALIBRATED;
        e4.state = E4_CALIBRATION;
        drive.cal_age = 0;
        drive.calibration_seen = false;
        write_diag(0x12cu, version);
        barrier();
        ok = true;
    } else if (((op == 4 && e4.state == E4_CALIBRATION) ||
                (op == 8 && e4_feedback_only() && !(drive.sample_flags & 16u))) && e4_idle_outputs()) {
        e4.state = E4_FEEDBACK;
        e4.flags &= ~E4_CALIBRATED;
        e4.cal_version = 0;
        if (op == 8) {
            drive.config = drive.expected_enable = e4.bus_version = e4.bus_pending = 0;
            e4.flags &= ~E4_BUS_VALID;
        }
        ok = true;
    }
    if (ok) {
        write_diag(0x130u, op);
        completion_barrier();
    }
    irq_unlock(lock);
    return ok;
}

/* Mechanical travel always needs a qualified, confirmed reference. Only
 * commutated modes need the completed electrical alignment as well. */
static bool e4_mode_ready(uint32_t mode)
{
    if (!referenced || !an706_qep.qualified || !travel_allowed(mode, last_feedback.raw_count))
        return false;
    switch (mode) {
    case AX05A_VOLTAGE:
    case AX05A_CURRENT:
        return true;
    case AX05A_ALIGNMENT:
        return !aligned && !safety.model_alignment_done;
    case AX05A_SPEED:
    case AX05A_POSITION:
        return aligned && safety.model_alignment_done;
    default:
        return false;
    }
}

/* The amplitude exception must not grant a new start at high speed. */
static bool e4_start_feedback(void)
{
    return feedback_safe && fabs(drive.speed) < MC_V_TRIP;
}

static bool e4_enter_power(void)
{
    return MC_TRIP_READY && e4_start_feedback() && e4.state == E4_PRECHARGE &&
        (e4.flags & E4_BUS_VALID) && (e4.flags & E4_CALIBRATED) &&
        travel_allowed(AX05A_ALIGNMENT, last_feedback.raw_count) &&
        !safety.stop_pending && !trip_latch && !safety.armed;
}

/* Only the running speed target changes when lowering the limit. The
 * existing reference slew is in the model. A later increase cannot revive
 * the discarded target, or start a move. */
static Ax05aDecision e4_limit(const Ax05aRequest *req)
{
    const double limit = req->speed_mm_s;
    if (req->mode != AX05A_IDLE || req->selected_revision || req->position_mm ||
        req->id_a || req->iq_a || req->fine_phase_rad) return AX05A_BAD_REQUEST;
    if (!(limit >= 1 && limit <= MC_V_MAX)) return AX05A_OUT_OF_RANGE;
    if (e4.wait || safety.stop_pending) return AX05A_NOT_READY;
    if (e4.state == E4_RUN) {
        Ax04bCommand command = command_slots[active_command];
        if (command.online_mode == AX05A_POSITION) {
            if (ptp_active() || move_pending_revision || !ps_count ||
                !ps_history[(ps_next + PS_HISTORY - 1u) % PS_HISTORY].host_ready)
                return AX05A_NOT_READY;
        } else if (command.online_mode == AX05A_SPEED) {
            const double v = command.frame[AX04B_CMD_SPEED];
            if (fabs(v) > limit) {
                command.frame[AX04B_CMD_SPEED] = copysign(limit, v);
                command.online_revision = next_revision();
                publish_command(&command);
            }
        } else return AX05A_NOT_READY;
    } else {
        if (e4.state != E4_FEEDBACK && e4.state != E4_PRECHARGE &&
            e4.state != E4_ARMED && e4.state != E4_RELAY_ON && e4.state != E4_READY)
            return AX05A_NOT_READY;
        if (selected.online_mode == AX05A_SPEED && fabs(selected.frame[AX04B_CMD_SPEED]) > limit)
            e4_forget_selection();
    }
    e4.v_limit = limit;
    return AX05A_ACCEPTED;
}

static bool e4_plan_valid(const Ax05aRequest *request)
{
    const E4Plan *p = &request->plan;
    if (!(p->v_traj >= 1 && p->v_traj <= p->v_pos && p->v_pos <= e4.v_limit &&
          p->a_traj >= 1 && p->a_traj <= MC_A_TRAJ &&
          p->j_traj >= 1 && p->j_traj <= MC_J_TRAJ)) return false;
    if (!p->repeat) return !p->count && !p->dwell_ms && !p->b_mm;
    return p->repeat == 1 && p->count <= 10000 && p->dwell_ms <= 60000 &&
        fabs(p->b_mm) <= MC_X_SOFT && fabs(p->b_mm - request->position_mm) > 1e-12;
}

static void e4_begin_move(const Ax05aRequest *request, double hold)
{
    drive.ptp_revision = e4.arrival_revision = 0;
    e4.ptp = (E4Ptp){0};
    if (request->action != AX05A_PTP) return;
    E4Ptp *p = &e4.ptp;
    p->phase = PTP_MOVING;
    p->plan = request->plan;
    p->a_mm = p->target_mm = request->position_mm;
    if (p->plan.repeat) {
        /* Start the first counted trip only from A. Compare with the
         * model's held endpoint using the Host same-target tolerance. */
        p->leg = PTP_TO_START;
        if (fabs(hold - p->a_mm) <= 1e-12) {
            p->leg = PTP_TO_B;
            p->target_mm = p->plan.b_mm;
        }
    }
}

/* Only the foreground stages, only the model's triggered outputs acknowledge.
 * All accesses are in PL IRQ or under the existing short command lock. */
static double loop_input[6] = {.03, .05, .2, 0, 0, 5};
static uint32_t loop_versions[2], loop_requests[2];
static E4Loops loops = {.initial = 3};
static double loop_origin;

/* Called with IRQs masked, only after stop_pl(). Never wait for another IRQ.
 * The last observed sample is the board time anchor, not a PC timestamp. */
enum { ASSIST_RAMP, ASSIST_STOP, ASSIST_FAULT, ASSIST_LINK };
static void interrupt_loops(StopReason reason)
{
    if (loops.pending & 1) {
        const double defaults[] = {.03, .05, .2, 0, 0};
        memcpy(loop_input, loops.speed_tick ? loops.obs : defaults, sizeof(defaults));
        loop_versions[0] = loops.speed_version;
        loop_requests[0] = loops.speed_request;
    }
    if (loops.pending & 2) {
        loop_input[5] = loops.position_tick ? loops.obs[13] : 5;
        loop_versions[1] = loops.position_version;
        loop_requests[1] = loops.position_request;
    }
    loops.pending = 0;
    if (loops.speed_tick) loops.initial = 0;
    loops.source = loops.speed_active = loops.position_active = 0;
    if (loops.starts != loops.ends) {
        ++loops.ends;
        loops.end_tick = reason == AX04B_STOP_SNAPSHOT ? 0 : drive.sample_tick;
        loops.end_reason = reason == AX04B_STOP_REQUEST ? ASSIST_STOP :
            reason == AX04B_STOP_HOST_TIMEOUT ? ASSIST_LINK : ASSIST_FAULT;
    }
}

void e4_loops(E4Loops *out)
{
    const uint32_t key = irq_lock();
    *out = loops;
    irq_unlock(key);
}

static Ax05aDecision e4_stage_loop(const Ax05aRequest *req, uint32_t *version)
{
    if (!e4_tuning_valid(req)) return AX05A_OUT_OF_RANGE;
    if (!an706_qep.qualified || !drive.speed_valid) return AX05A_NOT_READY;
    const unsigned pos = req->action == AX05A_POSITION_CONFIG;
    if (loop_versions[pos] != (pos ? loops.position_version : loops.speed_version))
        return AX05A_PENDING;
    memcpy(loop_input + (pos ? 5 : 0), req->plan.tuning, (pos ? 1 : 5) * sizeof(double));
    if (!++loop_versions[pos]) ++loop_versions[pos];
    *version = loop_versions[pos];
    loop_requests[pos] = req->request_id;
    loops.pending |= 1u << pos;
    loops.initial &= ~(1u << pos);
    return AX05A_ACCEPTED;
}

static void e4_loop_step(const Ax05aPsFrame *p, const Ax04bModelResult *r)
{
    if (loops.committed && !loops.p0 && p->sample_id == loops.target &&
        p->p0_valid && p->p0_version == loops.version &&
        p->tick - loops.tick == AX04B_TICK_STEP) loops.p0 = 1;
    if (!r->speed_ran || !p->speed_valid || !p->qep_feedback_qualified || !an706_qep.qualified) return;
    if (p->stage_readback & 6u) loops.initial = 0;
    const double *o = r->loop_observation;
    if (loops.speed_version != loop_versions[0] || !loops.speed_tick) {
        loops.pending &= ~1u;
        loops.speed_version = loop_versions[0];
        loops.speed_request = loop_requests[0];
        loops.speed_tick = p->tick;
        loops.speed_sample = p->sample_id;
    }
    if (r->position_ran && (loops.position_version != loop_versions[1] || !loops.position_tick)) {
        loops.pending &= ~2u;
        loops.position_version = loop_versions[1];
        loops.position_request = loop_requests[1];
        loops.position_tick = p->tick;
        loops.position_sample = p->sample_id;
    }
    if (o[10] && loops.starts == loops.ends) {
        ++loops.starts;
        loops.start_tick = p->tick;
    } else if (!o[10] && loops.starts != loops.ends) {
        loops.end_reason = ASSIST_RAMP;
        ++loops.ends;
        loops.end_tick = p->tick;
    }
    if (loops.revision != p->command_revision) {
        loop_origin = p->position_mm;
        loops.peak = 0;
        loops.hits = 0;
    }
    loops.revision = p->command_revision;
    loops.dx = p->position_mm - loop_origin;
    loops.sample = p->sample_id;
    loops.tick = p->tick;
    loops.version = p->accepted_version;
    loops.target = p->accepted_target;
    loops.committed = p->commit_accepted;
    loops.p0 = 0;
    loops.source = !o[11] && (p->mode == AX05A_SPEED || p->mode == AX05A_POSITION) &&
        r->value[1] == r->loop_q ? p->mode : AX05A_IDLE;
    loops.speed_active = loops.source != AX05A_IDLE;
    loops.position_active = r->position_enabled && loops.speed_active;
    memcpy(loops.obs, o, sizeof(loops.obs));
    loops.u = (o[10] + o[8]) + o[9];
    loops.q = r->loop_q;
    loops.delta = r->loop_delta;
    loops.saturated = r->loop_delta != 0;
    loops.hits += loops.saturated;
    if (fabs(loops.q) > loops.peak) loops.peak = fabs(loops.q);
}

/* Only ERT can accept a MOVE. These are candidate limits. A rejection
 * or same-target id change keeps the active position cap in the model.
 * Actual v_pos comes from the same ERT output as the resulting reference. */
static void e4_motion_limits(Ax04bCommand *c)
{
    const E4Plan *p = c->online_mode == AX05A_POSITION && drive.ptp_revision &&
        e4.ptp.phase != PTP_REJECTED ? &e4.ptp.plan : NULL;
    memcpy(c->loop_tuning, loop_input, sizeof(loop_input));
    double *l = c->motion_limits;
    l[0] = e4.v_limit;
    const double pos = p ? p->v_pos : l[0];
    const double traj = p ? p->v_traj : l[0];
    l[1] = pos < l[0] ? pos : l[0];
    l[2] = traj < l[1] ? traj : l[1];
    l[3] = p ? p->a_traj : MC_A_TRAJ;
    l[4] = p ? p->j_traj : MC_J_TRAJ;
}

/* Called once after COMMIT/ACK per valid IRQ. The generated Host alone
 * decides arrival (trajectory complete plus five in-position samples).
 * Dwell is in 100 us frames. A new segment must again pass the Host. */
static void e4_ptp_step(const Ax05aPsFrame *s)
{
    if (e4.state != E4_RUN || !drive.ptp_revision || s->mode != AX05A_POSITION) return;
    E4Ptp *p = &e4.ptp;
    if (s->host_receipt_revision == drive.ptp_revision && position_rejected(s->host_status)) {
        p->phase = PTP_REJECTED;
        p->dwell_left_ms = 0;
        return;
    }
    if (s->adopted_revision != drive.ptp_revision) return;
    p->tick = s->adopted_tick;
    if (p->phase == PTP_MOVING || p->phase == PTP_CANCELLED) {
        /* Keep the settled leg across immediate reversals. Cancelling the
         * queue still lets this MOVE finish, including a return to A. */
        if (!s->host_ready || e4.arrival_revision == drive.ptp_revision) return;
        e4.arrival_revision = drive.ptp_revision;
        e4.arrival_leg = p->leg;
        e4.arrival_sample = s->sample_id;
        if (p->leg == PTP_TO_A) ++p->cycles;
        if (p->phase == PTP_CANCELLED) return;
        if (!p->plan.repeat || (p->plan.count && p->cycles == p->plan.count)) {
            p->phase = PTP_DONE;
            return;
        }
        p->phase = PTP_DWELL;
        drive.dwell_frames = p->plan.dwell_ms * 10u;
    } else if (p->phase != PTP_DWELL) return;
    else if (!s->host_ready) drive.dwell_frames = p->plan.dwell_ms * 10u;
    else if (drive.dwell_frames) --drive.dwell_frames;
    p->dwell_left_ms = (drive.dwell_frames + 9u) / 10u;
    if (drive.dwell_frames || !s->host_ready) return;

    Ax04bCommand next = command_slots[active_command];
    p->leg = p->leg == PTP_TO_B ? PTP_TO_A : PTP_TO_B;
    p->target_mm = p->leg == PTP_TO_B ? p->plan.b_mm : p->a_mm;
    p->phase = PTP_MOVING;
    p->tick = 0;
    next.frame[AX04B_CMD_MOVE] = 1 - next.frame[AX04B_CMD_MOVE];
    next.frame[AX04B_CMD_POSITION] = p->target_mm;
    next.online_revision = next_revision();
    drive.ptp_revision = move_pending_revision = next.online_revision;
    publish_command(&next);
}

static Ax05aDecision e4_special(Ax05aRequest const *req, uint32_t status, uint32_t *revision)
{
    switch (req->action) {
    case AX05A_SPEED_CONFIG:
    case AX05A_POSITION_CONFIG:
        return e4_stage_loop(req, revision);
    case AX05A_LIMIT:
        return e4_limit(req);
    case AX05A_CANCEL_PTP:
        if (e4.state != E4_RUN || req->mode != AX05A_POSITION ||
            req->selected_revision != confirmed_revision || !ptp_active() || !e4.ptp.plan.repeat)
            return AX05A_NOT_READY;
        cancel_ptp();
        return AX05A_ACCEPTED;
    case AX05A_CH5_ENTER:
        if (!e4_feedback_only() || !(e4.flags & E4_CALIBRATED) || !an706_qep.qualified)
            return AX05A_NOT_READY;
        if (!ch5_write(E4_CH5_ACTIVE)) {
            if (!ch5_write(0)) revoke_permission(AX04B_STOP_STAGE, status, &command_slots[active_command]);
            return AX05A_PL_DENIED;
        }
        e4.flags |= E4_CH5_MODE;
        e4.flags &= ~(E4_CONTACT | E4_PRECHARGED);
        e4.target = 0;
        return AX05A_ACCEPTED;
    case AX05A_CH5_RELAY:
        if (!(e4.flags & E4_CH5_MODE) || e4.target || !e4_idle_outputs() ||
            !(e4.flags & E4_CALIBRATED) || !req->selected_revision ||
            req->selected_revision != e4.cal_version)
            return AX05A_NOT_READY;
        write_rt(E4_CH5_PERMISSION, 1u);
        completion_barrier();
        if (read_rt(E4_CH5_CONTROL) != (E4_CH5_ACTIVE | E4_CH5_PERMIT) ||
            !ch5_write(E4_CH5_ACTIVE | E4_CH5_REQUEST)) {
            revoke_permission(AX04B_STOP_STAGE, status, &command_slots[active_command]);
            return AX05A_PL_DENIED;
        }
        e4.flags |= E4_PRECHARGED;
        e4.target = 1;
        drive.adopted = mbdl4_status() & 7u;
        host_frames = HOST_FRAMES;
        return AX05A_ACCEPTED;
    case AX05A_CH5_EXIT:
        if (!(e4.flags & E4_CH5_MODE)) return AX05A_NOT_READY;
        if (!ch5_write(0) || !e4_idle_outputs()) {
            revoke_permission(AX04B_STOP_STAGE, status, &command_slots[active_command]);
            return AX05A_PL_DENIED;
        }
        e4.flags &= ~(E4_CH5_MODE | E4_CONTACT | E4_PRECHARGED);
        drive.adopted = e4.target = host_frames = 0;
        return AX05A_ACCEPTED;
    case AX05A_LAMP:
        if (e4.state != E4_FEEDBACK || !drive.recovered || !(e4.flags & E4_HEALTHY) ||
            (e4.flags & E4_LAMP) || !e4_idle_outputs() || drive.fault != 8u ||
            read_rt(AX04B_IO_CONTROL) != 1u) return AX05A_NOT_READY;
        e4.flags |= E4_LAMP;
        return AX05A_ACCEPTED;
    case AX05A_PREPARE:
        if (!e4_feedback_only() || !referenced || !drive.speed_valid || !an706_qep.qualified ||
            !(e4.flags & E4_CALIBRATED) || !(e4.flags & E4_BUS_VALID) ||
            req->selected_revision != e4.bus_version || !travel_allowed(AX05A_ALIGNMENT, last_feedback.raw_count))
            return AX05A_NOT_READY;
        drive.precharge_age = 0;
        e4.state = E4_PRECHARGE;
        return AX05A_ACCEPTED;
    case AX05A_ACK_FAULT:
        if (e4.state != E4_FAULT || !e4_idle_outputs() || read_rt(AX04B_IO_CONTROL))
            return AX05A_NOT_READY;
        /* Acknowledge only the software latch. The PL and generated model
         * remain inhibited; recovery must start at FEEDBACK again. */
        e4 = (E4Status){.v_limit = MC_V_LIMIT};
        trip_latch = AX04B_STOP_NONE;
        return AX05A_ACCEPTED;
    case AX05A_CAUSE_CLEARED: {
        /* Since E4 schema 3, the command carries the confirmed low's epoch in revision and
         * its raw fault word in the otherwise unused position slot. */
        if (!e4_idle_outputs() || e4.state != E4_FEEDBACK || (drive.sample_flags & 16u) ||
            (drive.fault != 13u || (e4.flags & E4_REOPEN)) ||
            drive.low_count < MC_SETTLE_N || !read_rt(AX04B_IO_CONTROL) ||
            (e4.flags & (E4_RESET_SPENT | E4_CALIBRATED)) ||
            !e4.reset_epoch || req->selected_revision != e4.reset_epoch ||
            req->mode != AX05A_IDLE || req->position_mm != e4.reset_fault ||
            drive.fault != e4.reset_fault) return AX05A_NOT_READY;
        const uint32_t before = mbdl4_status();
        /* IRQ is masked here. Never authorize using an unprocessed frame. */
        if (read_rt(AX04B_STATUS) & AX04B_PENDING) return AX05A_NOT_READY;
        drive.feedback_age = 0;
        e4.flags |= E4_RESET_SPENT;
        e4.reset_fault = e4.reset_epoch = 0;
        write_diag(E4_RESET_REQUEST, 0x46525354u);
        completion_barrier();
        if (!((mbdl4_status() ^ before) & 128u)) {
            revoke_permission(AX04B_STOP_STARTUP_FEEDBACK, status, &command_slots[active_command]);
            return AX05A_PL_DENIED;
        }
        e4.flags |= E4_RESET_ACCEPTED;
        return AX05A_ACCEPTED;
    }
    case AX05A_PRECHARGE:  /* Retired command number, never a relay request. */
        return AX05A_BAD_REQUEST;
    case AX05A_CONTACT:
        if ((e4.flags & E4_CONTACT) || e4.wait) return AX05A_NOT_READY;
        if (e4.flags & E4_CH5_MODE) {
            if (!e4_relay_requested() ||
                !ch5_matches(read_rt(E4_CH5_CONTROL), E4_CH5_ACTIVE | E4_CH5_REQUEST))
                return AX05A_NOT_READY;
        } else if (e4.state != E4_RELAY_ON || (mbdl4_status() & 127u) != 49u) return AX05A_NOT_READY;
        e4.flags |= E4_CONTACT;
        return AX05A_ACCEPTED;
    case AX05A_SERVO: {
        const bool enabled = e4.state == E4_DRIVE_ENABLED;
        if (req->mode < AX05A_CURRENT || req->mode > AX05A_ALIGNMENT || req->id_a ||
            req->iq_a || req->position_mm || req->speed_mm_s || req->fine_phase_rad)
            return AX05A_BAD_REQUEST;
        if (!safety.armed || safety.stop_pending || e4.wait || !(e4.flags & E4_CONTACT) ||
            !(e4.flags & E4_BUS_VALID) || !e4_start_feedback() ||
            (!enabled && e4.state != E4_RELAY_ON && e4.state != E4_READY) ||
            (mbdl4_status() & 127u) != (enabled ? 51u : 49u) ||
            !e4_mode_ready(aligned ? req->mode : AX05A_ALIGNMENT)) return AX05A_NOT_READY;
        e4_forget_selection();
        selected.online_mode = req->mode;
        *revision = selected.online_revision = confirmed_revision = next_revision();
        selection_confirmed = have_selection = true;
        e4.flags |= E4_SERVO;
        e4.ptp = (E4Ptp){0};
        e4.arrival_revision = drive.ptp_revision = 0;
        if (!enabled) {
            Ax04bCommand c = stopped_command();
            c.relcon = c.encon = true;
            c.oe_disable = false;
            publish_command(&c);
        }
        e4.target = 3;
        e4.wait = 1;
        return AX05A_ACCEPTED;
    }
    case AX05A_HALT:
        if (e4.state != E4_RUN || e4.wait ||
            (selected.online_mode != AX05A_SPEED && selected.online_mode != AX05A_POSITION))
            return AX05A_NOT_READY;
        e4.flags |= E4_HALTING;
        e4_exit(true);
        return AX05A_ACCEPTED;
    case AX05A_PWM_OFF:
        if (e4.state != E4_RUN || e4.wait) return AX05A_NOT_READY;
        e4_exit(true);
        e4.flags |= E4_PWM_ONLY;
        return AX05A_ACCEPTED;
    case AX05A_PAUSE:
        if (e4.state == E4_STOPPING && (e4.flags & E4_HALTING)) {
            e4_forget_selection();
            e4.flags &= ~E4_HALTING;
            return AX05A_ACCEPTED;
        }
        if ((e4.state != E4_RUN && e4.state != E4_DRIVE_ENABLED && e4.state != E4_ALIGNMENT) || e4.wait)
            return AX05A_NOT_READY;
        e4_exit(true);
        return AX05A_ACCEPTED;
    case AX05A_END: {
        if (e4.state == E4_FAULT) return AX05A_STOP_FIRST;
        if (e4.state == E4_STOPPING) {
            if (e4.flags & E4_HALTING) e4_forget_selection();
            e4.flags &= ~(E4_HOLD | E4_HALTING | E4_PWM_ONLY);
            return AX05A_ACCEPTED;
        }
        /* P0 stage 7 is not proof of motion. Even after its first P300
         * the PWM gate may still be low. A new reference cannot cancel
         * that edge in time: use the asynchronous PL stop path now. */
        const uint32_t actual = mbdl4_status() & 15u;
        if (safety.armed && drive.sent == 7 && actual != 15u) {
            const bool starting = e4.wait && e4.target == 7;
            revoke_permission(starting ? AX04B_STOP_REQUEST : AX04B_STOP_STAGE,
                              status, &command_slots[active_command]);
        } else if (!safety.armed || !drive.sent ||
                   (drive.sent > drive.adopted && (actual & 7u) < drive.sent)) {
            revoke_permission(AX04B_STOP_REQUEST, status, &command_slots[active_command]);
        } else e4_exit(false);
        return AX05A_ACCEPTED;
    }
    default:
        return AX05A_BAD_REQUEST;
    }
}

/* Validate before the common AX05A ticket and range checks. */
static bool e4_allowed(const Ax05aRequest *req)
{
    if (e4.wait || safety.stop_pending || e4.state == E4_STOPPING) return false;
    const bool can_select = e4.state == E4_PRECHARGE || e4.state == E4_ARMED ||
        e4.state == E4_RELAY_ON || e4.state == E4_READY;
    switch (req->action) {
    case AX05A_REFERENCE:
        return e4_feedback_only() && (e4.flags & E4_CALIBRATED);
    case AX05A_SELECT:
        return can_select && e4_mode_ready(req->mode) &&
            (req->mode != AX05A_POSITION || req->position_mm == 0);
    case AX05A_CONFIRM:
        return can_select && e4_mode_ready(selected.online_mode);
    case AX05A_RELAY:
        return e4.state == E4_ARMED && travel_allowed(AX05A_ALIGNMENT, last_feedback.raw_count) &&
            (e4.flags & E4_BUS_VALID) && e4_start_feedback();
    case AX05A_ENABLE:
        return (e4.flags & E4_CONTACT) && e4_start_feedback() &&
            (e4.state == E4_RELAY_ON || e4.state == E4_READY) && e4_mode_ready(selected.online_mode);
    case AX05A_START:
    case AX05A_ALIGN_START:
        return e4.state == E4_DRIVE_ENABLED && e4_start_feedback() &&
            e4_mode_ready(selected.online_mode);
    case AX05A_PTP:
        if (req->mode != AX05A_POSITION) return false;
        /* fall through */
    case AX05A_SETPOINT:
        return e4.state == E4_RUN && !ptp_active();
    case AX05A_ALIGN_RESET:
    case AX05A_PI_RESET:
        return e4.state == E4_FEEDBACK;
    default:
        return false;
    }
}

static void e4_accepted(Ax05aAction action)
{
    if (action == AX05A_RELAY) {
        e4.flags &= ~E4_PRECHARGE_REMINDER;
        e4.flags |= E4_PRECHARGED;
    }
    if (action == AX05A_RELAY || action == AX05A_ENABLE ||
             action == AX05A_ALIGN_START || action == AX05A_START) {
        e4.target = action == AX05A_RELAY ? 1 : action == AX05A_ENABLE ? 3 : 7;
        e4.wait = 1;
    }
}
