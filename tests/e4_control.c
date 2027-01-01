/* Feed the production IRQ, generated ERT and foreground command APIs.
 * The host shim supplies samples, AXI receipts and the PL stage readback.
 * No action or feedback in this file is compiled into the onboard build. */
#ifndef E4_SCENARIO
#error offline fixture only
#endif
#include "../verification/experiment/ax04b/test_r5_runtime.c"

static bool verbose, relay_required, no_bus, missing_cal, bad_sum, bad_mask;
static uint32_t revision;
static bool recovering, retry, deny_start, reject_config, crossing;
static Ax05aMode mode;
static const char *feedback_case;
static bool formal_sum;
static unsigned positive_states, negative_states;

static unsigned injected;

static StopReason fixture_measure(const Ax04bModelResult *result, StopReason trip)
{
    if (!injected) return e4_measure(result, trip);
    Ax04bModelResult row = *result;
    if (injected & 32) row.speed_mm_s = (injected & 64 ? -1 : 1) * (injected & 128 ? 1.2 : 1);
    if (injected & 256) row.speed_valid = false;
    if (injected & 2) row.speed_mm_s = -1.2;
    if (injected & 4) row.speed_ref_mm_s = 1.3;
    if (injected & 8) row.value[0] = 0.125;
    if (injected & 16) row.value[1] = -0.25;
    return e4_measure(&row, trip);
}

static void advance_frames(unsigned n)
{
    static unsigned previous = ~0u, prior_align = 0u;
    for (unsigned k = 0; k < n; ++k) {
        if (safety.armed && host_frames < 4200) t11_status_received();
        if (formal_sum && (e4.flags & E4_CALIBRATED)) {
            /* Opposite signs on the first two frames of each state, then
             * sustained blocks. Only calibration validates the sum. */
            const unsigned state = 1u << e4.state;
            const bool negative = (positive_states & state) &&
                (!(negative_states & state) || (counters.frames & 128u));
            if (negative) negative_states |= state;
            else positive_states |= state;
            simulated_e4.sum = negative ? (uint32_t)-2516582 : 2097152u;
            if (test_peak == 0x80000000u) test_peak |= 838861u << 4;
        }
        frame(true);
        if (relay_required && !(simulated_drive & 1u)) {
            printf("failure frame=%u first=%u flags=%u state=%u step=%u timing=%u stages=%u ver=%u align=%u done=%u\n",
                   counters.frames, e4.first_reason, latest.flags, e4.state, e4.step, e4.align_frames,
                   alignment_stages, drive.version, latest.alignment_state, latest.alignment_done);
            abort();
        }
        const unsigned key = (e4.state << 16) | (e4.step << 8) | (simulated_drive & 15u) |
            (pl.io_enable << 4);
        if (key != previous && verbose) {
            printf("frame=%u state=%u step=%u CTRL=%u REL=%u EN=%u PWM_EN=%u stage=%u peak=%u speed=%d\n",
                counters.frames, e4.state, e4.step, pl.io_enable, simulated_drive & 1u,
                (simulated_drive >> 1) & 1u, (simulated_drive >> 3) & 1u, simulated_drive & 7u,
                drive.peak, um_s(drive.speed));
        }
        if (verbose && latest.alignment_state && (prior_align != latest.alignment_state ||
            (e4.state == E4_ALIGNMENT && e4.align_frames == MC_ALIGN_N - MC_PROBE_QUIET)))
            printf("ALIGN frame=%u state=%u Id_ref=%g Iq_ref=%g fixed_angle=%u offered=%u applied=%u\n",
                   counters.frames, latest.alignment_state, (int32_t)pl.offered_id * 0x1p-24,
                   (int32_t)pl.offered_iq * 0x1p-24, !!(pl.offered_flags & AX04B_FIXED_ANGLE),
                   latest.offered_version, latest.applied_version);
        prior_align = latest.alignment_state;
        previous = key;
    }
}

static Ax05aReply act(Ax05aAction action, double x, double v)
{
    return motor_control_submit((Ax05aRequest){
        .schema = AX05A_SCHEMA, .action = action, .mode = mode, .selected_revision = revision,
        .position_mm = x, .speed_mm_s = v
    });
}

static void ok(Ax05aAction action)
{
    Ax05aReply reply = act(action, 0, 0);
    if (reply.decision != AX05A_ACCEPTED)
        printf("FAILED action=%u decision=%u state=%u step=%u wait=%u reason=%u drive=%u flags=%x\n",
               action, reply.decision, e4.state, e4.step, e4.wait, e4.first_reason, simulated_drive, e4.flags);
    assert(reply.decision == AX05A_ACCEPTED);
}

static void selection(Ax05aMode selected_mode, double speed)
{
    mode = selected_mode;
    const Ax05aReply reply = act(AX05A_SELECT, 0, speed);
    assert(reply.decision == AX05A_ACCEPTED);
    revision = reply.accepted_revision;
    ok(AX05A_CONFIRM);
}

static void adc_snapshot(uint32_t config, uint32_t zero)
{
    observation_seq = pl.feedback.sequence;
    observation[0] = AN706_DIAG_IDENT;
    observation[1] = AN706_DIAG_SCHEMA;
    /* Valid raw sample and three phases. CH4 is optional. A negative
     * CH5 residual is clipped to 0 by PL with its valid bit clear. */
    observation[2] = no_bus ? 0xe7u : 0xffu;
    observation[3] = pl.feedback.id;
    observation[4] = (uint32_t)pl.feedback.tick;
    observation[5] = (uint32_t)(pl.feedback.tick >> 32);
    observation[38] = drive.bus_bias;
    observation[23] = zero ? 1024u : 0;
    observation[15] = simulated_e4.sum;
    observation[16] = (int32_t)simulated_e4.sum < 0 ? UINT32_MAX : 0;
    observation[26] = drive.expected_enable << 15;
    for (unsigned i = 0; i < AN706_LANES; ++i)
        observation[i < 2u ? 39u + i : 75u + i] = observation[17u + i] = (i < 3 && zero) ? zero : i == 4 ? e4.bus_version : config;
}

static Ax05aReply reset_request(uint32_t fault, uint32_t epoch)
{
    return motor_control_submit((Ax05aRequest){.schema=AX05A_SCHEMA, .action=AX05A_CAUSE_CLEARED,
        .mode=AX05A_IDLE, .selected_revision=epoch, .position_mm=fault});
}

static void calibrate(void)
{
    pl.feedback.quality = 0x81u;
    pl.status |= AX04B_LIVE_INVALID;  /* 0 V bus, FOC veto throughout calibration */
    pl.feedback.fault = 0;
    advance_frames(2);
    assert(motor_control_qep_feedback_enable());
    if (!(e4.flags & E4_REOPEN)) {
        pl.feedback.fault = 13u;
        advance_frames(110);
        const uint32_t token = e4.reset_epoch;
        assert(e4.reset_fault == 13u && token);
        assert(reset_request(13, token).decision == AX05A_ACCEPTED);
        assert((e4.flags & (E4_RESET_ACCEPTED | E4_RESET_SPENT)) ==
               (E4_RESET_ACCEPTED | E4_RESET_SPENT));
        assert(reset_request(13, token).decision != AX05A_ACCEPTED);
    }
    pl.feedback.fault = 8u;
    advance_frames(110);
    int32_t biases[5] = {0}, gains[5] = {MC_I_Q24, MC_I_Q24, MC_I_Q24, MC_DC_Q24, 0};
    const uint32_t channels = no_bus ? 7u : 15u;
    const uint32_t base_flags = channels << 10;
    if (no_bus) gains[3] = 0;
    assert(!ax05a_an706_configure(24, channels, biases, gains));
    ok(AX05A_LAMP);
    const uint32_t cfg = retry ? 34 : 24;
    /* Wrong polarity on even one phase must not reach the PL. */
    for (unsigned i = 0; i < 3; ++i) {
        assert(!ax05a_an706_configure(cfg, channels, biases, gains));
        gains[i] = -(int32_t)MC_I_Q24;
    }
    assert(ax05a_an706_configure(cfg, channels, biases, gains));
    for (unsigned i = 0; i < 3; ++i)
        assert((int32_t)an706_shadow[5 + i] == -(int32_t)MC_I_Q24);
    assert(an706_shadow[8] == (uint32_t)gains[3] && !an706_shadow[9]);
    if (retry) {
        simulated_e4.aux ^= 2;  /* unacknowledged IRQ from previous transaction */
        simulated_e4.flags = 0x100u;
        advance_frames(1);
        assert(drive.config_pending && !e4.first_reason);
        simulated_e4.aux ^= 2;
    }
    if (reject_config) {
        simulated_e4.flags = 0x200u;
        advance_frames(1);
        return;
    }
    assert(!ax05a_an706_configure(29, channels, biases, gains));
    assert(!ax05a_an706_calibration(8, 0));
    simulated_e4.flags = base_flags | 7u;
    pl.feedback.calibration_version = cfg;
    advance_frames(2);
    adc_snapshot(cfg, 0);
    for (unsigned i = 12; i <= 16; ++i) {
        observation[2] |= 1u << i;
        assert(!ax05a_an706_calibration(2, cfg + 1));
        observation[2] &= ~(1u << i);
    }
    assert(ax05a_an706_calibration(2, cfg + 1));
    if (deny_start) {
        simulated_e4.flags = base_flags | 0x100u;
        advance_frames(1);
        return;
    }
    simulated_e4.flags = base_flags | 16u;
    advance_frames(1024);
    assert(e4.state == E4_CALIBRATION && drive.cal_age == 1024);
    if (recovering && !retry) {
        advance_frames(E4_CAL_WINDOW - 1025);
        simulated_e4.flags = base_flags | 0x100u;  /* PL timeout at slot 2048 */
        advance_frames(1);
        return;
    }
    if (missing_cal) {
        advance_frames(E4_CAL_WINDOW - 1024);
        assert(e4.state == E4_CALIBRATION && drive.cal_age == E4_CAL_WINDOW);
        advance_frames(1);
        assert(e4.state == E4_FAULT && e4.first_reason == AX04B_STOP_CAL &&
               !pl.io_enable && !referenced && !safety.armed);
        return;
    }
    simulated_e4.flags = (1024u << 16) | base_flags | 0x27u;
    pl.feedback.calibration_version = cfg + 1;
    simulated_drive |= 32;
    if (formal_sum) simulated_e4.sum = 1677721;  /* last Q24 count below 100 mA */
    if (bad_mask || bad_sum) {
        if (bad_mask) simulated_e4.flags ^= 8u << 10;
        if (bad_sum) simulated_e4.sum = 1677722u;  /* first Q24 count above 100 mA */
        advance_frames(1);
        assert(e4.first_reason == (bad_mask ? AX04B_STOP_CONFIG : AX04B_STOP_CAL));
        assert(e4.first_state == E4_CALIBRATION && !(e4.flags & E4_CALIBRATED));
        assert(e4.first_detail == (bad_mask ? E4_MASK : E4_SUM_LIMIT));
        if (bad_sum) assert(e4.first_sum_valid && e4.first_sum_q24 == (int32_t)simulated_e4.sum);
        assert(!pl.io_enable && !pl.clears && !pl.arms);
        return;
    }
    advance_frames(2);
    assert(e4.flags & E4_CALIBRATED);
    if (feedback_case) return;
    if (retry) {
        adc_snapshot(cfg, cfg+1);
        assert(e4.cal_version == cfg+1 && e4_snapshot_matches(true) && !e4.first_reason);
        return;
    }
    adc_snapshot(24, 26);
    assert(act(AX05A_REFERENCE, 0, 0).decision != AX05A_ACCEPTED);
    adc_snapshot(24, 25);
    ok(AX05A_REFERENCE);
    assert(referenced && !aligned && simulated_e4.bus == 0u);
    assert(!ax04b_current_qualified(&last_feedback));
    assert(e4.state == E4_FEEDBACK && !drive.precharge_age);
    assert(act(AX05A_PREPARE, 0, 0).decision != AX05A_ACCEPTED);
    if (no_bus) return;
    assert(!ax05a_an706_bus(26, channels | 16u, 0, 0));
    assert(!ax05a_an706_bus(26, channels | 16u, 0, -1));
    assert(!ax05a_an706_bus(25, channels | 16u, 0, MC_U_Q24));
    observation[34]++;
    assert(!ax05a_an706_bus(26, channels | 16u, 0, MC_U_Q24));
    observation[34]--;
    assert(ax05a_an706_bus(26, channels | 16u, crossing ? 0x648000 : 0, MC_U_Q24));
    if (crossing) simulated_e4.bus = MC_U_Q24 / 2;
    printf("CH5 nominal=%u, zero/negative slopes rejected\n", MC_U_Q24);
    assert(!ax05a_an706_calibration(8, 0));
    assert(!ax05a_an706_bus(27, channels, 0, 0));
    pl.feedback.config_version = 26;
    simulated_e4.flags |= (16u << 10) | 8u;
    advance_frames(2);
    adc_snapshot(24, 25);
    revision = 26;
    observation[38]++;
    assert(act(AX05A_PREPARE, 0, 0).decision != AX05A_ACCEPTED);
    observation[38]--;
    ok(AX05A_PREPARE);
    Ax05aSample sample;
    assert(ax05a_read_sample(&sample) && sample.current_valid && sample.an706.vdc_v == 0.0 &&
           !sample.an706.foc_vdc_valid && sample.an706.cal_samples == 1024);
    assert(!!(sample.an706.valid_mask & 16u) == !no_bus && !!(e4.flags & E4_BUS_VALID) == !no_bus);
    selection(AX05A_ALIGNMENT, 0);
    assert(act(AX05A_CLEAR, 0, 0).decision != AX05A_ACCEPTED);
}

static void ch5_frames(unsigned n)
{
    const uint32_t irq = counters.frames, ack = pl.acknowledgments, attempts = pl.commits;
    const uint32_t relay = e4.target;
    advance_frames(n);
    printf("CH5 relay=%u quality=%#x IRQ=%u ACK=%u COMMIT attempts=%u rejects=%u reason=%u\n",
           relay, pl.feedback.quality, counters.frames - irq, pl.acknowledgments - ack,
           pl.commits - attempts, counters.rejected, e4.first_reason);
    assert(counters.frames - irq == n && pl.acknowledgments - ack == n && pl.commits == attempts);
    assert(!e4.first_reason && (e4.flags & E4_CH5_MODE) && (simulated_drive & 0x5fu) == relay);
}

static void ch5_valid_bus(void)
{
    /* 7965 counts with B16 = 100.5 counts and G24 = 51202, near 24 V. */
    const uint64_t delta = (7965u << 16) - an706_shadow[4];
    simulated_e4.bus = (uint32_t)((delta * simulated_e4.active_gain) >> 16);
    simulated_e4.flags |= 8u;
    pl.feedback.quality = 0x8fu;
    pl.status &= ~AX04B_LIVE_INVALID;
}

/* Before the first qualified CLEAR, PL may still hold the preceding fault.
 * The overcurrent decision is made against the current R5F IRQ sample. */
static void unarmed_current(const char *name)
{
    const bool old_id = !strcmp(name, "feedback-old-id");
    const bool old_peak = !strcmp(name, "feedback-old-peak");
    const bool other_reason = !strcmp(name, "feedback-old-reason");
    const bool bad_version = !strcmp(name, "feedback-bad-version");
    const bool matched = !(old_id || old_peak || other_reason || bad_version);
    const uint32_t id = pl.feedback.id + AX04B_ID_STEP;
    const uint32_t before = e4.state, target = e4.target, acks = pl.acknowledgments;
    assert(!safety.armed && !pl.arms && !pl.clears && (e4.flags & E4_CALIBRATED));
    assert(before == E4_FEEDBACK || before == E4_PRECHARGE);
    const uint32_t phase = target ? 3u : 2u;
    test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
    simulated_e4.sum = target ? MC_TRIP_Q24 : 0u - MC_TRIP_Q24;
    if (old_id) {
        assert(simulated_e4.trip == 1u && simulated_e4.trip_id != id && simulated_e4.peak == MC_TRIP_Q24);
    } else {
        simulated_e4.trip = other_reason ? 2u : 1u;
        simulated_e4.trip_id = id;
        simulated_e4.peak = MC_TRIP_Q24 + old_peak;
        simulated_e4.trip_phase = 0x700u | phase;
        simulated_e4.trip_signed = target ? simulated_e4.peak : 0u - simulated_e4.peak;
        simulated_e4.trip_samples[phase - 1] = simulated_e4.trip_signed;
    }
    if (bad_version) ++pl.feedback.calibration_version;
    advance_frames(1);
    assert(e4.state == E4_FAULT && e4.first_state == before && !pl.io_enable && !(simulated_drive & 15u));
    assert(pl.acknowledgments == acks + 1 && e4.first_target == target && e4.first_sample == id);
    assert(e4.first_reason == (bad_version ? AX04B_STOP_CONFIG : AX04B_STOP_PHASE_CURRENT));
    assert(e4.first_peak_q24 == MC_TRIP_Q24 && e4.first_i_limit_q24 == MC_TRIP_Q24);
    assert(e4.first_phase == (matched ? phase : 0u));
    assert(e4.first_signed_q24 == (matched ? (int32_t)simulated_e4.trip_signed : 0));
    test_peak = 0x80000000u;
    simulated_e4.sum = 0;
    ok(AX05A_STOP);
    advance_frames(PS_HISTORY + 1u);
    e4_fault_poll();
    Ax05aSample fault;
    assert(e4.first_sample == id && e4.first_phase == (matched ? phase : 0u));
    assert(e4_fault_read(id, &fault) == matched);
    if (matched) {
        assert(fault.tick == UINT64_MAX && fault.groups == AX05A_ADC && fault.current_valid);
        assert(target ? fault.ic_a == 1.5 : fault.ib_a == -1.5);
    }
    printf("Unarmed %s id=%u phase=%u signed=%d peak=%u PL=%u/%u/%u target=%u\n",
           name, id, e4.first_phase, e4.first_signed_q24, e4.first_peak_q24,
           simulated_e4.trip, simulated_e4.trip_id, simulated_e4.peak, target);
}

static void feedback_checks(const char *name)
{
    for (int i = 0; i < 100; ++i) {
        simulated_e4.sum = i & 1 ? 3355443u : (uint32_t)-1845494;
        advance_frames(1);
        assert(e4.state == E4_FEEDBACK && (e4.flags & E4_CALIBRATED) && pl.io_enable);
    }
    adc_snapshot(24, 25);
    assert(e4_snapshot_matches(true));
    if (!strcmp(name, "feedback-current") || !strncmp(name, "feedback-old-", 13) ||
        !strcmp(name, "feedback-bad-version")) {
        if (!strcmp(name, "feedback-old-id")) {
            unarmed_current("feedback-current");
            ok(AX05A_ACK_FAULT); /* clears software only */
            retry = true;
            calibrate();
        }
        unarmed_current(name);
        return;
    }
    if (!strcmp(name, "feedback-recal")) {
        /* A new zeroing transaction must evaluate its own result, once. */
        const int32_t neg = -(int32_t)MC_I_Q24;
        const int32_t biases[5] = {0}, gains[5] = {neg, neg, neg, MC_DC_Q24, 0};
        assert(ax05a_an706_configure(34, 15, biases, gains));
        simulated_e4.flags = (15u << 10) | 7u;
        pl.feedback.calibration_version = 34;
        advance_frames(2);
        adc_snapshot(34, 0);
        assert(ax05a_an706_calibration(2, 35));
        simulated_e4.flags = (15u << 10) | 16u;
        advance_frames(1024);
        assert(!e4.first_reason && e4.state == E4_CALIBRATION);
        simulated_e4.sum = (uint32_t)-1677722;  /* first negative Q24 count beyond 100 mA */
        simulated_e4.flags = (1024u << 16) | (15u << 10) | 0x27u;
        pl.feedback.calibration_version = 35;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_CAL && e4.first_detail == E4_SUM_LIMIT &&
               e4.first_sum_valid && e4.first_sum_q24 == -1677722 && e4.first_cal_version == 35);
        return;
    }
    if (!strcmp(name, "feedback-torn")) {
        revoke_permission(AX04B_STOP_SNAPSHOT, pl.status, &command_slots[active_command]);
        assert(e4.first_reason == AX04B_STOP_SNAPSHOT && !e4.first_sum_valid &&
               !e4.first_speed_valid && !e4.first_current_valid && !e4.first_sample_flags);
        return;
    }
    if (!strcmp(name, "feedback-invalid")) {
        simulated_e4.flags &= ~1u;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_PHASE_SAMPLE && e4.first_detail == E4_PHASE_FLAGS &&
               e4.first_state == E4_FEEDBACK && !e4.first_sum_valid && !pl.io_enable);
        return;
    }
    if (!strcmp(name, "feedback-version")) {
        ++pl.feedback.calibration_version;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_CONFIG && e4.first_detail == E4_PHASE_VERSION &&
               e4.first_cal_version == 26 && !pl.io_enable);
        return;
    }
    if (!strcmp(name, "feedback-gain")) {
        assert(ax05a_an706_bus(26, 31, 0, 51202));
        advance_frames(1);  /* Pending slot may still carry the prior version. */
        assert(e4.bus_pending && !e4.first_reason);
        pl.feedback.config_version = 26;
        simulated_e4.flags |= (16u << 10) | 8u;
        simulated_e4.active_gain = 51200;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_CONFIG && e4.first_detail == E4_GAIN_MISMATCH &&
               e4.bus_gain_q24 == 51200 && !(e4.flags & E4_BUS_VALID) && !pl.io_enable);
        return;
    }
    if (!strcmp(name, "feedback-sum")) {
        assert(ax05a_an706_bus(26, 31, 0, 51198));
        pl.feedback.config_version = 26;
        simulated_e4.flags |= (16u << 10) | 8u;
        advance_frames(25);
        adc_snapshot(24, 25);
        assert(e4.bus_gain_q24 == 51198 && e4.bus_sample && (e4.flags & E4_BUS_VALID));
        assert(ax05a_an706_bus(27, 15, 0, 0));
        pl.feedback.config_version = 27;
        simulated_e4.flags &= ~((16u << 10) | 8u);
        advance_frames(25);
        assert(!e4.bus_gain_q24 && !e4.bus_pending && !(e4.flags & E4_BUS_VALID) && (e4.flags & E4_CALIBRATED));
        return;
    }
    const bool reject = !strcmp(name, "ch5-exit-reject"), ramp = !strcmp(name, "ch5-ramp");
    const bool reentry = reject || !strcmp(name, "ch5-reentry");
    if (reentry || ramp) {
        const uint32_t attempts = pl.commits;
        assert(ax05a_an706_bus(26, 31, 0x648000, 51202));
        pl.feedback.config_version = 26;
        simulated_e4.flags |= 16u << 10;
        if (reentry) ch5_valid_bus();
        advance_frames(2);
        adc_snapshot(24, 25);
        if (ramp) observation[2] &= ~16u;
        assert(e4.bus_gain_q24 == 51202 && e4.bus_version == 26 && !e4.bus_pending);
        assert(!!(e4.flags & E4_BUS_VALID) == reentry && pl.commits - attempts == (reentry ? 2u : 0u));
    } else assert(!e4.bus_version);
    ok(AX05A_CH5_ENTER);
    ch5_frames(2);
    assert(!referenced && !safety.armed);
    assert(!(e4.flags & E4_PRECHARGED) && e4.cal_version == 25u);
    revision = 0;
    assert(act(AX05A_CH5_RELAY, 0, 0).decision == AX05A_NOT_READY);
    revision = e4.cal_version - 1u;
    assert(act(AX05A_CH5_RELAY, 0, 0).decision == AX05A_NOT_READY);
    assert(act(AX05A_CONTACT, 0, 0).decision != AX05A_ACCEPTED);
    assert(read_rt(E4_CH5_CONTROL) == 1u && !simulated_e4.permission_writes && !simulated_e4.relay_writes);
    assert(!(simulated_drive & 0x5fu) && !e4.target);
    revision = e4.cal_version;
    if (!strcmp(name, "ch5-denied")) {
        simulated_e4.deny_permission = true;
        assert(act(AX05A_CH5_RELAY, 0, 0).decision == AX05A_PL_DENIED);
        assert(simulated_e4.permission_writes == 1u && !simulated_e4.relay_writes);
        assert(!read_rt(E4_CH5_CONTROL) && e4.first_reason == AX04B_STOP_STAGE && !pl.io_enable);
        return;
    }
    ok(AX05A_CH5_RELAY);
    assert(simulated_e4.permission_read == 5u && read_rt(E4_CH5_CONTROL) == 15u);
    if (!strcmp(name, "ch5-current")) {
        unarmed_current(name);
        return;
    }
    assert((e4.flags & E4_PRECHARGED) && !(e4.flags & E4_CONTACT));
    assert(act(AX05A_CH5_RELAY, 0, 0).decision == AX05A_NOT_READY);
    assert(simulated_e4.permission_writes == 1u && simulated_e4.relay_writes == 1u);
    ok(AX05A_CONTACT);
    const Ax05aAction denied[] = {AX05A_ARM_MBDL4, AX05A_PREPARE, AX05A_RELAY,
        AX05A_ENABLE, AX05A_ALIGN_START, AX05A_SELECT, AX05A_START, AX05A_SETPOINT};
    for (unsigned i = 0; i < sizeof(denied)/sizeof(*denied); ++i)
        assert(act(denied[i], 0, 0).decision != AX05A_ACCEPTED);
    ch5_frames(50);
    if (ramp) {
        ch5_valid_bus();
        ch5_frames(50);
        assert(e4.flags & E4_BUS_VALID);
    }
    assert((simulated_drive & 0x5fu) == 1 && !safety.armed && !pl.arms && !pl.clears);
    assert(!ax05a_an706_bus(26, 31, 0, MC_U_Q24));
    t11_status_received();
    assert(host_frames == HOST_FRAMES);
    if (reentry || !strcmp(name, "ch5-relay")) {
        const uint32_t attempts = pl.commits;
        ok(AX05A_CH5_EXIT);
        advance_frames(2);
        assert(e4.state == E4_FEEDBACK && (e4.flags & E4_CALIBRATED) && e4.cal_version == 25);
        assert(!(e4.flags & (E4_CONTACT | E4_PRECHARGED | E4_CH5_MODE)) && pl.io_enable);
        assert(!read_rt(E4_CH5_CONTROL));
        adc_snapshot(24, 25);
        if (reentry) {
            assert(pl.commits == attempts + 2 && pl.result == AX04B_COMMIT_ACCEPTED);
            assert(e4.bus_version == 26 && e4.bus_gain_q24 == 51202 && drive.bus_bias == 0x648000);
            assert(e4_snapshot_matches(true));
            printf("CH5 exit: cal=%u bus=%u G24=%d B16=%d COMMIT accepted=%u\n",
                   e4.cal_version, e4.bus_version, e4.bus_gain_q24, drive.bus_bias, pl.commits - attempts);
        }
        ok(AX05A_CH5_ENTER);
        ch5_frames(2);
        assert(read_rt(E4_CH5_CONTROL) == 1u && !(e4.flags & E4_PRECHARGED));
        assert(!e4.target && !host_frames && simulated_e4.permission_writes == 1u);
        if (reentry) {
            ok(AX05A_CH5_RELAY);
            ch5_frames(2);
            assert(e4.target == 1 && !safety.armed && !(e4.flags & E4_CONTACT));
        }
        ok(AX05A_CH5_EXIT);
        if (reject) {
            pl.reject_next = AX04B_COMMIT_SAFETY;
            advance_frames(1);
            assert(pl.commits == attempts + 3 && e4.first_reason == AX04B_STOP_COMMIT && !pl.io_enable);
            printf("CH5 exit: 2 accepted, forced rejection outside mode reason=%u\n", e4.first_reason);
            return;
        }
    } else if (!strcmp(name, "ch5-stop")) {
        ok(AX05A_STOP);
        assert(!pl.io_enable && e4.state == E4_STOP);
    } else if (ramp || !strcmp(name, "ch5-fault")) {
        pl.feedback.fault = 14u;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_FEEDBACK && e4.first_fault == 14u && !pl.io_enable);
    } else if (!strcmp(name, "ch5-loss")) {
        write_rt(E4_CH5_PERMISSION, 0u);
        assert(read_rt(E4_CH5_CONTROL) == 1u && !(simulated_drive & 0x5fu));
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_BUS && (e4.first_flags & E4_CH5_MODE));
    } else {
        advance_frames(HOST_FRAMES);
        assert(e4.first_reason == AX04B_STOP_HOST_TIMEOUT && !pl.io_enable);
    }
    if (e4.first_reason) assert(e4.first_target == 1 && e4.first_stage == 1);
    assert(!e4.target && !(simulated_drive & 0x5fu) && !host_frames);
    assert(!read_rt(E4_CH5_CONTROL) && !(e4.flags & (E4_CH5_MODE | E4_PRECHARGED | E4_CONTACT)));
    printf("CH5 MMIO 0xd0 = 1 (rev 0/24 refused), %u (rev 25, 0xd8=1), 15 (REL only), 0 (%s)\n",
           simulated_e4.permission_read, name);
}

static void arm_idle(void)
{
    assert(feedback_safe && !(e4.flags & E4_PRECHARGED));
    ok(AX05A_CLEAR);
    advance_frames(2);
    assert(safety.clear_confirmed);
    ok(AX05A_ARM_MBDL4);
    advance_frames(3);
    assert(e4.state == E4_ARMED && !e4.wait && (simulated_drive & 127u) == 48u &&
           !e4.target && !(e4.flags & E4_PRECHARGED));
}

/* Mirror the d4 FOC qualification, independent of the Studio reference. */
static void bus_frame(unsigned volts)
{
    simulated_e4.bus = volts << 24;
    if (!volts) simulated_e4.flags &= ~8u;
    pl.feedback.quality = volts >= 12 && volts <= 60 ? 0x8fu : 0x81u;
    pl.status &= ~AX04B_LIVE_INVALID; /* exercise R5 even without the earlier PL veto */
    advance_frames(1);
}

static void bus_fault(const char *name)
{
    unsigned volts = strstr(name, "under") ? 11 : strstr(name, "over") ? 61 : 0;
    bus_frame(volts);
    assert(e4.first_reason == (volts ? AX04B_STOP_MEASUREMENT : AX04B_STOP_BUS));
    assert(e4.state == E4_FAULT && !safety.armed && !pl.io_enable && !(simulated_drive & 15u));
    assert(act(AX05A_ENABLE, 0, 0).decision != AX05A_ACCEPTED);
    printf("PASS %s V=%u reason=%u outputs=0\n", name, volts, e4.first_reason);
}

static void enable_alignment(void)
{
    bus_frame(48);
    arm_idle();
    assert(act(AX05A_ENABLE, 0, 0).decision != AX05A_ACCEPTED);
    ok(AX05A_RELAY);
    assert((e4.flags & E4_PRECHARGED) && e4.target == 1);
    advance_frames(3);
    assert(e4.state == E4_RELAY_ON && !aligned && (simulated_drive & 127u) == 49u);
    assert(act(AX05A_ENABLE, 0, 0).decision != AX05A_ACCEPTED);
    ok(AX05A_CONTACT);
    ok(AX05A_ENABLE);
    advance_frames(3);
    assert(e4.state == E4_DRIVE_ENABLED);
    assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
}

static void startup(void)
{
    enable_alignment();
    ok(AX05A_ALIGN_START);
    assert(!speed_trip_limit());
    advance_frames(3);
    assert(e4.state == E4_ALIGNMENT);
}

/* Real ERT, supervisor and synthetic PL receipts. Disturb the very next
 * receipt at entry, final HOLD, DROP and pending DONE respectively. */
static void alignment_guard(const char *name)
{
    const unsigned pulse = MC_PROBE_P0 + MC_PROBE_WIDTH / 2, period = MC_PROBE_PERIOD;
    const unsigned cuts[] = {MC_PROBE_P0 / 2, period + pulse, 2*period, 3*period,
                             4*period + pulse, 5*period + pulse, MC_ALIGN_N - 1,
                             pulse, 2*period + pulse, 3*period + pulse};
    const unsigned stage[] = {1, 2, 2, 2, 3, 3, 4, 1, 2, 2};
    const unsigned cut = (unsigned)(name[6] - '0');
    const char *event = name + 8;
    assert(cut < 10 && name[7] == '-');
    startup();
    advance_frames(cuts[cut] - e4.align_frames);
    assert(e4.state == E4_ALIGNMENT && safety.armed && !aligned);
    assert(latest.alignment_state == stage[cut] && pending_done == (cut == 6));
    if (cut>=7) assert(pl.offered_id || pl.offered_iq);
    const uint32_t ack_before = pl.acknowledgments;
    StopReason reason = AX04B_STOP_NONE;
    if (!strcmp(event, "stop")) ok(AX05A_STOP);
    else if (!strcmp(event, "disconnect")) mbdl4_disconnected();
    else if (!strcmp(event, "feedback")) {
        pl.feedback.quality &= ~AX04B_ENCODER_READY;
        reason = AX04B_STOP_MEASUREMENT;
    } else if (!strcmp(event, "travel")) {
        /* Absolute boundary, including slots starting below zero. */
        fixture_locked = true;
        pl.feedback.raw_count = simulated_zero + MC_X_COUNT;
        reason = AX04B_STOP_TRAVEL;
    } else if (!strcmp(event, "current")) {
        test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
        reason = AX04B_STOP_PHASE_CURRENT;
    } else if (!strcmp(event, "overrun")) {
        ++fixture_overruns;
        reason = AX04B_STOP_OVERRUN;
    } else if (!strcmp(event, "p0")) {
        ++pl.version;
        reason = AX04B_STOP_STAGE;
    } else {
        assert(!strcmp(event, "reset"));
        /* Loss of the PL arm/queue on reset, not a processor reboot. */
        pl.status = AX04B_INHIBIT_LATCHED;
        simulated_drive = 0;
    }
    advance_frames(1);
    assert(pl.acknowledgments == ack_before + 1);
    printf("%s n=%u first=%u armed=%u io=%u aligned=%u\n", name, cuts[cut],
           e4.first_reason, safety.armed, pl.io_enable, aligned);
    assert(!safety.armed && !pl.io_enable && !aligned && !selection_confirmed);
    if (reason) assert(e4.first_reason == reason);
    advance_frames(5);
    assert(!aligned && !referenced && !safety.armed && !pl.io_enable);
    assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
}

static void alignment_trace(const char *name)
{
    const bool gap = !strcmp(name, "trace-gap");
    const bool delayed = !strcmp(name, "trace-delay");
    assert(!ax05a_trace_start(E4_ALIGN_TRACE));
    enable_alignment();
    assert(!(simulated_drive & 8u) && ax05a_trace_start(E4_ALIGN_TRACE));
    assert(!ax05a_trace_poll() && !ax05a_trace_start(AX05A_ALL));
    ok(AX05A_ALIGN_START);
    const unsigned count = gap ? 8u : delayed ? 9u : AX05A_TRACE_CAPACITY;
    for (unsigned n = 0; online_trace.count < count && n < count + (delayed ? 1u : 5u); ++n) {
        advance_frames(1);
        if (gap && n == 5) assert(!ax05a_trace_poll()); /* skip absent slot */
        pl.phase = 2509;
        if (!delayed && online_trace.count == 0 && n < 2) assert(!ax05a_trace_poll());
        pl.phase = 2510;
        if (drive.adopted != 7) {
            assert(!ax05a_trace_poll());
            continue;
        }
        if (gap && n == 4) continue;
        adc_snapshot(drive.config, e4.cal_version);
        observation[10] = 1u << 21;
        observation[14] = simulated_e4.bus;
        observation[41] = 3;
        observation[42] = observation[63] = observation[64] = pl.feedback.id;
        observation[43] = observation[4];
        observation[44] = observation[5];
        observation[45] = pl.applied_version + (gap && n == 5);
        observation[49] = 1u << 22;
        observation[57] = 1u << 29;
        observation[73] = 1u << 17;
        if (gap && n == 6) observation[64]--;
        host_history_publish();
        if (delayed) {
            if (n == 5) ++ps_history[ps_index(pl.feedback.id)].tick;
            continue;
        }
        if (!gap && n % 9u != 0 && n + 6u < count) continue; /* occupied foreground */
        while (ax05a_trace_poll()) {}
    }
    if (gap) {
        ok(AX05A_STOP);
        assert(!ax05a_trace_poll());
    } else if (delayed) {
        /* Keep recording the PL after STOP, without polling in foreground.
         * A repeated STOP must not extend this already closed window. */
        assert(!online_trace.count && drive.adopted == 7);
        const uint32_t last = pl.feedback.id;
        ok(AX05A_STOP);
        assert(!safety.armed && !pl.io_enable && !(simulated_drive & 15u));
        for (unsigned i = 0; i < 30; ++i) {
            advance_frames(1);
            adc_snapshot(drive.config, e4.cal_version);
            host_history_publish();
            if (i == 15) ok(AX05A_STOP);
        }
        for (unsigned i = 0; i < 40 && online_trace.active; ++i) ax05a_trace_poll();
        assert(!online_trace.active && online_trace.count == count && online_records[count-1].sample_id == last);
    }
    Ax05aTraceInfo info = ax05a_trace_info();
    assert(info.triggered && !info.update_trigger && info.ended_early == (gap || delayed));
    assert(info.control_missing == (unsigned)delayed);
    assert(!info.active && info.full == !(gap || delayed) && info.discontinuous == gap &&
           info.missed == (gap ? 1u : 0u) && info.count == count);
    Ax05aSample row;
    if (safety.armed) {
        assert(!ax05a_trace_read(info.capture_id, 0, &row));
        ok(AX05A_STOP);
    }
    uint64_t start = 0;
    unsigned valid = 0;
    for (unsigned i = 0; i < count; i++) {
        assert(ax05a_trace_read(info.capture_id, i, &row));
        if (!i) start = row.tick;
        if (delayed && i == 4) {
            assert(row.sample_id == info.trigger_id + i * AX04B_ID_STEP && row.tick == start + i * AX04B_TICK_STEP);
            assert(row.groups == AX05A_ADC && row.current_valid && !row.ps.p0_valid && !row.ps.pwm_receipt);
            continue;
        }
        assert(row.ps.p0_valid && row.ps.p0_target == row.sample_id && row.ps.tick == row.tick);
        assert((row.ps.stage_readback & 7u) == 7u && (row.ps.stage_readback & 8u || !i));
        if (!gap) assert(row.sample_id == drive.alignment_start_id + i * AX04B_ID_STEP &&
                         row.tick == start + i * AX04B_TICK_STEP);
        if (row.groups == AX05A_ALL) {
            assert(row.ps.p0_version == row.foc_reference_version && row.ps.pwm_receipt &&
                   row.ia_a == 0.125 && row.id_a == 0.125 && row.id_ref_a == 0.25 &&
                   row.duty_u_q30 == (1u << 29) && row.an706.vdc_v == 48);
            valid++;
        }
    }
    assert(valid == count - (gap ? 2u : (unsigned)delayed));
    printf("PASS Trace count=%u valid=%u missed=%u span=%llu ticks\n", count, valid,
           info.missed, (unsigned long long)(row.tick - start));
}

static void cancel_before_pwm(bool alignment)
{
    const char *window[] = {"request", "queued", "P1", "P300"};
    for (unsigned i = 0; i < 4; ++i) {
        if (i) {
            simulated_drive &= 128u;
            simulated_e4.flags = simulated_e4.bus = 0;
            calibrate();
        }
        if (alignment) {
            enable_alignment();
            ok(AX05A_ALIGN_START);
        } else {
            startup();
            advance_frames(MC_ALIGN_N + 500);
            assert(e4.state == E4_READY && aligned);
            selection(AX05A_SPEED, 8);
            ok(AX05A_ENABLE);
            advance_frames(3);
            ok(AX05A_START);
        }
        if (i) advance_frames(1);
        if (i == 2) e4_adopt_reference(); /* P1, before the first P300 IRQ */
        if (i == 3) advance_frames(1);     /* P300, next packet also in flight */
        assert(e4.wait && e4.target == 7 && drive.sent == (i ? 7u : 3u));
        assert((simulated_drive & 15u) == (i >= 2 ? 7u : 3u));
        const uint32_t before = pl.commits, stops = pl.stops;
        printf("END %s %s frame=%u sent=%u observed=%u stage=%u PWM_EN=0 ",
               alignment ? "ALIGN_START" : "START", window[i], counters.frames,
               drive.sent, drive.adopted, simulated_drive & 7u);
        ok(AX05A_END);
        if (i) assert(pl.stops == stops + 1 && !(pl.status & AX04B_REF_QUEUED));
        for (unsigned k = 0; k < MC_SETTLE_N + 10; ++k) {
            advance_frames(1);
            assert(!(simulated_drive & 8u) && !latest.start_delivered);
            if (pl.commits != before) assert(!(pl.offered_flags & AX04B_PWM_ENABLE));
        }
        assert(pl.stops == stops + 1 && (!i || pl.commits == before));
        assert(e4.state == E4_STOP && !e4.first_reason && !safety.armed &&
               !pl.io_enable && !aligned && !referenced && !selection_confirmed);
        printf("new_commits=%u new_pwm=0 STOP=1\n", pl.commits - before);
    }
}

static void rebound_at_commit(bool pwm, bool noise)
{
    startup();
    /* Exercise current-loop shutdown and READY relay release separately. */
    advance_frames(MC_ALIGN_N - 1);
    assert(e4.state == E4_STOPPING && e4.step == E4_UNLOAD && e4.settled == 0);
    advance_frames(2 * MC_SETTLE_N + 10);
    assert(e4.state == E4_READY);
    if (pwm) {
        selection(AX05A_CURRENT, 0);
        ok(AX05A_ENABLE);
        advance_frames(3);
        ok(AX05A_START);
        advance_frames(10);
        ok(AX05A_PAUSE);
    } else ok(AX05A_END);
    test_peak = 0x80000000u | (3355443u << 4); /* 0.2 A through the last receipt */
    for (unsigned i = 0; i < 8; ++i) {
        if (noise) test_peak = 0x80000000u | ((i % 2 ? 1660944u : 1694499u) << 4);
        advance_frames(1);
        assert(!e4.first_reason && !e4.break_mask);
    }
    if (pwm)
        assert(e4.state == E4_READY && safety.armed && (simulated_drive & 15u) == 1 &&
               e4.pwm_off_sample && e4.en_off_sample > e4.pwm_off_sample);
    else
        assert(e4.state == E4_STOP && e4.relay_off_sample && !safety.armed && !(simulated_drive & 15u));
}

static void alignment_unload(const char *name)
{
    startup();
    /* The independent host plant responds to the actual packet. */
    advance_frames(MC_ALIGN_N - e4.align_frames);
    assert(e4.state == E4_STOPPING && e4.step == E4_UNLOAD && e4.exit_mode == AX05A_ALIGNMENT &&
           aligned && e4.angle_switched && !selection_confirmed && e4.align_frames == MC_ALIGN_N &&
           referenced && e4.probe.seen == 63 && !e4.probe.error &&
           e4.hold_count == simulated_zero + e4.probe.count[4] &&
           e4.drop_count == pl.feedback.raw_count && e4.drop_position_mm > e4.hold_position_mm);
    if (!strcmp(name, "unload")) {
        const double bias_rad = ax04b_join_words(pl.shadow[4], pl.shadow[5]) * 0x1p-32;
        const double bias_deg = bias_rad * 360.0 / 0x1.921fb54442d18p+2;
        printf("ALIGN bias=%.6f deg fixed=%u\n", bias_deg, !!(pl.offered_flags & AX04B_FIXED_ANGLE));
        assert(!(pl.offered_flags & AX04B_FIXED_ANGLE) && fabs(remainder(bias_rad-e4.probe.bias,6.283185307179586)) < 1e-8);
    }
    test_peak = 0x80000000u | (1660944u << 4); /* 99 mA */
    simulated_e4.sum = (uint32_t)-3034998;
    if (!strcmp(name, "unload-timeout")) pl.feedback.raw_count += 6; /* 1.2 mm/s */
    advance_frames(1);
    assert(e4.step == E4_PWM_OFF && e4.target == 3 && drive.adopted == 7);
    const uint32_t commits = pl.commits;
    if (!strcmp(name, "unload-invalid")) pl.feedback.quality &= ~AX04B_ENCODER_READY;
    if (!strcmp(name, "unload-stop")) ok(AX05A_STOP);
    if (!strcmp(name, "unload-trip")) test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
    advance_frames(1);
    if (!strcmp(name, "unload") || !strcmp(name, "unload-post") || !strcmp(name, "unload-timeout")) {
        assert(pl.commits == commits + 1 && drive.sent == 3 && drive.adopted == 7 && !e4.first_reason);
        test_peak = 0x80000000u | (1694499u << 4); /* first PWM-off readback at 101 mA */
        advance_frames(1);
        assert(drive.adopted == 3 && (simulated_drive & 15u) == 3 && e4.pwm_off_sample == drive.id);
        test_peak = 0x80000000u | (3355443u << 4);
        advance_frames(MC_EXIT_N + 2);
        assert(e4.state == E4_READY && aligned && e4.alignment_exit_ok && !e4.first_reason &&
               e4.en_off_sample > e4.pwm_off_sample && e4.pwm_off_sample > e4.exit_sample &&
               (simulated_drive & 127u) == 49 && safety.armed && e4.hold_speed_um_s == 0 &&
               e4.drop_speed_um_s == 0);
        assert(e4.break_mask == (!strcmp(name, "unload-timeout") ? 2u : 0u));
        printf("READY x=%.3f QEP=%d exit=%u PWM_OFF=%u EN_OFF=%u warning=%u\n", e4.drop_position_mm,
               (int32_t)e4.drop_count, e4.exit_sample, e4.pwm_off_sample, e4.en_off_sample, e4.break_mask);
        return;
    } else if (!strcmp(name, "unload-invalid")) {
        assert(e4.first_reason == AX04B_STOP_MEASUREMENT && !e4.first_speed_valid);
    } else if (!strcmp(name, "unload-trip")) assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT);
    else assert(!e4.first_reason && e4.state == E4_STOP);
    assert(!e4.alignment_exit_ok && !aligned && !safety.armed && !pl.io_enable);
}

static bool exit_case(const char *name)
{
    if (!strncmp(name, "unload", 6)) {
        alignment_unload(name);
        printf("PASS %s\n", name);
        return true;
    }
    if (!strcmp(name, "cancel-align") || !strcmp(name, "cancel-start"))
        cancel_before_pwm(!strcmp(name, "cancel-align"));
    else if (!strcmp(name, "rebound-pwm") || !strcmp(name, "rebound-relay"))
        rebound_at_commit(!strcmp(name, "rebound-pwm"), false);
    else return false;
    printf("PASS %s\n", name);
    return true;
}


/* Production P0 vectors drive the same continuous fixture at each pole. */
static void angle_case(int degrees)
{
    fixture_phase = degrees * (6.283185307179586 / 360);
    advance_frames(MC_ALIGN_N + 500);
    E4Probe *p = &e4.probe;
    const double error = remainder(p->bias - fixture_phase, 6.283185307179586);
    printf("ANGLE %d bias=%.6f error=%.6f path=%d mask=%u\n",
           degrees, p->bias, error, p->path, p->seen);
    assert(e4.state == E4_READY && aligned && e4.angle_switched && e4.alignment_exit_ok);
    assert(fabs(error) < 0.523599 && p->seen == 63 && !p->error);
}

/* Independent packet oracle for the counter-only R6 entry. */
static void probe_receipts(void)
{
    E4Probe *p = &e4.probe;
    advance_frames(MC_ALIGN_N + 500);
    assert(e4.state == E4_READY && aligned && e4.angle_switched && e4.alignment_exit_ok);
    assert(p->seen == 63 && !p->error);
    const double expected = 3.141592653589793 + 46 * (6.283185307179586 / 30000);
    assert(fabs(p->bias - expected) < 1e-10);
    /* Independently check every adopted word including all zero slots.
     * First PWM receipt carries chart n=0. DONE follows MC_ALIGN_N slots. */
    const unsigned start = MC_PROBE_P0 - 1;
    const double ud[] = {1,-1,0,0,.52,-.52}, uq[] = {0,0,1,-1,.76,.76};
    const unsigned zero = p->version[0] - packets[0][10] - start;
    printf("P0 packets=%u origin=%u\n", packet_count, zero);
    assert(zero == 0 && packet_count > MC_ALIGN_N);
    for (unsigned n=0; n<=MC_ALIGN_N; ++n) {
        const uint32_t *a = packets[n+zero];
        double d=0, q=0;
        for (unsigned j=0; j<6; ++j) {
            const unsigned t = n-start-j*MC_PROBE_PERIOD, width = MC_PROBE_WIDTH;
            if (t >= width) continue;
            const double current = .5/MC_PROBE_RAMP*fmin(MC_PROBE_RAMP,fmin(t,width-t));
            d=current*ud[j]; q=current*uq[j];
            if (!t) assert(a[10] == p->version[j] && (int32_t)(a[0]-a[1]) == p->count[j]);
        }
        assert(!a[2] && (int32_t)a[3] == lround(d*0x1p24) && (int32_t)a[4] == lround(q*0x1p24));
        assert(!!(a[9] & AX04B_FIXED_ANGLE) == (n<MC_PROBE_LATCH) && !(a[9] & E4_TEST_ANGLE));
        assert(a[10] == packets[zero][10] + n);
        if (n>=MC_PROBE_LATCH) assert(ax04b_join_words(a[7],a[8]) == (uint64_t)llround(p->bias*0x1p32));
    }
    for (unsigned i = 0; i < 6; ++i) {
        printf("window %u start=%d R=%d id=%u version=%u\n", i, p->count[i],
               p->response[i], p->sample[i], p->version[i]);
        if (i) assert(p->version[i] - p->version[i-1] ==
                      (p->sample[i] - p->sample[i-1]) / AX04B_ID_STEP);
    }
}

/* 1 um/count over 5 ms: check the original signal, not just the latch. */
static void observe_speed(const char *name, int sign, unsigned index)
{
    const unsigned state = e4.state, stage = drive.stage_readback;
    const bool armed = safety.armed, enabled = pl.io_enable;
    for (int n = 499; n <= 501; ++n) {
        pl.feedback.raw_count += sign * (n == 499 ? n : 1);
        advance_frames(1);
        const E4Peak p = e4.speed_peaks[index];
        assert(!speed_trip_limit() && !e4.first_reason && e4.state == state &&
               safety.armed == armed && pl.io_enable == enabled && drive.stage_readback == stage);
        assert(drive.speed_valid && um_s(drive.speed) == sign * n * 200 &&
               p.valid && !p.trip_enabled && p.speed_um_s == sign * n * 200 &&
               p.sample == pl.feedback.id && p.state == state);
        printf("%s state=%u readback=%u step=%u peak=%d sample=%u trip=%u armed=%u\n",
               name, state, stage, p.step, p.speed_um_s, p.sample, p.trip_enabled, safety.armed);
    }
}

static void direct_high(const char *name)
{
    const bool low_first = !strcmp(name, "reset-recover");
    if (low_first) {
        pl.feedback.fault = 13u;
        advance_frames(110);
        assert(e4.reset_fault == 13u && e4.reset_epoch);
    }
    const uint32_t ticket = e4.reset_epoch;
    pl.feedback.fault = 8u;
    advance_frames(1);
    assert(e4.state == E4_FEEDBACK && e4.healthy == 1 && !e4.reset_epoch && !e4.reset_fault);
    assert(reset_request(13, low_first ? ticket : 1).decision != AX05A_ACCEPTED);
    advance_frames(98);
    assert(e4.healthy == 99 && !drive.recovered && !(e4.flags & (E4_HEALTHY | E4_LAMP)));
    assert(act(AX05A_LAMP, 0, 0).decision != AX05A_ACCEPTED);
    assert(!simulated_e4.reset_writes && !(simulated_drive & 95u) && !safety.armed);
    const bool bounce = !strcmp(name, "reset-bounce");
    if (!bounce) {
        advance_frames(1);
        assert(e4.healthy == 100 && drive.recovered && (e4.flags & E4_HEALTHY));
        assert(!(e4.flags & (E4_RESET_SPENT | E4_RESET_ACCEPTED | E4_REOPEN | E4_LAMP)));
        ok(AX05A_LAMP);
        assert((e4.flags & E4_LAMP) && !(e4.flags & E4_CALIBRATED) && pl.io_enable);
        assert(act(AX05A_PREPARE, 0, 0).decision != AX05A_ACCEPTED);
    }
    if (bounce || !strcmp(name, "reset-high-loss") || !strcmp(name, "reset-high-return")) {
        pl.feedback.fault = !strcmp(name, "reset-high-loss") ? 0u : 13u;
        advance_frames(1);
        assert(e4.state == E4_FAULT && e4.first_reason == AX04B_STOP_STARTUP_FEEDBACK &&
               e4.first_fault == pl.feedback.fault && !e4.reset_epoch && !pl.io_enable);
    } else if (!strncmp(name, "feedback-speed", 14)) {
        observe_speed(name, name[14] == '+' ? 1 : -1, 0);
    }
    assert(!simulated_e4.reset_writes && !(simulated_drive & 95u) && !safety.armed && !pl.arms && !pl.clears);
    assert(!(e4.flags & (E4_RESET_SPENT | E4_RESET_ACCEPTED | E4_REOPEN | E4_CALIBRATED)));
    ok(AX05A_STOP);
    advance_frames(2);
    assert(!pl.io_enable && !(simulated_drive & 95u) && !(e4.flags & E4_LAMP));
    printf("PASS %s writes=0 outputs=0 reason=%u fault=%u\n", name, e4.first_reason, e4.first_fault);
}

static void startup_interlock(const char *name)
{
    assert(MC_TRIP_READY);
    pl.feedback.quality = 0x81u;
    pl.status |= AX04B_LIVE_INVALID;
    advance_frames(2);
    assert(motor_control_qep_feedback_enable());
    if (!strncmp(name, "reset-high", 10) || !strcmp(name, "reset-recover") ||
        !strcmp(name, "reset-bounce") || !strncmp(name, "feedback-speed", 14)) {
        direct_high(name);
        return;
    }
    pl.feedback.fault = !strcmp(name, "reset-erru") ? 14u : 13u;
    if (!strcmp(name, "reset-stall")) pl.feedback.fault = 0u;
    if (!strcmp(name, "reset-both")) pl.feedback.fault = 15u;
    advance_frames(110);
    const uint32_t ticket = e4.reset_epoch;
    if (!strcmp(name, "reset-stall")) {
        assert(!ticket);
        advance_frames(E4_FEEDBACK_LIMIT - 110 + 1);
    } else if (!strcmp(name, "reset-erru") || !strcmp(name, "reset-both")) {
        assert(!ticket && reset_request(14, 1).decision != AX05A_ACCEPTED);
    } else {
        assert(ticket && e4.reset_fault == 13);
        pl.status |= AX04B_PENDING;
        assert(reset_request(13, ticket).decision != AX05A_ACCEPTED && !simulated_e4.reset_writes);
        pl.status &= ~(uint32_t)AX04B_PENDING;
        simulated_e4.deny_reset = !strcmp(name, "reset-denied");
        const Ax05aReply reply = reset_request(13, ticket);
        assert(simulated_e4.reset_writes == 1 && reply.decision ==
               (simulated_e4.deny_reset ? AX05A_PL_DENIED : AX05A_ACCEPTED));
        if (!strcmp(name, "reset-stop")) {
            simulated_drive |= 64u; /* PL pulse in progress */
            ok(AX05A_STOP);
            advance_frames(3);
            assert(e4.state == E4_STOP && !(simulated_drive & 95u));
        } else if (!strcmp(name, "reset-return")) {
            pl.feedback.fault = 8;
            advance_frames(MC_SETTLE_N);
            assert(e4.flags & E4_HEALTHY);
            pl.feedback.fault = 13;
            advance_frames(1);
        } else if (!strcmp(name, "reset-loss")) {
            pl.feedback.fault = 0;
            advance_frames(1);
        } else if (!strcmp(name, "reset-timeout")) {
            advance_frames(E4_FEEDBACK_LIMIT);
            assert(e4.state == E4_FEEDBACK && !(e4.flags & E4_HEALTHY));
            advance_frames(1);
        }
        assert(reset_request(13, ticket).decision != AX05A_ACCEPTED && simulated_e4.reset_writes == 1);
    }
    if (strcmp(name, "reset-stop")) {
        assert(e4.state == E4_FAULT && e4.first_reason == AX04B_STOP_STARTUP_FEEDBACK);
        const uint32_t sample = e4.first_sample;
        ok(AX05A_STOP);
        advance_frames(2);
        assert(e4.first_sample == sample && e4.first_reason == AX04B_STOP_STARTUP_FEEDBACK);
    }
    assert(!ax05a_an706_calibration(2, 25) && !pl.io_enable && !pl.arms && !pl.clears);
    assert(!(simulated_drive & 95u) && !(e4.flags & E4_CALIBRATED));
    printf("PASS %s writes=%u toggle=%u reason=%u fault=%u sample=%u outputs=0\n",
           name, simulated_e4.reset_writes, !!(e4.flags & E4_RESET_ACCEPTED),
           e4.first_reason, e4.first_fault, e4.first_sample);
}

static void report_bus(int raw)
{
    assert(!safety.armed && !pl.arms && !pl.clears && !(simulated_drive & 15u));
    printf("raw=%d bias=100.5 valid=%u half=%u age=%u output=0 reason=%u\n", raw,
        !!(simulated_e4.flags & 8u), simulated_e4.aux & 1u, drive.precharge_age, e4.first_reason);
}

static void zero_crossing(const char *name)
{
    advance_frames(1);
    assert((e4.flags & E4_BUS_VALID) && drive.bus_bias == 0x648000);
    report_bus(101);
    simulated_e4.flags &= ~8u;
    simulated_e4.bus = 0;
    if (strcmp(name, "zero-invalid")) simulated_e4.aux |= 1;
    if (!strcmp(name,"zero-version")) ++pl.feedback.config_version;
    advance_frames(1);
    report_bus(simulated_e4.aux & 1 ? 100 : 99);
    if (!strcmp(name, "zero-invalid") || !strcmp(name, "zero-version")) {
        assert(e4.state == E4_FAULT && e4.first_reason ==
            (!strcmp(name, "zero-invalid") ? AX04B_STOP_BUS : AX04B_STOP_CONFIG));
    } else {
        assert(e4.state == E4_PRECHARGE && !(e4.flags & E4_BUS_VALID));
        assert(act(AX05A_CLEAR, 0, 0).decision != AX05A_ACCEPTED);
        if (!strcmp(name,"zero-timeout")) {
            advance_frames(MC_PRECHARGE_TIMEOUT-drive.precharge_age);
            assert(!e4.first_reason && drive.precharge_age == MC_PRECHARGE_TIMEOUT);
            report_bus(100);
            advance_frames(1);
            assert(!e4.first_reason && (e4.flags & E4_PRECHARGE_REMINDER));
            assert(act(AX05A_CLEAR, 0, 0).decision != AX05A_ACCEPTED);
        } else {
            for (int i=0; i<2; ++i) {
                simulated_e4.aux &= ~1u;
                simulated_e4.flags |= 8u;
                simulated_e4.bus = (15829*MC_U_Q24) + MC_U_Q24/2;
                pl.feedback.quality = 0x8fu;
                pl.status &= ~AX04B_LIVE_INVALID;
                advance_frames(1);
                assert(feedback_safe && (e4.flags & E4_BUS_VALID));
                report_bus(15930);
                if (i) arm_idle();
                simulated_e4.flags &= ~8u;
                simulated_e4.aux |= 1;
                simulated_e4.bus = 0;
                pl.feedback.quality = 0x81u;
                pl.status |= AX04B_LIVE_INVALID;
                advance_frames(1);
                if (!i) {
                    assert(!e4.first_reason && !(e4.flags & E4_BUS_VALID));
                    report_bus(100);
                }
            }
            /* The armed PL live veto precedes the R5F bus check. */
            assert(e4.first_reason == AX04B_STOP_LIVE && !pl.io_enable && !(simulated_drive & 15u));
        }
        if (!pl.arms) report_bus(100);
    }
    printf("PASS %s\n", name);
}

static const Ax05aPsFrame *last_ps(void)
{
    assert(ps_count);
    return &ps_history[(ps_next + PS_HISTORY - 1u) % PS_HISTORY];
}

static Ax05aReply dq(Ax05aAction action, double d, double q, double angle)
{
    return motor_control_submit((Ax05aRequest){
        .schema = AX05A_SCHEMA, .action = action, .mode = mode, .selected_revision = revision,
        .id_a = d, .iq_a = q, .fine_phase_rad = angle
    });
}

static void direct_select(Ax05aMode next, double d, double q, double angle)
{
    mode = next;
    const Ax05aReply r = dq(AX05A_SELECT, d, q, angle);
    assert(r.decision == AX05A_ACCEPTED && r.accepted_revision != revision);
    assert(!selection_confirmed && !(simulated_drive & 8u));
    assert(act(AX05A_CONFIRM, 0, 0).decision != AX05A_ACCEPTED); /* old revision */
    revision = r.accepted_revision;
    ok(AX05A_CONFIRM);
    assert(!(simulated_drive & 8u));
}

static void direct_output(Ax05aReply r, double d, double q, double angle)
{
    const bool voltage = mode == AX05A_VOLTAGE;
    const bool fixed = voltage || !aligned;
    const uint32_t prior = last_ps()->adopted_revision;
    assert(r.decision == AX05A_ACCEPTED && r.accepted_revision && prior != r.accepted_revision);
    advance_frames(1);
    const uint32_t version = pl.version;
    assert(last_ps()->adopted_revision == prior && last_ps()->command_revision == r.accepted_revision);
    assert((pl.offered_flags & AX04B_PWM_ENABLE) &&
           !!(pl.offered_flags & AX04B_FIXED_ANGLE) == fixed &&
           !!(pl.offered_flags & E4_TEST_ANGLE) == fixed &&
           !!(pl.offered_flags & E4_OPEN_VOLTAGE) == voltage &&
           !!(pl.offered_flags & AX04B_PI_RESET) == voltage);
    if (fixed) {
        assert(!pl.shadow[2] && !pl.shadow[3]);
        const double expect = angle < 0 ? angle + 0x1.921fb54442d18p+2 : angle;
        assert(fabs(ax04b_join_words(pl.shadow[4], pl.shadow[5]) * 0x1p-32 - expect) <= 0x1p-33);
    }
    assert(fabs((int32_t)pl.offered_id * 0x1p-24 - d) <= 0x1p-25);
    assert(fabs((int32_t)pl.offered_iq * 0x1p-24 - q) <= 0x1p-25);
    if (voltage)
        assert(!AXU5EV_Motor_Control_System_Y.reference_commit[0] &&
               !AXU5EV_Motor_Control_System_Y.reference_commit[1]); /* no current proxy */
    advance_frames(1);
    const Ax05aPsFrame *p = last_ps();
    assert(p->adopted_revision == r.accepted_revision && p->adopted_mode == mode &&
           p->p0_valid && p->p0_version == version && p->p0_target == pl.feedback.id);
    assert(p->fixed_angle == fixed && p->adopted_angle_rad == angle);
    assert(p->adopted_id_a == d && p->adopted_iq_a == q);
    advance_frames(10);
    assert(e4.state == E4_RUN && !e4.wait && (simulated_drive & 15u) == 15u &&
           !AXU5EV_Motor_Control_System_DW.Close_Loop_EN && !AXU5EV_Motor_Control_System_DW.Position_Loop_EN &&
           !AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE && !last_ps()->speed_ref_mm_s);
    printf("P0=%u rev=%u mode=%u d=%g q=%g angle=%g fixed=%u PI_reset=%u aligned=%u\n",
           version, r.accepted_revision, mode, d, q, angle, fixed, voltage, aligned);
}

static void back_to_ready(bool expected_alignment)
{
    ok(AX05A_PAUSE);
    if (mode == AX05A_VOLTAGE || mode == AX05A_CURRENT) {
        assert(e4.step == E4_UNLOAD);
        advance_frames(1);
        assert(!AXU5EV_Motor_Control_System_DW.Close_Loop_EN && !pl.offered_id && !pl.offered_iq);
        assert(!!(pl.offered_flags & E4_OPEN_VOLTAGE) == (mode == AX05A_VOLTAGE));
        assert(!!(pl.offered_flags & E4_TEST_ANGLE) == (!aligned || mode == AX05A_VOLTAGE));
    }
    while (e4.state == E4_STOPPING) {
        test_peak = 0x80000000u | ((e4.wait % 2 ? 1660944u : 1694499u) << 4);
        advance_frames(1);
    }
    advance_frames(2800);
    assert(e4.state == E4_READY && !selection_confirmed && !selected.online_revision && !e4.wait);
    assert(aligned == expected_alignment && referenced && (simulated_drive & 15u) == 1);
    assert(!last_ps()->adopted_revision && !AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE);
    assert(!pl.offered_id && !pl.offered_iq && (pl.offered_flags & AX04B_PI_RESET) &&
           !(pl.offered_flags & (E4_OPEN_VOLTAGE | E4_TEST_ANGLE)));
    assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
}

static void enable_selected(void)
{
    ok(AX05A_ENABLE);
    advance_frames(3);
    assert(e4.state == E4_DRIVE_ENABLED && (simulated_drive & 15u) == 3u);
}

static void five_modes(const char *name)
{
    const bool voltage = strncmp(name, "current-", 8) != 0;
    mode = AX05A_SPEED;
    assert(act(AX05A_SELECT, 0, 2).decision != AX05A_ACCEPTED);
    mode = AX05A_POSITION;
    assert(act(AX05A_SELECT, 0, 0).decision != AX05A_ACCEPTED);
    const double d = -0.5, q = voltage ? 0.5 : 1.2, theta = -1.25;
    direct_select(voltage ? AX05A_VOLTAGE : AX05A_CURRENT, d, q, theta);
    bus_frame(48);
    arm_idle();
    direct_select(mode, d, q, theta);
    ok(AX05A_RELAY);
    advance_frames(3);
    direct_select(mode, d, q, theta);
    assert(act(AX05A_ENABLE, 0, 0).decision != AX05A_ACCEPTED);
    ok(AX05A_CONTACT);
    enable_selected();
    assert(act(AX05A_ALIGN_START, 0, 0).decision != AX05A_ACCEPTED);
    direct_output(act(AX05A_START, 0, 0), d, q, theta);
    assert(!aligned && speed_trip_limit() == MC_V_TRIP);
    assert(dq(AX05A_SELECT, 0, 0, 0).decision != AX05A_ACCEPTED);
    assert(dq(AX05A_SETPOINT, 0, q + 0.0001, 0).decision == AX05A_OUT_OF_RANGE);
    assert(dq(AX05A_SETPOINT, 0.5001, 0, 0).decision == AX05A_OUT_OF_RANGE);
    assert(dq(AX05A_SETPOINT, 0, 0, -3.142).decision == AX05A_OUT_OF_RANGE);
    assert(dq(AX05A_SETPOINT, 0, 0, NAN).decision == AX05A_BAD_REQUEST);
    const uint32_t old_rev = last_ps()->adopted_revision;
    test_peak = 0x80000000u | ((MC_TRIP_Q24 - 1u) << 4);
    simulated_e4.sum = (uint32_t)-3355443;  /* -200 mA is telemetry after zeroing */
    advance_frames(3);
    assert(last_ps()->adopted_revision == old_rev && last_ps()->adopted_id_a == d &&
           last_ps()->adopted_iq_a == q && !e4.first_reason);
    if (strstr(name, "-speed")) {
        pl.feedback.raw_count += voltage ? 500 : -500;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_SPEED && e4.first_v_limit_um_s == 100000 &&
               e4.first_speed_um_s == (voltage ? 100000 : -100000));
    } else if (strstr(name, "-travel")) {
        pl.feedback.raw_count += voltage ? MC_X_COUNT : -MC_X_COUNT;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_TRAVEL);
    } else if (strstr(name, "-negative")) {
        simulated_e4.trip = 1;
        simulated_e4.trip_id = pl.feedback.id + AX04B_ID_STEP;
        simulated_e4.peak = MC_TRIP_Q24;
        simulated_e4.trip_phase = 0x1f02u;
        simulated_e4.trip_signed = -MC_TRIP_Q24;
        simulated_e4.trip_samples[0] = 1u << 22;
        simulated_e4.trip_samples[1] = -MC_TRIP_Q24;
        simulated_e4.trip_samples[2] = 1u << 23;
        simulated_e4.trip_samples[3] = 10813u | (11312u << 16);
        simulated_e4.trip_samples[4] = 10814u;
        simulated_e4.trip_samples[5] = 17777u;
        simulated_e4.trip_samples[6] = 48u << 24;
        pl.status = AX04B_INHIBIT_LATCHED;
        advance_frames(1);
        assert(e4.first_phase == 2 && e4.first_signed_q24 == -(int32_t)MC_TRIP_Q24 &&
               e4.first_reason == AX04B_STOP_PHASE_CURRENT);
        ok(AX05A_STOP);
        advance_frames(PS_HISTORY + 1u);
        assert(e4.first_phase == 2 && e4.first_signed_q24 == -(int32_t)MC_TRIP_Q24);
        /* The foreground missed the P2509 slot entirely. The hardware trip
         * latch must still be useful, without inventing the tick or P0. */
        e4_fault_poll();
        Ax05aSample fault;
        assert(e4_fault_read(e4.first_sample, &fault) && !e4_fault_read(e4.first_sample + AX04B_ID_STEP, &fault));
        assert(fault.tick == UINT64_MAX && fault.groups == AX05A_ADC && !fault.ps.p0_valid);
        assert(fault.an706.raw_valid && fault.an706.raw[1] == 11312 && fault.an706.raw[4] == 17777);
        assert(fault.current_valid && fault.ib_a == -1.5 && fault.an706.current_sum_a == -0.75);
        assert(fault.an706.vdc_v == 48 && (fault.an706.valid_mask & 55u) == 55u);
    } else if (strstr(name, "-reject")) {
        pl.reject_next = AX04B_COMMIT_SAFETY;
        Ax05aReply update = dq(AX05A_SETPOINT, 0.03, 0, 0);
        assert(update.decision == AX05A_ACCEPTED);
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_COMMIT && last_ps()->adopted_revision != update.accepted_revision);
    } else if (strstr(name, "-stop")) {
        assert(dq(AX05A_SETPOINT, 0, 0, 0).decision == AX05A_ACCEPTED);
        ok(AX05A_STOP);
        assert(e4.state == E4_STOP);
    } else {
        test_peak = 0x80000000u | (3355443u << 4);
        direct_output(dq(AX05A_SETPOINT, 0.375, 0, 1), 0.375, 0, 1);
        direct_output(dq(AX05A_SETPOINT, 0, -0.5, 0), 0, -0.5, 0);
        direct_output(dq(AX05A_SETPOINT, 0, 0, 0), 0, 0, 0);
        direct_output(dq(AX05A_SETPOINT, -0.25, 0.125, -1), -0.25, 0.125, -1);
        back_to_ready(false);
        direct_select(AX05A_CURRENT, 0.5, -1.2, -0.5);
        enable_selected();
        direct_output(act(AX05A_START, 0, 0), 0.5, -1.2, -0.5);
        direct_output(dq(AX05A_SETPOINT, 0, 0, 0), 0, 0, 0);
        direct_output(dq(AX05A_SETPOINT, -0.4, 1.2, 0.25), -0.4, 1.2, 0.25);
        back_to_ready(false);
        selection(AX05A_ALIGNMENT, 0);
        enable_selected();
        ok(AX05A_ALIGN_START);
        advance_frames(MC_ALIGN_N + 500);
        assert(aligned && e4.state == E4_READY && (simulated_drive & 15u) == 1);
        assert(e4.align_frames == MC_ALIGN_N && e4.angle_switched && !selection_confirmed);
        direct_select(AX05A_CURRENT, 0, -0.5, 0);
        enable_selected();
        direct_output(act(AX05A_START, 0, 0), 0, -0.5, 0);
        assert(dq(AX05A_SETPOINT, 0, 0, 0.01).decision == AX05A_BAD_REQUEST);
        back_to_ready(true);
        direct_select(AX05A_VOLTAGE, 0, 0.125, 1.625);
        enable_selected();
        direct_output(act(AX05A_START, 0, 0), 0, 0.125, 1.625);
        back_to_ready(true);
        selection(AX05A_SPEED, 20);
        enable_selected();
        ok(AX05A_START);
        advance_frames(1000);
        assert(last_ps()->adopted_speed_mm_s == 20 && fabs(last_ps()->speed_ref_mm_s - 10) < 1e-8 &&
               (int32_t)pl.offered_iq > 0);
        assert(act(AX05A_SETPOINT, 0, -20.01).decision == AX05A_OUT_OF_RANGE);
        const Ax05aReply reverse = act(AX05A_SETPOINT, 0, -20);
        assert(reverse.decision == AX05A_ACCEPTED);
        advance_frames(1500);
        assert(last_ps()->adopted_revision == reverse.accepted_revision && last_ps()->adopted_speed_mm_s == -20 &&
               fabs(last_ps()->speed_ref_mm_s + 5) < 1e-8 && (int32_t)pl.offered_iq < 0);
        printf("SPEED rev=%u target=-20 v_ref=%.3f v=%.3f iq_ref=%.6f\n",
               reverse.accepted_revision, last_ps()->speed_ref_mm_s, last_ps()->speed_mm_s, (int32_t)pl.offered_iq * 0x1p-24);
        ok(AX05A_SETPOINT);
        advance_frames(510);
        assert(!last_ps()->adopted_speed_mm_s && fabs(last_ps()->speed_ref_mm_s) < 1e-9);
        back_to_ready(true);
        for (unsigned i = 0; i < 70; ++i) { pl.feedback.raw_count++; advance_frames(1); }
        advance_frames(200);
        mode = AX05A_POSITION;
        assert(act(AX05A_SELECT, 8, 0).decision != AX05A_ACCEPTED);
        selection(AX05A_POSITION, 0);
        enable_selected();
        ok(AX05A_START);
        advance_frames(4);
        assert(act(AX05A_SETPOINT, 8, 0).decision != AX05A_ACCEPTED);
        advance_frames(600);
        assert(fabs(last_ps()->adopted_position_mm - e4.drop_position_mm - 0.07) < 1e-9 && !pl.offered_iq);
        assert(act(AX05A_SETPOINT, 110.01, 0).decision == AX05A_OUT_OF_RANGE);
        const Ax05aReply move = act(AX05A_SETPOINT, -110, 0);
        assert(move.decision == AX05A_ACCEPTED);
        advance_frames(6000);
        assert(last_ps()->adopted_revision == move.accepted_revision && last_ps()->adopted_position_mm == -110 &&
               last_ps()->host_receipt_revision == move.accepted_revision && last_ps()->host_status == 2 &&
               last_ps()->position_loop_speed_ref_mm_s == -20 && last_ps()->position_ref_mm < -4);
        printf("POSITION rev=%u target=-110 x_ref=%.3f x=%.3f v_pos=%.3f\n", move.accepted_revision,
               last_ps()->position_ref_mm, last_ps()->position_mm, last_ps()->position_loop_speed_ref_mm_s);
        back_to_ready(true);
        assert(pl.arms == 1 && pl.clears == 1 && e4.cal_version == 25 && e4.bus_version == 26);
        ok(AX05A_END);
        advance_frames(110);
        assert(e4.state == E4_STOP);
    }
    assert(!safety.armed && !(simulated_drive & 15u) && !pl.io_enable);
    printf("PASS %s frames=%u ACK=%u commits=%u fault=%u\n",
           name, counters.frames, pl.acknowledgments, pl.commits, e4.first_reason);
}

/* Hold feedback fixed across both polarities, including an interrupted
 * repeating PTP. Log the held 100 Hz value separately from the 10 kHz ramp. */
static void position_reentry(double hold)
{
    const DW_AXU5EV_Motor_Control_Syste_T *dw = &AXU5EV_Motor_Control_System_DW;
    const unsigned offsets[] = {10, 68, 93};
    const int delays[] = {-1, 0, 20}; /* HALT, SERVO at READY, SERVO after 2 ms */
    /* One full position period of the fresh enable at the same feedback. */
    uint32_t fresh_iq[100];
    for (unsigned k = 0; k < 100; ++k) {
        advance_frames(1);
        assert((simulated_drive & 15) == 15 && fabs(last_ps()->position_mm - hold) < 1e-9);
        assert(!last_ps()->speed_mm_s && !last_ps()->speed_ref_mm_s && !pl.offered_iq);
        fresh_iq[(unsigned)dw->Software_Tick_DSTATE % 100] = pl.offered_iq;
    }
    unsigned rebounds = 0, residual[2] = {0}, missed = 0;
    puts("direction,offset,ready_delay,tick,stage,x_ref,v_ref_pos,v_ref,iq_ref,fresh_iq,speed_tick,pi_reset,integral");
    for (int dir = 1; dir >= -1; dir -= 2)
    for (unsigned i = 0; i < 3; ++i)
    for (unsigned j = 0; j < 3; ++j) {
        const int delay = delays[j];
        const double goal = hold + dir * .06;
        advance_frames(600);
        if (i == 1) {
            const Ax05aReply move = motor_control_submit((Ax05aRequest){
                .schema = AX05A_SCHEMA, .action = AX05A_PTP, .selected_revision = revision,
                .mode = mode, .position_mm = hold, .plan = {
                    .repeat = 1, .b_mm = goal, .v_pos = 20, .v_traj = 10, .a_traj = 200, .j_traj = 1000
                }
            });
            assert(move.decision == AX05A_ACCEPTED);
        } else assert(act(AX05A_SETPOINT, goal, 0).decision == AX05A_ACCEPTED);
        advance_frames(6000);
        while (dw->spd_cnt_z_DSTATE || dw->pos_cnt_z_DSTATE) advance_frames(1);
        advance_frames(offsets[i]);
        assert(fabs(last_ps()->speed_ref_mm_s - dir * .2) < 1e-9);
        if (i == 1) assert(ptp_active());
        ok(delay < 0 ? AX05A_HALT : AX05A_PAUSE);
        unsigned outputs = 7;
        int ready = 0, reset = 0, restored = 0;
        bool rebound = false, stale = false;
        for (int tick = 1; tick <= 260; ++tick) {
            advance_frames(1);
            const Ax05aPsFrame *s = last_ps();
            const unsigned stage = simulated_drive & 7;
            if ((outputs & 15) != stage) outputs = (outputs << 4) | stage;
            assert(safety.armed && pl.io_enable && (stage & 1) && aligned && referenced);
            assert(s->position_valid && s->speed_valid && s->qep_feedback_qualified && !s->speed_mm_s);
            const bool speed_tick = AXU5EV_Motor_Control_Sy_PrevZCX.Speed_Loop_Trig_ZCE == POS_ZCSIG;
            const unsigned phase = (unsigned)dw->Software_Tick_DSTATE % 100;
            assert(speed_tick == (dw->spd_cnt_z_DSTATE == 0));
            if (speed_tick && dw->PI_Reset_EN) {
                assert(!dw->x_s_z_DSTATE && !dw->PI_Reset_Output);
                if (!reset) reset = tick;
            }
            if (delay < 0) {
                assert((simulated_drive & 15) == 15 && !dw->PI_Reset_EN && dw->Close_Loop_EN);
            } else if (ready && (pl.offered_flags & AX04B_PWM_ENABLE)) {
                if (!restored && (simulated_drive & 8)) restored = tick;
                if (pl.offered_iq != fresh_iq[phase]) stale = true;
            }
            if (e4.state == E4_READY && !ready) ready = tick;
            if (ready && tick == ready + delay) {
                const Ax05aReply start = act(AX05A_SERVO, 0, 0);
                assert(start.decision == AX05A_ACCEPTED);
                revision = start.accepted_revision;
            }
            printf("%d,%u,%d,%d,%u,%.6f,%.6f,%.6f,%.9f,%.9f,%d,%d,%.12f\n",
                   dir, offsets[i], delay, tick, stage, s->position_ref_mm,
                   s->position_loop_speed_ref_mm_s, s->speed_ref_mm_s,
                   (int32_t)pl.offered_iq * 0x1p-24, (int32_t)fresh_iq[phase] * 0x1p-24,
                   speed_tick, dw->PI_Reset_EN != 0, dw->x_s_z_DSTATE);
            assert(fabs(s->position_ref_mm - hold) < 1e-9 && !ptp_active());
            if (tick >= 20 && fabs(s->speed_ref_mm_s) > 1e-9) rebound = true;
        }
        assert(outputs == (delay < 0 ? 7u : 0x73137u));
        assert(e4.state == E4_RUN && !drive.ptp_revision && !last_ps()->position_loop_speed_ref_mm_s);
        rebounds += rebound;
        if (delay >= 0) {
            assert(ready && restored && (simulated_drive & 15) == 15);
            residual[delay != 0] += stale;
            missed += !reset || reset >= restored;
        } else assert(dw->x_s_z_DSTATE && pl.offered_iq);
    }
    printf("position reentry: %u/18 rebounds, iq residual READY=%u/6 +2ms=%u/6, missed reset=%u/12\n",
           rebounds, residual[0], residual[1], missed);
    assert(!rebounds && !residual[0] && !residual[1] && !missed);

    /* A real displacement outside the dead band after HALT must still drive correction. */
    ok(AX05A_HALT);
    advance_frames(1);
    for (unsigned k = 0; k < 100 && !dw->Position_Loop_EN; ++k) advance_frames(1);
    assert(dw->Position_Loop_EN);
    for (unsigned i = 0; i < 40; ++i) { ++pl.feedback.raw_count; advance_frames(1); }
    advance_frames(120);
    assert(fabs(last_ps()->position_ref_mm - hold) < 1e-9);
    assert(last_ps()->position_loop_speed_ref_mm_s < -.09 && last_ps()->speed_ref_mm_s < -.09);
    assert((int32_t)pl.offered_iq < 0 && (simulated_drive & 15) == 15);
    printf("PASS position reentry, x=%.3f v_ref=%.3f\n", last_ps()->position_mm, last_ps()->speed_ref_mm_s);
}

/* Move the feedback between SERVO acceptance and the stage-3 receipt.
 * The 5 ms window gives 0.2 mm/s per count, in either direction. */
static void servo_before_pwm(const char *name, bool ready)
{
    if (ready) {
        mode = AX05A_ALIGNMENT;
        ok(AX05A_SERVO);
        advance_frames(MC_ALIGN_N + 500);
        assert(aligned && e4.state == E4_READY);
    }
    mode = AX05A_SPEED;
    const int counts = atoi(name + (ready ? 11 : 10));
    assert(!drive.speed && e4_start_feedback() && aligned == ready);
    ok(AX05A_SERVO);
    relay_required = true;
    advance_frames(1);
    assert(drive.sent == 3 && e4.target == 3 && (e4.flags & E4_SERVO));
    pl.feedback.raw_count += counts;
    advance_frames(1);
    printf("%s before PWM readback=%u speed=%d target=%u sent=%u reason=%u armed=%u\n",
           name, drive.stage_readback, um_s(drive.speed), e4.target, drive.sent, e4.first_reason, safety.armed);
    assert(drive.stage_readback == 51 && drive.speed_valid && um_s(drive.speed) == counts * 200);
    if (abs(counts) >= 500) {
        assert(!(e4.flags & E4_SERVO) && e4.target != 7 && !selection_confirmed);
        for (unsigned i = 0; i < 100; ++i) {
            assert(drive.sent != 7 && e4.target != 7 && !(pl.offered_flags & AX04B_PWM_ENABLE) &&
                   !(drive.stage_readback & 8u) && !e4.first_reason && safety.armed && pl.io_enable &&
                   (e4.flags & E4_CONTACT) && an706_qep.qualified && read_rt(AX04B_IO_CONTROL) == 1u);
            advance_frames(1);
        }
        assert(e4.state == E4_READY && drive.adopted == 1 && aligned == ready &&
               !drive.speed && e4_start_feedback() && !e4.wait);
        printf("%s after recovery READY armed=%u readback=%u aligned=%u manual retry\n",
               name, safety.armed, drive.stage_readback, aligned);
        ok(AX05A_SERVO);
    }
    advance_frames(20);
    assert(e4.state == (ready ? E4_RUN : E4_ALIGNMENT) && drive.adopted == 7 &&
           drive.stage_readback == 63 && !e4.first_reason && safety.armed);
    printf("PASS %s state=%u PWM=%u reason=%u\n", name, e4.state, drive.stage_readback, e4.first_reason);
}

static void servo_case(const char *name)
{
    bus_frame(48);
    arm_idle();
    ok(AX05A_RELAY);
    advance_frames(3);
    ok(AX05A_CONTACT);
    if (strstr(name, "cold") || strstr(name, "ready")) {
        servo_before_pwm(name, strstr(name, "ready") != NULL);
        return;
    }
    if (strstr(name, "r5-")) {
        fixture_case = atoi(strstr(name, "r5-")+3);
        fixture_phase = (fixture_case == 95001 ? 38 : fixture_case == 95002 ? 322 :
                         fixture_case == 95003 ? 359 : 93.1) * (6.283185307179586 / 360);
    }
    if (strstr(name, "r4-")) {
        fixture_case = atoi(strstr(name, "r4-")+3);
        fixture_phase = (fixture_case == 90001 ? 110 : fixture_case == 90002 ? 54 : 49) *
            (6.283185307179586 / 360);
    }
    mode = strstr(name,"current") ? AX05A_CURRENT : strstr(name,"speed") ? AX05A_SPEED : AX05A_POSITION;
    /* Preserve the position change before the first stationary baseline. */
    if (!fixture_case)
        for (unsigned i = 0; i < 100; ++i) { ++pl.feedback.raw_count; advance_frames(1); }
    assert(act(AX05A_SERVO, 1, 0).decision != AX05A_ACCEPTED);
    Ax05aReply servo = act(AX05A_SERVO, 0, 0);
    assert(servo.decision == AX05A_ACCEPTED);
    revision = servo.accepted_revision;
    assert(act(AX05A_SERVO, 0, 0).decision != AX05A_ACCEPTED);
    advance_frames(10);
    assert(e4.state == E4_ALIGNMENT);
    if (fixture_case) {
        DW_AXU5EV_Motor_Control_Syste_T *dw = &AXU5EV_Motor_Control_System_DW;
        const double deg = 6.283185307179586/360;
        const double shift = fixture_case == 95003 ? -29 : fixture_case == 90003 ? 30 : 0;
        advance_frames(30000 - (unsigned)dw->k0);
        assert(dw->k0 == 30000 && !aligned);
        double *s = dw->probe, saved[4];
        memcpy(saved,s,sizeof saved);
        const double ra=(s[0]-s[1])*.5, rb=(s[2]-s[3])*.5;
        const double da=ra*(cos(shift*deg)-1)-rb*sin(shift*deg);
        const double db=rb*(cos(shift*deg)-1)+ra*sin(shift*deg);
        s[0]+=da; s[1]-=da; s[2]+=db; s[3]-=db;
        advance_frames(1);
        memcpy(s,saved,sizeof saved);
        E4Probe *p = &e4.probe;
        printf("%s n=30000 sample=%u version=%u fit=%d/%d/%d/%d seen=%u state=%u aligned=%u taken=%u armed=%u reason=%u detail=%u\n",
               name,pl.feedback.id,drive.version,p->response[0],p->response[1],p->response[2],p->response[3],
               p->seen,e4.state,aligned,!!(e4.flags&E4_TAKEN_OVER),safety.armed,e4.first_reason,e4.first_detail);
        for (unsigned i=30001; i<42010 && !e4.first_reason && e4.state!=E4_RUN; ++i) {
            const unsigned seen=p->seen;
            advance_frames(1);
            if (i==30051 || i==40051 || seen!=p->seen || i>=41999 || e4.first_reason)
                printf("%s n=%u sample=%u version=%u count=%d dq=%d/%d bias=%llu seen=%u R=%d/%d state=%u mode=%u aligned=%u taken=%u armed=%u reason=%u detail=%u x=%.9f latch=%.8f\n",
                    name,i,pl.feedback.id,drive.version,(int32_t)(pl.feedback.raw_count-simulated_zero),
                    (int32_t)pl.shadow[0],(int32_t)pl.shadow[1],(unsigned long long)ax04b_join_words(pl.shadow[4],pl.shadow[5]),
                    p->seen,p->response[4],p->response[5],e4.state,drive.adopted_mode,aligned,
                    !!(e4.flags&E4_TAKEN_OVER),safety.armed,e4.first_reason,e4.first_detail,fixture_x,
                    remainder((p->bias-fixture_phase)/deg,360));
        }
#ifndef R4_RED
        assert(!aligned && !safety.armed && !pl.io_enable && !(e4.flags&E4_TAKEN_OVER));
        assert(e4.first_reason==AX04B_STOP_STAGE && e4.first_sample==pl.feedback.id);
        if (fixture_case==90001 || fixture_case==90002 || fixture_case==95004) {
            assert(p->seen==15 && p->error==6);
        } else {
            assert(p->seen==63 && p->error==9);
            const int first=fixture_case==90003 ? 64 : fixture_case==95003 ? 259 : 169;
            const int second=fixture_case==90003 ? 53 : fixture_case==95003 ? 275 : 159;
            assert(p->response[4]==first && p->response[5]==second);
        }
        advance_frames(5000);
        assert(!safety.armed && !aligned && !selection_confirmed);
#else
        assert(aligned && safety.armed && (e4.flags&E4_TAKEN_OVER));
#endif
        return;
    }
    if (strstr(name,"pause")) {
        ok(AX05A_PAUSE);
        advance_frames(500);
        printf("alignment interrupted state=%u stage=%u reason=%u step=%u mask=%u aligned=%u done=%u\n",
               e4.state, drive.adopted, e4.first_reason, e4.step, e4.break_mask, aligned, latest.alignment_done);
        assert(e4.state == E4_READY && !aligned && !selection_confirmed && drive.adopted == 1);
        return;
    }
    advance_frames(MC_ALIGN_N - 1 - e4.align_frames);
    assert(pending_done && !aligned && drive.adopted_mode == AX05A_ALIGNMENT);
    if (strstr(name, "handoff")) {
        const int sign = name[strlen(name) - 1] == '-' ? -1 : 1;
        const bool done = strstr(name,"done6") != NULL;
        const bool gap = strstr(name,"gap6") != NULL;
        if (!done) {
            advance_frames(1);
            assert(aligned && drive.adopted_mode == AX05A_ALIGNMENT && !e4.first_reason);
        }
        if (done || gap) {
            pl.feedback.raw_count += sign*6;
            advance_frames(1);
            printf("%s sample=%u state=%u speed=%d first=%u/%u\n",name,pl.feedback.id,
                   e4.state,um_s(drive.speed),e4.first_reason,e4.first_detail);
            assert(e4.first_detail==28 && e4.first_sample==pl.feedback.id && e4.first_state==E4_ALIGNMENT);
            assert(!aligned && !safety.armed && !pl.io_enable && !(e4.first_flags&E4_TAKEN_OVER));
            return;
        }
        advance_frames(1);
        assert(aligned && e4.state == E4_ALIGNMENT && !e4.first_reason && drive.sent_mode == mode &&
               !drive.speed && !speed_trip_limit());
        if (strstr(name,"cut-")) {
            if (strstr(name,"version")) ++pl.version;
            else if (strstr(name,"stop")) ok(AX05A_STOP);
            else if (strstr(name,"feedback")) pl.feedback.quality &= ~AX04B_ENCODER_READY;
            else if (strstr(name,"lost")) mbdl4_disconnected();
            else abort();
            advance_frames(1);
            printf("%s sample=%u state=%u first=%u/%u armed=%u aligned=%u\n",
                   name,pl.feedback.id,e4.state,e4.first_reason,e4.first_detail,safety.armed,aligned);
            assert(!aligned && !safety.armed && !pl.io_enable && !selection_confirmed &&
                   !((e4.first_flags|e4.flags)&E4_TAKEN_OVER));
            if (strstr(name,"version")) assert(e4.first_reason==AX04B_STOP_STAGE);
            if (strstr(name,"feedback")) assert(e4.first_reason==AX04B_STOP_MEASUREMENT);
            return;
        }
        if (strstr(name, "check-")) {
            /* Independent final speed with zero position error, or raw
             * position step with the native 5 ms speed inside the band. */
            char kind = name[strlen(name)-2];
            if (kind=='2' || kind=='3') pl.feedback.raw_count += sign*(kind-'0');
            else injected = 32 | (sign<0 ? 64 : 0) | (kind=='6' ? 128 : 0) | (kind=='x' ? 256 : 0);
            advance_frames(1);
            injected = 0;
            printf("%s sample=%u state=%u flags=%x speed=%d first=%u/%u\n", name,pl.feedback.id,
                   e4.state,e4.flags,um_s(drive.speed),e4.first_reason,e4.first_detail);
            if (kind=='2' || kind=='5') {
                assert(e4.state==E4_RUN && (e4.flags&E4_TAKEN_OVER) && safety.armed && aligned);
                assert(!pl.offered_id && !pl.offered_iq);
                pl.feedback.raw_count += sign*6;
                advance_frames(1);
                assert(e4.state==E4_RUN && safety.armed && !e4.first_reason);
            } else {
                assert(!aligned && !safety.armed && !pl.io_enable && !(e4.first_flags&E4_TAKEN_OVER));
                assert(e4.first_sample==pl.feedback.id && e4.first_state==E4_RUN);
                assert(kind=='x' ? e4.first_reason==AX04B_STOP_MEASUREMENT : e4.first_detail==28);
            }
            return;
        }
        const bool small = strstr(name,"residual") != NULL;
        pl.feedback.raw_count += sign * (small ? 6 : 500);
        advance_frames(1);
        if (small) {
            printf("%s sample=%u state=%u mode=%u speed=%d aligned=%u taken=%u armed=%u reason=%u detail=%u\n",
                name,pl.feedback.id,e4.state,mode,um_s(drive.speed),aligned,!!(e4.flags&E4_TAKEN_OVER),
                safety.armed,e4.first_reason,e4.first_detail);
#ifdef R4_RED
            assert(aligned && safety.armed && (e4.flags&E4_TAKEN_OVER));
#else
            assert(!aligned && !safety.armed && !(e4.first_flags&E4_TAKEN_OVER));
            assert(e4.first_detail==28 && e4.first_sample==pl.feedback.id && e4.first_state==E4_RUN);
#endif
            return;
        }
        assert(!(e4.first_flags & E4_TAKEN_OVER) && !aligned && !safety.armed &&
               e4.first_state == E4_RUN && e4.first_reason == AX04B_STOP_SPEED && !pl.io_enable &&
               e4.first_speed_um_s == sign * 100000 && e4.first_v_limit_um_s == 100000 &&
               e4.first_sample == pl.feedback.id && e4.speed_peaks[10 + mode].trip_enabled);
        printf("PASS %s first RUN=%u speed=%d\n", name, e4.first_sample, e4.first_speed_um_s);
        return;
    }
    if (strstr(name,"abort")) {
        ok(AX05A_STOP);
        advance_frames(5);
        assert(!safety.armed && !aligned && e4.state == E4_STOP && !(simulated_drive & 15));
        return;
    }
    if (strstr(name,"invalid")) selection_confirmed = false;
    for (unsigned k = 0; k < 5; ++k) {
        advance_frames(1);
        if (strstr(name,"invalid")) {
            assert(e4.state == E4_FAULT && e4.first_detail == 14 && !safety.armed);
            return;
        }
        printf("handoff %u n=%u frame=%u state=%u stage=%u adopted=%u sent=%u flags=%x ref=%u/%u\n",
               k, MC_PROBE_P0+(drive.id-e4.probe.sample[0])/AX04B_ID_STEP, e4.align_frames, e4.state, simulated_drive & 15, drive.adopted_mode,
               drive.sent_mode, pl.offered_flags, pl.offered_id, pl.offered_iq);
        assert(safety.armed && aligned && (simulated_drive & 15) == 15 &&
               !pl.offered_id && !pl.offered_iq && !(pl.offered_flags & AX04B_FIXED_ANGLE));
    }
    assert((e4.flags & E4_TAKEN_OVER) && e4.state == E4_RUN && drive.adopted_mode == mode);
    advance_frames(600);
    const double hold = (int32_t)(pl.feedback.raw_count - simulated_zero) * .001;
    if (mode == AX05A_POSITION) {
        assert(fabs(AXU5EV_Motor_Control_System_Y.runtime_frame[12] - hold) < 1e-9);
        assert(!AXU5EV_Motor_Control_System_DW.move_busy);
        if (!strcmp(name, "servo-reentry")) {
            position_reentry(hold);
            return;
        }
    }
    if (mode != AX05A_CURRENT) {
        assert(act(AX05A_SETPOINT, mode == AX05A_POSITION ? 2 : 0,
                   mode == AX05A_SPEED ? 3 : 0).decision == AX05A_ACCEPTED);
        advance_frames(100);
        ok(AX05A_HALT);
        injected = 6; /* residual speed and reference must not keep the old goal alive */
        advance_frames(600);
        injected = 0;
        assert(e4.break_mask == 6);
        assert(e4.state == E4_RUN && (simulated_drive & 15) == 15 && !last_ps()->speed_ref_mm_s);
        if (mode == AX05A_POSITION)
            assert(fabs(AXU5EV_Motor_Control_System_Y.runtime_frame[12] - hold) < 1e-9);
    }
    if (mode != AX05A_CURRENT) ok(AX05A_HALT); /* PAUSE also takes over an unfinished HALT. */
    ok(AX05A_PAUSE);
    unsigned outputs = 7;
    for (unsigned i = 0; i < 28; ++i) {
        if (i == 8) {
            assert(e4.state == E4_READY && (simulated_drive & 15) == 1 && aligned);
            ok(AX05A_SERVO);
        }
        advance_frames(1);
        const unsigned stage = simulated_drive & 7;
        assert(safety.armed && pl.io_enable && (stage & 1) && aligned && referenced);
        if ((outputs & 15) != stage) outputs = (outputs << 4) | stage;
    }
    printf("PAUSE + SERVO observed stages=%x\n", outputs);
    assert(outputs == 0x73137);
    assert(e4.state == E4_RUN && (simulated_drive & 15) == 15 && !pl.offered_iq);
    ok(AX05A_PWM_OFF); /* compatibility only */
    advance_frames(500);
    assert(e4.state == E4_DRIVE_ENABLED && drive.adopted == 3 && (simulated_drive & 15) == 3 &&
           !selection_confirmed && aligned && safety.armed);
    assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
    ok(AX05A_SERVO);
    advance_frames(600);
    assert(e4.state == E4_RUN && !pl.offered_id && !pl.offered_iq);
    ok(AX05A_END);
    while (e4.state == E4_STOPPING) {
        test_peak = 0x80000000u | ((e4.wait % 2 ? 1660944u : 1694499u) << 4);
        advance_frames(1);
    }
    advance_frames(200);
    assert(e4.state == E4_STOP && !e4.first_reason && !(simulated_drive & 15));
    printf("PASS %s 7->3->7->0\n", name);
}

static void exit_warnings(bool trip)
{
    startup();
    advance_frames(MC_ALIGN_N + 8);
    test_peak = 0x80000000u | (3355443u << 4);
    const unsigned cases[] = {2, 4, 8, 16, 30, 30};
    mode = AX05A_CURRENT;
    for (unsigned n = 0; n < 6; ++n) {
        ok(AX05A_SERVO);
        advance_frames(6);
        assert(e4.state == E4_RUN && (simulated_drive & 15) == 15 && aligned && referenced);
        const bool end = n == 5;
        ok(end ? AX05A_END : AX05A_PAUSE);
        unsigned mask = 0, stages = 0;
        for (unsigned i = 0; e4.state == E4_STOPPING && i < 10; ++i) {
            /* One-shot before/after PWM off, sustained, and last relay receipt. */
            injected = (n == 4 || (end ? drive.sent == 0 : n == i)) ? cases[n] : 0;
            mask |= (injected & 6) | (injected & 24 ? 8u : 0u);
            if (trip) test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
            advance_frames(1);
            if (trip) {
                assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT && !safety.armed && !pl.io_enable);
                return;
            }
            assert(!e4.first_reason && e4.break_mask == mask);
            const unsigned output = simulated_drive & 15;
            assert(output == 15 || output == 3 || output == 1 || (end && !output));
            stages |= 1u << output;
            if (output) assert(safety.armed && pl.io_enable);
        }
        injected = 0;
        assert(mask && e4.break_sample && e4.pwm_off_sample < e4.en_off_sample);
        assert(stages == ((1u << 15) | (1u << 3) | (1u << 1) | end));
        advance_frames(MC_EXIT_N + 2);
        assert(!e4.first_reason && e4.state == (end ? E4_STOP : E4_READY));
        assert(end ? !safety.armed && !pl.io_enable && e4.relay_off_sample == e4.break_sample :
               safety.armed && (simulated_drive & 15) == 1 && aligned && referenced);
        printf("exit warning=%u stages=%x final=%u sample=%u\n", mask, stages, e4.state, e4.break_sample);
    }
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *name = argv[1];
    formal_sum = !strcmp(name, "formal-sum");
    verbose = !strcmp(name, "cycle");
    missing_cal = !strcmp(name, "missing-cal");
    no_bus = !strcmp(name, "no-bus");
    simulated_e4.bad_threshold = 1;
    assert(ax04b_firmware_main() == 1 && !pl.stops && !pl.io_enable);
    simulated_e4.bad_threshold = 0;
    simulated_e4.bad_gain = 1;
    assert(ax04b_firmware_main() == 1 && !pl.stops && !pl.io_enable);
    simulated_e4.bad_gain = 0;
    boot();
    if (!strncmp(name, "reset-", 6) || !strncmp(name, "feedback-speed", 14)) {
        startup_interlock(name);
        return 0;
    }
    crossing = !strncmp(name, "zero-", 5) && strcmp(name, "zero-exact");
    deny_start = !strcmp(name, "deny-cal");
    reject_config = !strcmp(name, "reject-config");
    recovering = !strcmp(name, "retry-cal") || deny_start;
    bad_sum = !strcmp(name, "cal-sum");
    bad_mask = !strcmp(name, "cal-mask");
    if (!strncmp(name, "ch5-", 4) || !strncmp(name, "feedback-", 9)) feedback_case = name;
    calibrate();
    if (!strcmp(name, "five-modes") || !strncmp(name, "servo-", 6)) test_peak = 0x80000000u | (3355443u << 4);
    if (!strncmp(name, "servo-", 6)) { servo_case(name); return 0; }
    if (!strncmp(name, "expire-", 7)) {
        const unsigned end[] = {MC_PROBE_LATCH + MC_PROBE_P0, MC_PROBE_LATCH + MC_PROBE_FINISH,
                                5*MC_PROBE_PERIOD + MC_PROBE_P0, 5*MC_PROBE_PERIOD + MC_PROBE_FINISH, MC_ALIGN_N};
        const unsigned cut = name[7]-'0';
        startup();
        assert(cut < 5 && MC_HEARTBEAT_N == 5000);
        advance_frames(end[cut] - MC_HEARTBEAT_N - e4.align_frames);
        t11_status_received();
        for (unsigned i = 0; i < MC_HEARTBEAT_N; ++i) {
            frame(true);
            assert(!aligned && safety.armed == (i+1 < MC_HEARTBEAT_N));
        }
        assert(e4.first_reason == AX04B_STOP_HOST_TIMEOUT && !pl.io_enable);
        advance_frames(20);
        assert(!aligned && !safety.armed && !referenced);
        printf("PASS %s 5000 frames reason=%u\n", name, e4.first_reason);
        return 0;
    }
    if (!strncmp(name, "offset-", 7)) {
        startup();
        const double deg = 6.283185307179586 / 360;
        fixture_phase = 165 * deg;
        const int shift = atoi(name+7);
        DW_AXU5EV_Motor_Control_Syste_T *dw = &AXU5EV_Motor_Control_System_DW;
        advance_frames(30000 - (unsigned)dw->k0);
        assert(dw->k0 == 30000 && !aligned);
        /* Preserve the physical plant, common modes and measured strength.
         * Only the direction of the atan2 input is disturbed for one IRQ. */
        double *s = dw->probe, original[4];
        memcpy(original, s, sizeof original);
        const double ra=(s[0]-s[1])*.5, rb=(s[2]-s[3])*.5;
        const double da=ra*(cos(shift*deg)-1)-rb*sin(shift*deg);
        const double db=rb*(cos(shift*deg)-1)+ra*sin(shift*deg);
        s[0]+=da; s[1]-=da; s[2]+=db; s[3]-=db;
        advance_frames(1);
        memcpy(s, original, sizeof original);
        assert(fabs(e4.probe.bias/deg-179.8044211679-shift)<1e-5);
        /* Negative d removes forward thrust for all four positive
         * shifts. Exercise both complete windows with -45 and -60. */
        const bool weak = shift > 0;
        const unsigned stop = weak ? 30271 : 40271;
        advance_frames(stop - 30000);
        assert(e4.first_sample == pl.feedback.id && !aligned && !pl.io_enable && !safety.armed);
        assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == (weak ? 27 : 29));
        assert(e4.probe.seen == (weak ? 31 : 63));
        printf("PASS %s bias=%.8f n=%u R=%d/%d seen=%u error=%d\n",name,e4.probe.bias,
               stop,e4.probe.response[4],e4.probe.response[5],e4.probe.seen,e4.probe.error);
        advance_frames(5000);
        assert(!safety.armed && !aligned && !selection_confirmed);
        return 0;
    }
    if (!strncmp(name, "done-", 5)) {
        startup();
        const bool receipt = name[5] == '1';
        const bool invalid = name[7] == 'x';
        const bool fast = name[7] == '6';
        advance_frames(MC_ALIGN_N - 2 + receipt - e4.align_frames);
        assert(pending_done == receipt && !aligned);
        injected = 32 | (name[6] == '-' ? 64 : 0) | (fast ? 128 : 0) | (invalid ? 256 : 0);
        advance_frames(1);
        injected = 0;
        if (invalid || fast) {
            assert(!safety.armed && !pl.io_enable && !aligned);
            assert(invalid ? e4.first_reason == AX04B_STOP_MEASUREMENT :
                   e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 28);
        } else {
            if (!receipt) advance_frames(1);
            assert(aligned && !e4.first_reason);
        }
        printf("PASS %s first=%u detail=%u\n",name,e4.first_reason,e4.first_detail);
        return 0;
    }
    if (!strncmp(name, "tail-", 5)) {
        startup();
        advance_frames(MC_ALIGN_N - 123 - e4.align_frames);
        const uint32_t rest = pl.feedback.raw_count;
        for (int j=0; j<=120 && safety.armed; ++j) {
            pl.feedback.raw_count = rest + (name[5]=='+' ? 1 : -1) * lround(.0025*j*(120-j));
            advance_frames(1);
        }
        advance_frames(3);
        assert(!aligned && !safety.armed && e4.first_reason==AX04B_STOP_STAGE && e4.first_detail==28);
        printf("PASS %s first=%u detail=%u\n",name,e4.first_reason,e4.first_detail);
        return 0;
    }
    if (!strcmp(name, "blocked") || !strcmp(name, "bias-corrupt")) {
        fixture_locked = !strcmp(name, "blocked");
        startup();
        if (!fixture_locked) {
            advance_frames(MC_ALIGN_N - 1 - e4.align_frames);
            assert(pending_done && !aligned);
            AXU5EV_Motor_Control_System_DW.theta_offset_mem += 3.141592653589793;
        }
        advance_frames(fixture_locked ? MC_PROBE_LATCH + 1 : 1);
        assert(!safety.armed && !aligned && !pl.io_enable && !selection_confirmed);
        if (fixture_locked) assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 25);
        else assert(e4.first_reason == AX04B_STOP_ENCODE);
        advance_frames(5000);
        assert(!safety.armed && !aligned && !pl.io_enable);
        printf("PASS %s reason=%u detail=%u\n", name, e4.first_reason, e4.first_detail);
        return 0;
    }
    if (!strcmp(name, "receipts")) { startup(); probe_receipts(); return 0; }
    if (!strncmp(name, "guard-", 6)) { alignment_guard(name); return 0; }
    if (!strcmp(name, "noise")) { rebound_at_commit(true, true); return 0; }
    if (!strcmp(name, "precharge-current")) {
        unarmed_current(name);
        puts("PASS precharge-current");
        return 0;
    }
    if (!strcmp(name, "five-modes") || !strncmp(name, "current-", 8) || !strncmp(name, "voltage-", 8)) {
        five_modes(name);
        return 0;
    }
    if (feedback_case) {
        feedback_checks(name);
        printf("PASS %s reason=%u detail=%u CTRL=%u\n", name, e4.first_reason, e4.first_detail, pl.io_enable);
        return 0;
    }
    if (recovering || reject_config) {
        unsigned first = e4.first_sample;
        assert(first && e4.state == E4_FAULT && !pl.io_enable && !safety.armed && !pl.arms && !pl.clears);
        advance_frames(4);
        assert(e4.first_reason == (reject_config ? AX04B_STOP_CONFIG : AX04B_STOP_CAL) && e4.first_sample == first);
        printf("%s latched=%u sample=%u slots=%u CTRL=0\n", name, e4.first_reason, first,
               reject_config || deny_start ? 1u : E4_CAL_WINDOW);
        if (recovering) {
            ok(AX05A_ACK_FAULT);
            retry = true;
            deny_start = false;
            calibrate();
            assert(!safety.armed && !pl.arms && !pl.clears && simulated_e4.reset_writes==2);
            printf("PASS %s ACK->fresh startup->lamp->34 old_irq=1 cal=%u count=1024 no_power\n", name, e4.cal_version);
        } else printf("PASS %s current tag rejected\n",name);
        return 0;
    }
    if (!strcmp(name, "zero-exact")) {
        advance_frames(1);
        assert(e4.state == E4_PRECHARGE && (e4.flags & E4_BUS_VALID) &&
               !drive.bus_bias && simulated_e4.bus == 0 && drive.precharge_age == 1 &&
               !e4.first_reason && !safety.armed && !pl.arms && !pl.clears);
        printf("PASS zero-exact raw=0 bias=0 valid=1 half=0 age=1 output=0 reason=0\n");
        return 0;
    }
    if (crossing) {
        zero_crossing(name);
        return 0;
    }
    if (bad_sum || bad_mask) {
        printf("PASS %s reason=%u outputs=0\n", name, e4.first_reason);
        return 0;
    }
    if (missing_cal || !strcmp(name, "short-cal")) {
        assert(MC_EXIT_N == 1000 && drive.cal_age == (missing_cal ? 2049u : 1025u));
        if (!missing_cal) assert(referenced && (e4.flags & E4_CALIBRATED));
        printf("PASS %s exit=%u window=%u age=%u referenced=%u reason=%u\n",
               name, MC_EXIT_N, E4_CAL_WINDOW, drive.cal_age, referenced, e4.first_reason);
        return 0;
    }
    if (no_bus) {
        advance_frames(2);
        assert(e4.state == E4_FEEDBACK && !drive.precharge_age && referenced && !(e4.flags & E4_BUS_VALID));
        assert(act(AX05A_CLEAR, 0, 0).decision != AX05A_ACCEPTED);
        assert(!pl.clears && !pl.arms);
        adc_snapshot(24,25);
        assert(ax05a_an706_bus(26,23,0,MC_U_Q24));
        pl.feedback.config_version = 26;
        simulated_e4.flags |= (16u << 10) | 8u;
        advance_frames(2);
        no_bus = false;
        adc_snapshot(24,25);
        revision = 26;
        ok(AX05A_PREPARE);
        selection(AX05A_ALIGNMENT, 0);
        simulated_e4.bus = 48u << 24;
        pl.feedback.quality = 0x8fu;
        pl.status &= ~AX04B_LIVE_INVALID;
        advance_frames(2);
        arm_idle();
        simulated_e4.flags &= ~8u;
        simulated_e4.bus = 0;
        pl.feedback.quality = 0x81u;
        advance_frames(1);
        assert(e4.state == E4_FAULT && e4.first_reason == AX04B_STOP_BUS && !pl.io_enable);
        printf("PASS no-bus cal=1024 CH5_invalid reference=1 precharge_denied=1 recovered_then_lost=%u\n",
               e4.first_reason);
        return 0;
    }
    if (!strncmp(name, "precharge", 9)) {
        bus_frame(36);
        assert(act(AX05A_PRECHARGE, 0, 0).decision == AX05A_BAD_REQUEST);
        if (!strcmp(name, "precharge-before")) {
            advance_frames(MC_PRECHARGE_TIMEOUT - drive.precharge_age - 1);
            assert(!(e4.flags & E4_PRECHARGE_REMINDER));
            advance_frames(1);
            assert((e4.flags & E4_PRECHARGE_REMINDER) && !safety.armed);
        }
        arm_idle();
        assert(act(AX05A_PRECHARGE, 0, 0).decision == AX05A_BAD_REQUEST);
        if (!strcmp(name, "precharge-after")) {
            advance_frames(MC_PRECHARGE_TIMEOUT - drive.precharge_age - 1);
            assert(!(e4.flags & E4_PRECHARGE_REMINDER));
            advance_frames(1);
        }
        advance_frames(7);
        assert(!e4.target && !(simulated_drive & 15u) && !(e4.flags & E4_PRECHARGED));
        if (strstr(name, "before") || strstr(name, "after")) {
            assert((e4.flags & E4_PRECHARGE_REMINDER) && !e4.first_reason && safety.armed);
            assert(drive.precharge_age == MC_PRECHARGE_TIMEOUT);
        }
        if (strcmp(name, "precharge-stop")) {
            ok(AX05A_RELAY);
            assert((e4.flags & E4_PRECHARGED) && !(e4.flags & E4_PRECHARGE_REMINDER));
            advance_frames(3);
            assert(e4.state == E4_RELAY_ON && !(e4.flags & E4_CONTACT));
            assert(act(AX05A_RELAY, 0, 0).decision != AX05A_ACCEPTED);
            assert(act(AX05A_ENABLE, 0, 0).decision != AX05A_ACCEPTED);
            ok(AX05A_CONTACT);
            if (strstr(name, "-fault-")) {
                bus_fault(name);
                return 0;
            }
            ok(AX05A_ENABLE);
            bus_frame(51);
            bus_frame(43);
            advance_frames(2);
            assert(e4.state == E4_DRIVE_ENABLED && !e4.first_reason);
        }
        ok(AX05A_STOP);
        assert(e4.state == E4_STOP && !drive.precharge_age && !pl.io_enable && !e4.target);
        assert(!(e4.flags & (E4_PRECHARGED | E4_PRECHARGE_REMINDER)));
        assert(act(AX05A_RELAY, 0, 0).decision != AX05A_ACCEPTED);
        if (!strcmp(name, "precharge-after")) {
            simulated_drive &= 128u;
            simulated_e4.flags = simulated_e4.bus = 0;
            calibrate();
            bus_frame(36);
            assert(drive.precharge_age == 1 && !(e4.flags & E4_PRECHARGE_REMINDER));
            advance_frames(MC_PRECHARGE_TIMEOUT - 1);
            assert((e4.flags & E4_PRECHARGE_REMINDER) && !e4.first_reason);
            ok(AX05A_STOP);
            assert(!(e4.flags & E4_PRECHARGE_REMINDER));
        }
        printf("PASS %s state=%u reason=%u\n", name, e4.state, e4.first_reason);
        return 0;
    }
    if (!strcmp(name, "speed+") || !strcmp(name, "speed-")) {
        observe_speed(name, name[5] == '+' ? 1 : -1, 2);
        assert(!e4_enter_power());
        return 0;
    }
    if (!strcmp(name, "trace") || !strcmp(name, "trace-gap") || !strcmp(name, "trace-delay")) {
        alignment_trace(name);
        return 0;
    }
    if (!strcmp(name, "warnings") || !strcmp(name, "warning-trip")) {
        exit_warnings(!strcmp(name, "warning-trip"));
        return 0;
    }
    if (!strncmp(name, "hard", 4)) {
        /* Verify the inclusive independent hard stop without a synthetic
         * encoder step masking it as a simultaneous overspeed. */
        Ax04bModelResult r = {.position_valid = true, .speed_valid = true};
        r.position_mm = name[4] == '+' ? 120.0 : -120.0;
        assert(e4_measure(&r, AX04B_STOP_NONE) == AX04B_STOP_TRAVEL);
        r.position_mm *= 0.99999;
        assert(e4_measure(&r, AX04B_STOP_NONE) == AX04B_STOP_NONE);
        return 0;
    }
    if (exit_case(name)) return 0;
    if (!strcmp(name, "pending+") || !strcmp(name, "pending-")) {
        const int sign = name[7] == '+' ? 1 : -1;
        enable_alignment();
        ok(AX05A_ALIGN_START);
        advance_frames(1);
        assert(e4.state == E4_DRIVE_ENABLED && !speed_trip_limit());
        pl.feedback.raw_count += sign * 500;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 21 && !safety.armed);
        printf("PASS %s pending PWM readback=%u speed=%d\n", name, drive.stage_readback, um_s(drive.speed));
        return 0;
    }
    startup();
    if (*name == 'a' && name[1] != 'b') {
        angle_case(atoi(name + 1));
    } else if (!strncmp(name, "hold-edge", 9)) {
        const int sign = name[9] == '-' ? -1 : 1;
        advance_frames(MC_PROBE_PERIOD + MC_PROBE_P0 - e4.align_frames);
        pl.feedback.raw_count += sign * 10;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 21 && !safety.armed);
    } else if (!strncmp(name, "rise", 4) || !strncmp(name, "hold", 4) ||
               !strncmp(name, "drop", 4) || !strncmp(name, "switch", 6) ||
               !strncmp(name, "exit-speed", 10)) {
        const int sign = name[strlen(name) - 1] == '-' ? -1 : 1;
        const bool exiting = name[0] == 'e';
        const unsigned stage = name[0] == 'r' ? 1 : name[0] == 'h' ? 2 : name[0] == 'd' ? 3 : 4;
        if (!exiting && stage < 4) {
            if (stage > 1) advance_frames(stage == 2 ? MC_PROBE_PERIOD : MC_PROBE_LATCH);
            assert(latest.alignment_state == stage && drive.stage_readback == 63);
            pl.feedback.raw_count += sign * 500;
            advance_frames(1);
            assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 21 && !safety.armed);
            assert(!e4.first_v_limit_um_s && !aligned);
        } else {
            if (exiting) ok(AX05A_END);
            else advance_frames(MC_ALIGN_N - 1 - e4.align_frames);
            pl.feedback.raw_count += sign * 500;
            advance_frames(1);
            const E4Peak p = e4.speed_peaks[exiting ? 15 + E4_UNLOAD : 5 + stage];
            assert(p.valid && p.trip_enabled == exiting && p.speed_um_s == sign * 100000 &&
                   p.sample == pl.feedback.id && p.step == (exiting ? E4_UNLOAD : stage));
            if (exiting)
                assert(e4.state == E4_FAULT && !pl.io_enable && e4.first_reason == AX04B_STOP_SPEED &&
                       e4.first_speed_valid && e4.first_sample == p.sample &&
                       e4.first_v_limit_um_s == 100000 && e4.first_speed_um_s == p.speed_um_s);
            else assert(e4.first_reason == AX04B_STOP_STAGE && e4.first_detail == 28 && !aligned);
            printf("PASS %s state=%u step=%u peak=%d sample=%u trip=%u\n",
                   name, p.state, p.step, p.speed_um_s, p.sample, p.trip_enabled);
        }
    } else if (!strncmp(name, "pwm-off", 7)) {
        ok(AX05A_PAUSE);
        for (unsigned n = 0; n < MC_EXIT_N && drive.sent != 3; ++n) advance_frames(1);
        assert(drive.sent == 3 && speed_trip_limit() == MC_V_TRIP);
        pl.feedback.raw_count += name[7] == '-' ? -500 : 500;
        advance_frames(1);
        assert(drive.stage_readback == 51 && e4.pwm_off_sample == pl.feedback.id &&
               !speed_trip_limit() && !e4.first_reason && safety.armed && fabs(drive.speed) == 100);
        printf("PASS %s off=%u readback=51 speed=%d\n", name, e4.pwm_off_sample, um_s(drive.speed));
    } else if (!strcmp(name, "trip-travel")) {
        pl.feedback.raw_count += MC_X_COUNT;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_TRAVEL && !pl.io_enable && e4.first_v_limit_um_s == 0);
    } else if (!strcmp(name, "trip-invalid")) {
        assert(measured_trip(0x80000000u, false, 40.0) == AX04B_STOP_MEASUREMENT);
        pl.feedback.quality &= ~AX04B_ENCODER_READY;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_MEASUREMENT && !pl.io_enable && !e4.first_speed_valid);
    } else if (!strcmp(name, "trip-stop")) {
        ok(AX05A_STOP);
        assert(e4.state == E4_STOP && !pl.io_enable && !safety.armed);
    } else if (!strcmp(name, "abort")) {
        advance_frames(9350 - e4.align_frames);
        assert(pl.offered_id > 0 && !aligned);
        ok(AX05A_END);
        advance_frames(500);
        assert(!aligned && !referenced && e4.state == E4_STOP && !pl.io_enable);
        assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
        simulated_drive &= 128u;
        simulated_e4.flags = simulated_e4.bus = 0;
        calibrate();
        startup();
        assert(e4.state == E4_ALIGNMENT && pl.arms == 2 && !aligned);
        ok(AX05A_STOP);
    } else if (!strcmp(name, "travel")) {
        /* Last active PWM frame of alignment withdrawal. */
        ok(AX05A_END);
        advance_frames(1);
        assert(e4.state == E4_STOPPING && drive.adopted == 7 && (simulated_drive & 8));
        pl.feedback.raw_count -= MC_X_COUNT;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_TRAVEL && !pl.io_enable);
    } else if (!strcmp(name, "current")) {
        pl.feedback.raw_count += 4;
        test_peak = 0x80000000u | ((MC_TRIP_Q24 - 1u) << 4);
        advance_frames(1);
        assert(e4.state == E4_ALIGNMENT && drive.speed_valid && um_s(drive.speed) == 800);
        test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
        simulated_e4.trip = 1;
        simulated_e4.trip_id = pl.feedback.id + AX04B_ID_STEP;
        simulated_e4.peak = MC_TRIP_Q24;
        simulated_e4.trip_phase = 0x1f01u;
        simulated_e4.trip_signed = MC_TRIP_Q24;
        pl.status = AX04B_INHIBIT_LATCHED;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT && e4.first_sample == pl.feedback.id &&
               e4.first_phase == 1 && e4.first_signed_q24 == (int32_t)MC_TRIP_Q24 &&
               e4.first_peak_q24 == MC_TRIP_Q24 && e4.first_i_limit_q24 == MC_TRIP_Q24);
        assert(!e4.first_speed_valid && !e4.first_speed_um_s);
        printf("TRIP previous_um_s=800 first_speed_valid=%u\n", e4.first_speed_valid);
        printf("TRIP sample=%u reason=%u peak=%u threshold=%u armed=%u\n", e4.first_sample,
               e4.first_reason, e4.first_peak_q24, e4.first_i_limit_q24, safety.armed);
        test_peak = 0x80000000u;
        advance_frames(3);
        ok(AX05A_STOP);
        advance_frames(3);
        assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT && e4.first_sample == simulated_e4.trip_id &&
               !e4.first_speed_valid);
        ok(AX05A_ACK_FAULT);
        assert(!aligned && !referenced && !safety.armed && e4.state == E4_STOP);
        assert(act(AX05A_ARM_MBDL4, 0, 0).decision != AX05A_ACCEPTED);
    } else if (!strcmp(name, "r5-current")) {
        test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT && e4.first_peak_q24 == MC_TRIP_Q24 &&
               !pl.io_enable && e4.first_v_limit_um_s == 0);
    } else if (!strcmp(name, "stage")) {
        pl.version++;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_STAGE && !pl.io_enable);
    } else if (!strcmp(name, "invalid")) {
        simulated_e4.flags &= ~8u;
        advance_frames(1);
        assert(e4.first_reason == AX04B_STOP_BUS && !pl.io_enable);
    } else {
        relay_required = true;
        advance_frames(MC_ALIGN_N + 500);
        assert(e4.state == E4_READY && e4.align_frames == MC_ALIGN_N && e4.angle_switched &&
               e4.probe.seen == 63 && e4.drop_count == pl.feedback.raw_count && e4.hold_count != e4.drop_count && !selection_confirmed);
        assert(!ax05a_an706_calibration(2, 26) && !ax05a_an706_calibration(8, 0) &&
               !motor_control_qep_feedback_enable());
        assert(act(AX05A_REFERENCE, 0, 0).decision != AX05A_ACCEPTED);
        assert(act(AX05A_CAUSE_CLEARED, 0, 0).decision != AX05A_ACCEPTED);
        if (!strncmp(name, "speed-ready", 11)) {
            observe_speed(name, name[11] == '-' ? -1 : 1, 10);
            assert(safety.armed && drive.adopted == 1 && !e4_start_feedback());
            return 0;
        }
        if (!strcmp(name, "ready-end")) {
            relay_required = false;
            ok(AX05A_END);
            advance_frames(110);
            assert(e4.state == E4_STOP && !pl.io_enable && e4.relay_off_sample &&
                   !e4.pwm_off_sample && pl.stops == 2 && !e4.first_reason);
            puts("PASS ready-end");
            return 0;
        }
        if (!strncmp(name, "ptp-", 4)) {
            selection(AX05A_POSITION, 0);
            ok(AX05A_ENABLE);
            advance_frames(3);
            ok(AX05A_START);
            advance_frames(600);
            const Ax05aReply ptp = motor_control_submit((Ax05aRequest){
                .schema = AX05A_SCHEMA, .action = AX05A_PTP, .selected_revision = revision,
                .mode = AX05A_POSITION, .position_mm = e4.drop_position_mm, .plan = {
                    .repeat = 1, .b_mm = e4.drop_position_mm + 1.0, .v_pos = 20, .v_traj = 10, .a_traj = 200, .j_traj = 1000
                }
            });
            assert(ptp.decision == AX05A_ACCEPTED);
            advance_frames(1000);
            assert(e4.ptp.phase == PTP_MOVING && e4.ptp.leg == PTP_TO_B &&
                   last_ps()->adopted_revision == ptp.accepted_revision);
            relay_required = false;
            if (!strcmp(name,"ptp-stop")) {
                ok(AX05A_STOP);
                assert(e4.state == E4_STOP);
            } else if (!strcmp(name,"ptp-fault")) {
                test_peak = 0x80000000u | (MC_TRIP_Q24 << 4);
                advance_frames(1);
                assert(e4.first_reason == AX04B_STOP_PHASE_CURRENT);
            } else {
                t11_status_received();
                for (unsigned i = 0; i < MC_HEARTBEAT_N; ++i) frame(true);
                assert(e4.first_reason == AX04B_STOP_HOST_TIMEOUT);
            }
            advance_frames(2000);
            /* ps_history retains the last valid packet through STOP. Verify
             * the live command slot and the cleared drive permissions. */
            assert(!safety.armed && !aligned && !referenced && !selection_confirmed &&
                   !move_pending_revision && !pl.io_enable && !e4.ptp.cycles &&
                   e4.ptp.phase == PTP_CANCELLED && command_slots[active_command].online_mode == AX05A_IDLE);
            printf("PASS %s phase=%u cycles=%u reason=%u\n", name, e4.ptp.phase, e4.ptp.cycles, e4.first_reason);
            return 0;
        }
        if (!strcmp(name, "lost")) {
            relay_required = false;
            t11_status_received();
            for (unsigned i = 0; i < MC_HEARTBEAT_N; ++i) {
                (void)ax05a_control_status();
                frame(true);
                assert(safety.armed == (i + 1 != MC_HEARTBEAT_N));
            }
            assert(e4.first_reason == AX04B_STOP_HOST_TIMEOUT && !pl.io_enable);
            mbdl4_disconnected();
            advance_frames(3);
            assert(!safety.armed && !aligned && !referenced && e4.state == E4_FAULT);
            assert(act(AX05A_START, 0, 0).decision != AX05A_ACCEPTED);
            printf("PASS lost %u frames\n", MC_HEARTBEAT_N);
            return 0;
        }
        selection(AX05A_SPEED, 8);
        ok(AX05A_ENABLE);
        advance_frames(3);
        ok(AX05A_START);
        advance_frames(1000);
        assert(e4.state == E4_RUN && pl.offered_iq != 0);
        if (!strncmp(name, "run-fault-", 10)) {
            relay_required = false;
            bus_fault(name);
            return 0;
        }
        if (!strcmp(name, "cycle")) {
            bus_frame(48);
            bus_frame(51);
            bus_frame(43);
            assert(e4.state == E4_RUN && !e4.first_reason && safety.armed);
        }
        if (!strncmp(name, "speed-over", 10)) {
            const int sign = name[10] == '+' ? 1 : -1;
            pl.feedback.raw_count += sign * 499;
            advance_frames(1);
            assert(e4.state == E4_RUN && um_s(drive.speed) == sign * 99800);
            relay_required = false;
            pl.feedback.raw_count += sign * 2;
            advance_frames(1);
            const E4Peak p = e4.speed_peaks[10 + AX05A_SPEED];
            assert(e4.first_reason == AX04B_STOP_SPEED && !pl.io_enable &&
                   e4.first_speed_um_s == sign * 100200 && e4.first_v_limit_um_s == 100000 &&
                   p.valid && p.trip_enabled && p.speed_um_s == e4.first_speed_um_s && p.sample == e4.first_sample);
            printf("PASS %s speed 99.8, trip=%d um/s sample=%u\n", name, p.speed_um_s, p.sample);
            return 0;
        }
        if (!strncmp(name, "speed-run", 9)) {
            relay_required = false;
            const int sign = name[9] == '+' ? 1 : -1;
            pl.feedback.raw_count += sign * 500;
            advance_frames(1);
            assert(e4.first_reason == AX04B_STOP_SPEED && !pl.io_enable && e4.first_speed_um_s == sign * 100000);
            printf("PASS %s trip=%d um/s\n", name, e4.first_speed_um_s);
            return 0;
        }
        ok(AX05A_PAUSE);
        if (!strcmp(name, "stop") || !strcmp(name, "fault")) {
            advance_frames(200);
            assert(e4.state == E4_STOPPING);
            relay_required = false;
            if (!strcmp(name, "stop")) {
                ok(AX05A_STOP);
                assert(e4.state == E4_STOP);
            } else {
                pl.feedback.fault = 14;
                advance_frames(1);
                assert(e4.first_reason == AX04B_STOP_FEEDBACK && e4.first_fault == 14);
            }
            assert(!safety.armed && !pl.io_enable && !(simulated_drive & 31));
        } else if (!strcmp(name, "timeout")) {
            relay_required = false;
            /* A mismatched PL receipt on the shutdown path is still fatal. */
            while (drive.sent == 7 && safety.armed) advance_frames(1);
            assert(drive.sent == 3 && !e4.first_reason);
            pl.version++;
            advance_frames(1);
            assert(e4.first_reason == AX04B_STOP_STAGE && !pl.io_enable);
        } else {
            test_peak = 0x80000000u | (3355443u << 4);
            advance_frames(200);
            assert(e4.step == E4_DECEL && (simulated_drive & 15u) == 15u && !e4.break_mask);
            advance_frames(700);
            advance_frames(330);
            assert(e4.state == E4_READY && !selection_confirmed && !selected.online_revision);
            /* Unpowered position drift during READY must not be undone on restart. */
            for (unsigned i = 0; i < 70; ++i) {
                ++pl.feedback.raw_count;
                advance_frames(1);
            }
            advance_frames(200);
            selection(AX05A_POSITION, 0);
            ok(AX05A_ENABLE);
            advance_frames(3);
            ok(AX05A_START);
            advance_frames(4);
            assert(act(AX05A_SETPOINT, 8, 0).decision != AX05A_ACCEPTED);
            advance_frames(600);
            assert(e4.state == E4_RUN && !pl.offered_id && !pl.offered_iq);
            assert(fabs(AXU5EV_Motor_Control_System_Y.runtime_frame[12] - e4.drop_position_mm - .07) < 1e-9);
            printf("POSITION rebase=%.3f mm, Iq_ref_Q24=%u\n",
                   AXU5EV_Motor_Control_System_Y.runtime_frame[12], pl.offered_iq);
            assert(act(AX05A_SETPOINT, 8, 0).decision == AX05A_ACCEPTED);
            advance_frames(2000);
            assert(AXU5EV_Motor_Control_System_DW.move_busy != 0);
            ok(AX05A_PAUSE);
            advance_frames(2600);
            assert(e4.state == E4_READY && !AXU5EV_Motor_Control_System_DW.move_busy);
            selection(AX05A_POSITION, 0);
            ok(AX05A_ENABLE);
            advance_frames(3);
            ok(AX05A_START);
            advance_frames(600);
            assert(!pl.offered_iq && fabs(AXU5EV_Motor_Control_System_Y.runtime_frame[12] - e4.drop_position_mm - .07) < 1e-9);
            assert(act(AX05A_SETPOINT, -8, 0).decision == AX05A_ACCEPTED);
            assert(move_pending_revision);
            ok(AX05A_END);
            assert(!move_pending_revision && host_receipt_status == 7);
            relay_required = false;
            advance_frames(500);
            assert(e4.state == E4_STOP && !safety.armed && !pl.io_enable);
            assert(e4.exit_sample < e4.pwm_off_sample && e4.pwm_off_sample < e4.en_off_sample &&
                   e4.en_off_sample < e4.relay_off_sample);
            assert(pl.arms == 1 && pl.clears == 1 && pl.stops == 2);
        }
    }
    if (formal_sum) {
        const unsigned all = ((1u << E4_FAULT) - 1u) & ~((1u << E4_CALIBRATION) | (1u << E4_STOP));
        assert(!e4.first_reason && positive_states == all && negative_states == all);
        printf("i_sum +125/-150 mA accepted, states=0x%x/0x%x, peak exit check retained\n",
               positive_states, negative_states);
    }
    printf("PASS %s state=%u reason=%u frame=%u\n", name, e4.state, e4.first_reason, counters.frames);
    return 0;
}
