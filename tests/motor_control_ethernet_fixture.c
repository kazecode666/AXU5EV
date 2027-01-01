/* Share the real R5 application and existing simulated PL feedback. */
#undef MOTOR_CONTROL_ETHERNET
#include "../verification/experiment/ax04b/test_r5_runtime.c"

#include "motor_control_ethernet.h"

#if defined(_WIN32)
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

#if AX04B_BUILD_MODE == 3
static uint32_t active_enable, active_bias[AN706_LANES], active_version[AN706_LANES];
#endif

#ifdef E4_CONTROL
/* Simulated MMIO inputs only. Activation, calibration transactions and
 * heartbeat decisions are always taken by the production firmware. */
static FILE *irq_log;
static const uint32_t *probe_qep;
static unsigned probe_length;

/* Test-only, replaces the host plant with a frozen raw encoder stream. */
EXPORT void fixture_e4_replay(const uint32_t *counts, unsigned length)
{
    fixture_locked = true;
    probe_qep = counts;
    probe_length = length;
}

EXPORT void fixture_e4_log(const char *name)
{
    if (name) {
        irq_log = fopen(name, "wx");
        assert(irq_log);
        fprintf(irq_log, "frame,id,tick,state,step,target,sent,adopted,version,applied_version,applied_target,CTRL,REL,EN,PWM_EN,flags,mask,config,zero,bus,reason\n");
    } else if (irq_log) {
        fclose(irq_log);
        irq_log = NULL;
    }
}
static unsigned zero_frames;
static uint32_t config_version, zero_version, bus_version;
static uint32_t e4_fault_code = 8u;
static int32_t phase_delta;
static const int32_t zero_codes[3] = {10813, 10812, 10814};
static int32_t sample_codes[3] = {10813, 10812, 10814};
static double stator_alpha, stator_beta, integrator_d, integrator_q;
static int injected_phase, injected_count;

/* Common signed current in counts. A positive current now requires a
 * negative raw-code offset. This stimulus replaces the electrical load. */
EXPORT void fixture_e4_phase_delta(int counts)
{
    assert(!counts || zero_version);
    assert(counts >= -19 && counts <= 19);
    phase_delta = -counts;
    int32_t current = counts * (int32_t)MC_I_Q24;
    simulated_e4.sum = (uint32_t)(3 * current);
    test_peak = 0x80000000u | ((uint32_t)(current < 0 ? -current : current) << 4);
}

/* One ADC outlier on the next sample, specified as signed raw minus bias. */
EXPORT void fixture_e4_trip(int phase, int counts)
{
    assert(phase >= 1 && phase <= 3 && abs(counts) >= 433 && abs(counts) <= 2000);
    injected_phase = phase;
    injected_count = counts;
}

EXPORT void fixture_e4_fault(uint32_t code) { e4_fault_code = code; }
EXPORT uint32_t fixture_e4_resets(void) { return simulated_e4.reset_writes; }
EXPORT uint32_t fixture_e4_power_requests(void) { return pl.clears + pl.arms; }
/* Stimulus only. An ideal meter uses a fixed synthetic transfer curve.
 * A raw injection instead describes the converter word directly. */
static int32_t ch5_raw = 3656;
EXPORT void fixture_e4_raw(int counts)
{
    assert(INT16_MIN <= counts && counts <= INT16_MAX);
    ch5_raw = counts;
}

EXPORT void fixture_e4_bus(uint32_t mv)
{
    const uint32_t counts = (((uint64_t)mv << 24) + 500u * MC_U_Q24) / (1000u * MC_U_Q24);
    fixture_e4_raw((int)(2048u + counts));
}

/* Simulate a faulty PL gain on the next independent commit. */
EXPORT void fixture_e4_gain_error(int delta) { simulated_e4.gain_error = (uint32_t)delta; }

static bool convert_ch5(void)
{
    simulated_e4.bus = 0;
    simulated_e4.aux &= ~1u;
    const int32_t gain = (int32_t)simulated_e4.active_gain;
    if (!(active_enable & 16u) || gain <= 0 || ch5_raw == INT16_MIN || ch5_raw == INT16_MAX)
        return false;
    const int64_t delta = ch5_raw * INT64_C(65536) - (int32_t)active_bias[4];
    if (delta < 0) {
        if (delta >= -32768) simulated_e4.aux |= 1u;
        return false;
    }
    /* T10 CH5: test the sign before rounding and round Q40 to even. */
    const uint64_t product = (uint64_t)delta * (uint32_t)gain;
    const uint64_t q24 = (product + 32767u + ((product >> 16) & 1u)) >> 16;
    if (q24 > UINT32_MAX) return false;
    simulated_e4.bus = (uint32_t)q24;
    return true;
}

/* Quantize the previous interval's stator current before the next IRQ.
 * Use the configured gains, with no sign correction after conversion. */
static void phase_sample_step(void)
{
    const double phases[] = {stator_alpha, -0.5 * stator_alpha + 0.866025403784 * stator_beta,
                           -0.5 * stator_alpha - 0.866025403784 * stator_beta};
    int32_t currents[3] = {0};
    uint32_t peak = 0, phase = 0;
    simulated_e4.sum = 0;
    for (int i = 0; i < 3; ++i) {
        const int32_t gain = (int32_t)an706_shadow[5 + i];
        int32_t delta = phase_delta;
        if (zero_version && !phase_delta) delta = (int32_t)lround(phases[i] * 0x1p24 / gain);
        if (injected_phase == i + 1) delta = injected_count;
        sample_codes[i] = zero_codes[i] + delta;
        if (!zero_version) continue;
        currents[i] = delta * gain;
        simulated_e4.sum += (uint32_t)currents[i];
        const uint32_t magnitude = (uint32_t)abs(currents[i]);
        if (magnitude > peak) { peak = magnitude; phase = i + 1; }
    }
    injected_phase = 0;
    test_peak = 0x80000000u | (peak << 4);
    if (safety.armed && !simulated_e4.trip && peak >= MC_TRIP_Q24) {
        simulated_e4.trip = 1;
        simulated_e4.trip_id = pl.feedback.id + AX04B_ID_STEP;
        simulated_e4.peak = peak;
        simulated_e4.trip_phase = 0x1f00u | phase;
        simulated_e4.trip_signed = (uint32_t)currents[phase - 1];
        memcpy(simulated_e4.trip_samples, currents, sizeof(currents));
        simulated_e4.trip_samples[3] = (uint32_t)sample_codes[0] | ((uint32_t)sample_codes[1] << 16);
        simulated_e4.trip_samples[4] = (uint32_t)sample_codes[2];
        simulated_e4.trip_samples[5] = (uint16_t)ch5_raw;
        simulated_e4.trip_samples[6] = simulated_e4.bus;
        pl.status |= AX04B_INHIBIT_LATCHED;
        pl.status &= ~(uint32_t)AX04B_ARMED;
        simulated_drive &= ~31u;
    }
}

static void adc_step(void)
{
    if (an706_shadow[12] == 1u) {
        config_version = an706_shadow[11];
        active_enable = an706_shadow[10];
        for (unsigned i = 0; i < AN706_LANES; ++i) active_bias[i] = an706_shadow[i];
        zero_version = zero_frames = bus_version = 0;
        fixture_e4_phase_delta(0);
        an706_shadow[12] = 0;
    } else if (an706_shadow[12] == 16u) {
        bus_version = an706_shadow[11];
        active_enable = an706_shadow[10];
        active_bias[4] = an706_shadow[4];
        an706_shadow[12] = 0;
    } else if (an706_shadow[12] == 2u) {
        zero_frames = 1024;
        fixture_e4_phase_delta(0);
        zero_version = 0;
        an706_shadow[12] = 0;
    }
    pl.feedback.fault = pl.io_enable ? e4_fault_code : 0;
    const bool bus = convert_ch5();
    const bool foc = bus && simulated_e4.bus >= (12u << 24) && simulated_e4.bus <= (60u << 24);
    pl.feedback.quality = zero_version && foc ? 0x8fu : 0x81u;
    pl.feedback.config_version = bus_version;
    pl.feedback.calibration_version = zero_version ? zero_version : config_version;
    simulated_e4.flags = (active_enable << 10) | (bus ? 8u : 0u) | (zero_frames ? 16u :
                          zero_version ? ((1024u << 16) | 39u) : config_version ? 7u : 0u);
    if (zero_version) simulated_drive |= 32u;
    else simulated_drive &= ~32u;
    if (zero_frames && !--zero_frames) zero_version = an706_shadow[11];
    phase_sample_step();
}

/* The P300 IRQ can precede the P2509 diagnostic latch in the same slot.
 * Leave the previous observation intact until fixture_advance(0, 0). */
EXPORT void fixture_e4_irq_before_diag(int counts)
{
    fixture_e4_raw(counts);
    adc_step();
    frame(true);
}
#endif

static void observe(void)
{
    set_observation(pl.feedback.id, pl.feedback.tick);
    observation_seq = pl.feedback.sequence;
    observation[77] = AX05A_DQ_IDENT;
    observation[73] = 0x00080000u;
    observation[74] = 0xfff80000u;
    observation[75] = 0x00800000u;
    observation[76] = 0xff600000u;
#ifdef AX04B_QEP_FEEDBACK
    observation[2] &= ~(1u << 7);
    observation[78] = (1u << 10) | (pl.io_enable << 11) | (1u << 6);
#endif
    if (ax04b_build_mode == AX04B_REAL) {
        observation[41] = 0u; /* Inhibited REAL has no qualified FOC capture. */
    }
#if AX04B_BUILD_MODE == 3
    memset(observation, 0, sizeof(observation));
    observation[0] = AN706_DIAG_IDENT;
    observation[1] = AN706_DIAG_SCHEMA;
    observation[2] = 0xffu;
    observation[3] = pl.feedback.id;
    observation[4] = (uint32_t)pl.feedback.tick;
    observation[5] = (uint32_t)(pl.feedback.tick >> 32);
    observation[6] = 0xfffe0001u;
    observation[7] = 0xfffc0003u;
    observation[8] = 0u;
    observation[10] = 0x01000000u;
    observation[11] = 0xfe000000u;
    observation[12] = 0x03000000u;
    observation[13] = 0xff000000u;
    observation[15] = 0x02000000u;
    observation[17] = 7u;
    observation[24] = (uint32_t)-125;
    observation[26] = (pl.feedback.fault << 20) | (active_enable << 15) | 3u;
#ifdef E4_CONTROL
    /* Repeatable synthetic phase currents and a signed CH5 raw sample.
     * The fixture supplies the PL accumulator's receipt, not a board result. */
    observation[2] = 0xc0u | (zero_frames ? (1u << 12) : 0u) |
        (zero_version ? 1u << 17 : 0u) | (active_enable & 8u) |
        ((simulated_e4.flags & 8u) << 1) |
        (config_version && !zero_frames ? 39u : 0u);
    observation[6] = ((uint32_t)sample_codes[1] << 16) | (uint32_t)sample_codes[0];
    observation[7] = (uint32_t)sample_codes[2];
    observation[8] = (uint16_t)ch5_raw;
    observation[15] = 0;
    for (unsigned i = 0; i < 3; ++i) {
        const int32_t raw = sample_codes[i];
        if (zero_version) active_bias[i] = (uint32_t)zero_codes[i] << 16;
        observation[10 + i] = (uint32_t)((((int64_t)raw << 16) - (int32_t)active_bias[i]) *
                                         (int32_t)an706_shadow[5 + i] / 65536);
        observation[15] += observation[10 + i];
    }
    observation[16] = (int32_t)observation[15] < 0 ? UINT32_MAX : 0;
    observation[14] = simulated_e4.bus;
    observation[23] = zero_version ? 1024u : 1024u - zero_frames;
    if (!zero_version && !zero_frames) observation[23] = 0;
    observation[24] = pl.feedback.raw_count;
    for (unsigned i = 0u; i < AN706_LANES; ++i)
        observation[17 + i] = active_version[i] = (zero_version && i < 3) ? zero_version : i == 4 ? bus_version : config_version;
#endif
    observation[27] = (uint32_t)-123;
    observation[28] = 100u;
    for (unsigned i = 0u; i < AN706_LANES; ++i) {
        observation[34u + i] = active_bias[i];
        observation[i < 2u ? 39u + i : 75u + i] = active_version[i];
    }
#endif
}

EXPORT void fixture_boot(void)
{
    boot();
#ifdef E3_PROFILE
    simulated_drive = e3_left = e3_writes = 0;
#endif
#if AX04B_BUILD_MODE == 3
#ifdef E4_CONTROL
    active_enable = 0;
    fixture_e4_phase_delta(0);
    memset(active_bias, 0, sizeof(active_bias));
    memset(active_version, 0, sizeof(active_version));
#else
    active_enable = 31u;
    for (unsigned i = 0u; i < AN706_LANES; ++i) {
        active_bias[i] = i == 0u ? 6553600u : 0u;
        active_version[i] = i < 3u ? 19u : 7u;
    }
#endif
    pl.feedback.quality = 0x81u;
    pl.feedback.fault = AX04B_AN706_FAULT;
    frame(true);
    frame(true);
#else
    qualified_history();
#endif
#ifdef AX04B_QEP_FEEDBACK
    pl.feedback.fault = AX04B_ERRI | AX04B_ERRU;
    pl.feedback.quality &= ~(uint32_t)AX04B_CURRENT_VALID;
    pl.feedback.calibration_version = 0u;
    frame(true);
#endif
    observe();
    motor_control_net_identity(ax04b_application_id, ax04b_build_mode, 1000);
}

#if AX04B_BUILD_MODE == 3
EXPORT void fixture_an706(uint32_t fault, uint32_t adc_quality, uint32_t frame_quality, unsigned variant)
{
    pl.feedback.fault = fault;
    pl.feedback.quality = frame_quality;
    if (variant == 4u) pl.status |= AX04B_LIVE_INVALID;
    else pl.status &= ~(uint32_t)AX04B_LIVE_INVALID;
    frame(true);
    observe();
    observation[2] = adc_quality;
    if (variant == 1u || variant == 2u) {
        observation[41] = 3u;
        observation[42] = observation[3];
        observation[43] = observation[4] + (variant == 1u ? 0u : 5000u);
        observation[44] = observation[5];
        observation[55] = 0x30000000u;
    } else if (variant == 3u) {
        observation[1] = 3u;
    } else if (variant == 5u) {
        observation[3] -= 1000u;
        observation[4] -= 10000u;
    }
}

EXPORT uint32_t fixture_an706_register(unsigned index)
{
    assert(index < sizeof(an706_shadow) / sizeof(an706_shadow[0]));
    return an706_shadow[index];
}

EXPORT void fixture_an706_safe(void)
{
    assert(!safety.armed && pl.arms == 0u && pl.clears == 0u &&
           !(pl.offered_flags & (OUTPUT_BITS | AX04B_F_RESET)));
}

static uint32_t fixture_encoder_direction;

EXPORT void fixture_an706_direction(bool reverse)
{
    fixture_encoder_direction = reverse ? AX04B_ENCODER_REVERSE : 0u;
}

EXPORT void fixture_an706_qep(uint32_t count, uint32_t fault, unsigned frames)
{
    pl.feedback.raw_count = count;
    pl.feedback.fault = fault;
    pl.feedback.quality = 0x81u | fixture_encoder_direction;
    for (unsigned i = 0u; i < frames; ++i) {
        frame(true);
    }
    observe();
    observation[24] = count;
}

EXPORT void fixture_an706_refresh(void)
{
    frame(true);
    observation[3] = pl.feedback.id;
    observation[4] = (uint32_t)pl.feedback.tick;
    observation[5] = (uint32_t)(pl.feedback.tick >> 32);
    observation_seq = pl.feedback.sequence;
}

/* Explicit fixture outcome. This exercises firmware wire and operator workflow;
 * RTL calibration behavior has its separate T4 numeric/1024-frame evidence. */
EXPORT void fixture_an706_calibration(unsigned outcome)
{
    frame(true);
    frame(true);
    const uint32_t version = an706_shadow[11];
    if (outcome == 1u) {
        active_enable = an706_shadow[10];
        for (unsigned i = 0; i < AN706_LANES; ++i) active_bias[i] = an706_shadow[i];
        for (unsigned i = 0u; i < AN706_LANES; ++i) {
            active_bias[i] = an706_shadow[i];
            active_version[i] = version;
        }
    } else if (outcome == 3u) {
        active_bias[0] = 6553600u;
        active_bias[1] = (uint32_t)-3932160;
        active_bias[2] = (uint32_t)-1310720;
        active_version[0] = active_version[1] = active_version[2] = version;
    } else if (outcome == 6u) {
        active_enable = 0u;
    }
    observe();
    if (outcome == 2u) {
        observation[2] = 0xd8u | (1u << 12);
        observation[23] = 512u;
    } else if (outcome == 3u) {
        observation[2] = 0xd8u | (1u << 17);
        observation[23] = 1024u;
    } else if (outcome == 4u) {
        observation[2] |= 1u << 13;
    } else if (outcome == 5u) {
        observation[2] |= 1u << 15;
    } else if (outcome == 6u) {
        observation[2] = 0x80u;
    } else if (outcome == 7u) {
        observation[2] |= (1u << 15) | (1u << 16);
    } else if (outcome == 8u) {
        /* ABORT resets cal_count, but it leaves a prior commit and CAL_DONE. */
        observation[2] = 0xd8u | (1u << 17);
        observation[23] = 0u;
    }
}

/* Generated Runtime exercise with simulated qualified inputs; no board transport. */
static Ax04bModelResult fixture_travel_run(Ax04bFeedback *feedback, const Ax04bCommand *command,
    unsigned frames, bool clear_fault)
{
    Ax04bModelResult result;
    for (unsigned i = 0u; i < frames; ++i) {
        ax04b_model_run(feedback, command, false, clear_fault, false, false, false, &result);
        feedback->id += AX04B_ID_STEP;
        feedback->tick += AX04B_TICK_STEP;
    }
    return result;
}

EXPORT void fixture_an706_travel(void)
{
    for (int direction = -1; direction <= 1; direction += 2) {
        for (int outward = 0; outward <= 1; ++outward) {
            ax04b_model_initialize();
            Ax04bFeedback frame = {.raw_count = (uint32_t)(direction * 110001),
                .quality = 0x8fu, .fault = AX04B_AN706_FAULT_KNOWN, .an706 = true,
                .qep_feedback_qualified = true};
            Ax04bCommand command = {.relcon = true, .encon = true};
            const double speed = direction * (outward ? 0.5 : -0.5);
            command.frame[AX04B_CMD_SPEED] = speed;
            command.frame[AX04B_CMD_SPEED_LOOP] = 1.0;
            command.frame[AX04B_CMD_PWM] = 1.0;
            Ax04bModelResult result = fixture_travel_run(&frame, &command, 1300u, false);
            assert(result.position_valid && result.speed_valid);
            assert(fabs(result.position_mm - direction * 110.001) < 1e-9);
            assert(fabs(result.speed_ref_mm_s - (outward ? 0.0 : speed)) < 1e-9);
            assert(result.value[7] == 1.0);
        }

        ax04b_model_initialize();
        Ax04bFeedback frame = {.raw_count = (uint32_t)(direction * 120000),
            .quality = 0x8fu, .fault = AX04B_AN706_FAULT_KNOWN, .an706 = true,
            .qep_feedback_qualified = true};
        Ax04bCommand command = {.relcon = true, .encon = true};
        command.frame[AX04B_CMD_PWM] = 1.0;
        Ax04bModelResult result = fixture_travel_run(&frame, &command, 70u, false);
        assert(result.position_valid && fabs(result.position_mm - direction * 120.0) < 1e-9);
        assert(result.value[5] == 0 && result.value[7] == 0);
        command.frame[AX04B_CMD_PWM] = 0.0;
        result = fixture_travel_run(&frame, &command, 1u, true);
        assert(result.value[7] == 0);
        frame.raw_count = (uint32_t)(direction * 100000);
        result = fixture_travel_run(&frame, &command, 70u, false);
        assert(result.value[7] == 0);
        result = fixture_travel_run(&frame, &command, 1u, true);
        assert(result.value[5] == 0 && result.value[7] == 1);
    }
}

#endif

#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
#ifdef MBDL4_CONTROL
EXPORT unsigned fixture_packets(uint32_t *out)
{
    memcpy(out, packets, packet_count * sizeof(packets[0]));
    return packet_count;
}

EXPORT void fixture_drive_phase(unsigned phase) { pl.phase = phase; }
EXPORT unsigned fixture_stop_reason(void) { return safety.reason; }
EXPORT void fixture_peak(unsigned value) { test_peak = value; }
EXPORT int fixture_check_trip(uint32_t sample, int valid, double speed)
{
    return (int)measured_trip(sample, valid != 0, speed);
}
EXPORT unsigned fixture_trip(void) { return trip_latch; }
EXPORT unsigned fixture_running_frames(void) { return running_frames; }
EXPORT void fixture_drop(void) { mbdl4_disconnected(); }
#ifdef E4_CONTROL
EXPORT void fixture_advance(unsigned frames, uint32_t now_ms);
#endif
EXPORT void fixture_move(int step, unsigned frames)
{
    for (unsigned i = 0; i < frames; ++i) {
        pl.feedback.raw_count += (uint32_t)step;
#ifdef E4_CONTROL
        fixture_advance(1, 0);
#else
        frame(true);
#endif
    }
}
#endif

EXPORT int32_t fixture_iq_q24(void)
{
    return (int32_t)pl.offered_iq;
}

EXPORT unsigned fixture_preview_flags(void)
{
    return pl.offered_flags & OUTPUT_BITS;
}
#endif

#ifdef E3_PROFILE
EXPORT int fixture_bad_pl(uint32_t id) {
    wrong_pl = id;
    int refused = ax04b_firmware_main() == 1 && !pl.stops && !pl.io_enable;
    wrong_pl = 0;
    return refused;
}
EXPORT void fixture_fault(uint32_t value) { pl.feedback.fault = value; }
EXPORT uint32_t fixture_writes(void) { return e3_writes; }
#endif
#ifdef E4_CONTROL
/* Offline P2509 test double only. The production ERT, supervisor and command
 * words run above. A balanced RL test load exercises changing ADC and
 * dq diagnostics in the GUI. The actual FPGA datapath is tested separately
 * in RTL. QEP is stationary unless explicitly stimulated by fixture_move. */
static void e4_observe_foc(const uint32_t *ref)
{
    const double bus = simulated_e4.bus * 0x1p-24;
    if (!safety.armed || !(ref[6] & AX04B_PWM_ENABLE) || !(pl.status & AX04B_ACTIVE_VALID) ||
        pl.applied_version != ref[7] || bus < 12 || bus > 60) {
        stator_alpha = stator_beta = integrator_d = integrator_q = 0;
        return;
    }
    const bool voltage = (ref[6] & E4_OPEN_VOLTAGE) != 0;
    const double d = (int32_t)ref[0] * 0x1p-24, q = (int32_t)ref[1] * 0x1p-24;
    const double turn = 0x1.921fb54442d18p+2;
    double theta = ax04b_join_words(ref[4], ref[5]) * 0x1p-32;
    if (!(ref[6] & AX04B_FIXED_ANGLE))
        theta += (int32_t)(pl.feedback.raw_count - simulated_zero) * turn / 30000;
    else if (!(ref[6] & E4_TEST_ANGLE)) theta = 0;
    theta = fmod(theta + turn * 5, turn);
    const double cosine = cos(theta), sine = sin(theta);
    const double ia = (int32_t)observation[10] * 0x1p-24;
    const double ib = (int32_t)observation[11] * 0x1p-24;
    const double ic = (int32_t)observation[12] * 0x1p-24;
    const double alpha = (2 * ia - ib - ic) / 3, beta = (ib - ic) / sqrt(3);
    const double id = alpha * cosine + beta * sine, iq = beta * cosine - alpha * sine;
    const bool reset = (ref[6] & AX04B_PI_RESET) != 0 || phase_delta;
    if (reset) integrator_d = integrator_q = 0;
    const double raw_d = voltage ? d : reset ? 0 : 59 * (d - id) + integrator_d;
    const double raw_q = voltage ? q : reset ? 0 : 59 * (q - iq) + integrator_q;
    const double limit = 0.9 * bus / sqrt(3), magnitude = hypot(raw_d, raw_q);
    const double scale = magnitude > limit ? limit / magnitude : 1;
    const double ud = raw_d * scale, uq = raw_q * scale;
    if (!reset) {
        integrator_d += 0.725 * (d - id) + 0.01228813559 * (ud - raw_d);
        integrator_q += 0.725 * (q - iq) + 0.01228813559 * (uq - raw_q);
    }
    const double a = ud * cosine - uq * sine, b = uq * cosine + ud * sine;
    const double phase[] = {a, -0.5 * a + 0.866025403784 * b, -0.5 * a - 0.866025403784 * b};
    const double center = 0.5 * (fmax(a, fmax(phase[1], phase[2])) + fmin(a, fmin(phase[1], phase[2])));
    observation[41] = 3u | ((uint32_t)voltage << 8);
    observation[42] = observation[63] = observation[64] = pl.feedback.id;
    observation[43] = observation[4];
    observation[44] = observation[5];
    observation[45] = pl.applied_version;
    observation[49] = ref[0];
    observation[50] = ref[1];
    const uint64_t angle = (uint64_t)llround(theta * 0x1p32);
    observation[51] = (uint32_t)angle;
    observation[52] = (uint32_t)(angle >> 32);
    observation[55] = simulated_e4.bus;
    for (int i = 0; i < 3; ++i)
        observation[57 + i] = (uint32_t)lround((0.5 + (phase[i] - center) / bus) * 0x1p30);
    observation[73] = (uint32_t)lround(id * 0x1p20);
    observation[74] = (uint32_t)lround(iq * 0x1p20);
    observation[75] = (uint32_t)lround(ud * 0x1p20);
    observation[76] = (uint32_t)lround(uq * 0x1p20);
    observation[80] = (uint32_t)lround(raw_d * 0x1p20);
    observation[81] = (uint32_t)lround(raw_q * 0x1p20);
    stator_alpha += (a - 1.45 * stator_alpha) * 0.0001 / 0.0118;
    stator_beta += (b - 1.45 * stator_beta) * 0.0001 / 0.0118;
}
#endif

EXPORT void fixture_advance(unsigned frames, uint32_t now_ms)
{
    for (unsigned i = 0; i < frames; ++i) {
#ifdef E3_PROFILE
        if (pl.io_enable && (pl.feedback.fault == 8u ||
            (E3_PROFILE == 3 && (simulated_drive & 3u) == 0 && pl.feedback.fault >= 13u)))
            simulated_drive |= 64u;
        else {
            if (e3_left) simulated_drive |= 0x200u;
            simulated_drive &= ~71u;
            e3_left = 0;
        }
        if (e3_left && !--e3_left) simulated_drive = (simulated_drive & ~7u) | 0x600u;
#endif
#ifdef E4_CONTROL
        adc_step();
        if (probe_qep && drive.sent_mode == AX05A_ALIGNMENT && drive.sent == 7) {
            unsigned n = (unsigned)AXU5EV_Motor_Control_System_DW.k0;
            pl.feedback.raw_count = simulated_zero + probe_qep[n < probe_length ? n : probe_length - 1];
        }
        uint32_t p0[AX04B_REF_WORDS];
        memcpy(p0, pl.shadow, sizeof(p0));  /* the IRQ writes the next packet */
#endif
        frame(true);
#ifdef E4_CONTROL
        observe();
        pl.phase = 2510;
        e4_observe_foc(p0);
        host_history_publish();
        e4_fault_poll();
        if (e4_trace_active()) ax05a_trace_poll();
        if (irq_log) {
            fprintf(irq_log, "%u,%u,%llu,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                counters.frames, drive.id, (unsigned long long)pl.feedback.tick, e4.state, e4.step,
                e4.target, drive.sent, drive.adopted, drive.version, latest.applied_version, latest.applied_target,
                pl.io_enable, simulated_drive & 1u, simulated_drive >> 1 & 1u, simulated_drive >> 3 & 1u,
                e4.flags, active_enable, config_version, zero_version, bus_version, e4.first_reason);
        }
#endif
    }
#ifdef E4_CONTROL
    if (!frames && observation_seq != pl.feedback.sequence) {
        observe();
        host_history_publish();
    }
#else
    observe();
#endif
    motor_control_record_poll(now_ms);
}

#ifdef AX04B_QEP_FEEDBACK
EXPORT void fixture_assert_qep_readonly(void)
{
    assert(!real_gains_supplied && calibration_request_version == 0u &&
           pl.arms == 0u && pl.clears == 0u &&
           !(pl.offered_flags & (OUTPUT_BITS | AX04B_F_RESET)));
}
#endif

/* Exercise diagnostic rendering with explicitly selected simulated REAL inputs. */
EXPORT void fixture_real_diagnostics(unsigned calibrated, unsigned z_seen, unsigned illegal)
{
    assert(ax04b_build_mode == AX04B_REAL);
    pl.feedback.fault = AX04B_ERRI | AX04B_ERRU;
    pl.feedback.raw_count = (uint32_t)-123;
    frame(true);
    observe();
    observation[2] = (1u << 9) | 7u;
    observation[6] = 2667u;
    observation[7] = 2668u;
    observation[13] = observation[14] = 0u;
    observation[15] = 0u;
    observation[16] = pl.feedback.raw_count;
    observation[17] = (uint32_t)-45;
    observation[18] = (uint32_t)(pl.feedback.tick - 5000u);
    observation[19] = (uint32_t)((pl.feedback.tick - 5000u) >> 32);
    observation[20] = illegal;
    observation[78] = (pl.io_enable << 11) | (1u << 10) | (1u << 6);
    if (z_seen) observation[2] |= 1u << 10;
    if (calibrated) {
        assert(pl.io_enable);
        observation[2] |= (1u << 11) | 0xe0u;
        observation[13] = observation[14] = 1024u;
        observation[15] = 3u;
    }
}

#ifdef AX04B_TIMING
EXPORT void fixture_reject_late(void)
{
    pl.reject_next = AX04B_COMMIT_LATE;
}

EXPORT void fixture_check_timing_math(void)
{
    (void)timing_mask_start; /* The host copy substitutes IRQ primitives. */
    TimingWindow w = {0};
    ax04b_timing_start(&w, 1, 1, false);
    assert(!ax04b_timing_collect(&w, UINT64_MAX - 49999u));
    assert(ax04b_timing_collect(&w, 0u));
    TimingFrame first = {
        .id = {.seq = UINT32_MAX, .sample_id = UINT32_MAX - 499u,
            .version = UINT32_MAX, .target = 0u, .entry_phase = 79,
            .rate = TIMING_POSITION},
        .valid = true, .entry = UINT32_MAX - 10u, .read_done = 1, .model_done = 2,
        .accept_done = 6, .ack_begin = 7, .ack_done = 10, .irq_end = 12,
        .before_phase = 4900, .after_phase = 4987,
        .before_id = UINT32_MAX - 499u, .after_id = UINT32_MAX - 499u
    };
    ax04b_timing_observe(&w, &first, true);
    ax04b_timing_irq_end(&w, &first);
    TimingRange *range = w.ranges[TIMING_POSITION];
    assert(range[TIMING_READ].max == 12 && range[TIMING_IRQ].max == 23);
    assert(range[TIMING_UPPER].max == 4908 && range[TIMING_LOWER].max == 4825);
    TimingFrame next = {.id = {.pl_tick = 5000}, .applied_version = UINT32_MAX,
        .applied_coherent = true, .events = TIMING_INVALID};
    ax04b_timing_observe(&w, &next, true);
    assert(w.applied == 1 && w.receipt_errors == 0 && w.valid == 1 && w.invalid == 1);
    assert(w.ranges[TIMING_BASE][TIMING_MODEL].count == 0);
    TimingFrame late = {.id = {.pl_tick = 15000, .seq = 2, .sample_id = 1000,
        .result = AX04B_COMMIT_LATE}, .attempted = true, .overrun_delta = 1};
    ax04b_timing_observe(&w, &late, true);
    assert(w.missing == 1 && w.discontinuities == 1 && w.rejects == 1 && w.overruns == 1);
    next.id = (TimingIdentity){.seq = 3, .pl_tick = 20000, .sample_id = 1500,
        .version = 0u, .target = 2000};
    next.valid = true;
    ax04b_timing_observe(&w, &next, true);
    assert(w.unbracketed == 1);
    ax04b_timing_freeze(&w);
    assert(w.receipt_unresolved == 1 && !w.active);
}
#endif
