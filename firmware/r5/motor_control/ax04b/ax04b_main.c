#include "ax04b_adapter.h"
#include "ax04b_bsp.h"
#include "ax04b_registers.h"
#ifdef AX04B_TIMING
#include "ax04b_timing.h"
#endif
#ifdef AX05A_ONLINE
#include "ax05a_online.h"
#include <math.h>
#endif

#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "xil_cache.h"
#include "xil_exception.h"
#include "xil_io.h"
#include "xil_printf.h"
#include "xparameters.h"
#include "xscugic.h"
#ifdef MOTOR_CONTROL_ETHERNET
#include "motor_control_ethernet.h"
#endif

_Static_assert(AX04B_BUILD_MODE == AX04B_SELFTEST || AX04B_BUILD_MODE == AX04B_REAL ||
    AX04B_BUILD_MODE == AX04B_AN706,
    "Select a validated hardware candidate");
#ifdef AX04B_QEP_FEEDBACK
#ifndef AX05A_ONLINE
#error "QEP feedback requires the dedicated GEM3 diagnostic build"
#endif
_Static_assert(AX04B_BUILD_MODE != AX04B_SELFTEST, "QEP feedback requires physical IO");
#endif
/* ZynqMP Cortex-R5 BSP maps this PL aperture strongly ordered. */
_Static_assert(AX04B_MMIO_BASE >= UINT32_C(0x80000000) &&
    AX04B_MMIO_BASE < UINT32_C(0xc0000000) && (AX04B_MMIO_BASE & 0xfffu) == 0,
    "Realtime AXI slave must be in the Cortex-R5 PL aperture");
_Static_assert(AX04B_DIAG_BASE >= UINT32_C(0x80000000) &&
    AX04B_DIAG_BASE < UINT32_C(0xc0000000) && (AX04B_DIAG_BASE & 0xfffu) == 0 &&
    AX04B_DIAG_BASE != AX04B_MMIO_BASE, "Diagnostic AXI mapping must be distinct");
_Static_assert(AX04B_FABRIC_IRQ >= 32 && AX04B_FABRIC_IRQ <= 159,
    "GIC input must be a ZynqMP SPI INTID");

volatile const uint32_t ax04b_application_id = AX04B_APPLICATION_ID;
volatile const uint32_t ax04b_mmio_base = AX04B_MMIO_BASE;
volatile const uint32_t ax04b_fabric_irq = AX04B_FABRIC_IRQ;
volatile const uint32_t ax04b_build_mode = AX04B_BUILD_MODE;
volatile const uint32_t ax04b_diag_base = AX04B_DIAG_BASE;

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
extern char inbyte(void);
#endif

enum {
    TRACE_CAPACITY = 256,
#ifdef MBDL4_CONTROL
    DIAG_WORDS = 82,
#else
    DIAG_WORDS = 80,
#endif
    CAL_OFFSET_A = 0x100,
    CAL_OFFSET_B = 0x104,
    CAL_GAIN_A = 0x108,
    CAL_GAIN_B = 0x10c,
    CAL_LOG2 = 0x110,
    CAL_VERSION = 0x114,
    CAL_CONTROL = 0x118
};

typedef enum {
    AX04B_STOP_NONE,
    AX04B_STOP_REQUEST,
    AX04B_STOP_SNAPSHOT,
    AX04B_STOP_CONTRACT,
    AX04B_STOP_OVERRUN,
    AX04B_STOP_ARM_LOST,
    AX04B_STOP_INHIBIT,
    AX04B_STOP_LIVE,
    AX04B_STOP_SAFETY_DUPLICATE,
    AX04B_STOP_ENCODE,
    AX04B_STOP_COMMIT,
    AX04B_STOP_HOST_TIMEOUT,
    AX04B_STOP_TRAVEL,
    AX04B_STOP_PHASE_CURRENT, AX04B_STOP_SPEED, AX04B_STOP_MEASUREMENT, AX04B_STOP_UNSET
#ifdef E4_CONTROL
    , AX04B_STOP_TIMEOUT, AX04B_STOP_STAGE, AX04B_STOP_BUS, AX04B_STOP_CAL, AX04B_STOP_FEEDBACK,
    AX04B_STOP_EXIT_CONDITION, AX04B_STOP_STARTUP_FEEDBACK,
    AX04B_STOP_CONFIG, AX04B_STOP_PHASE_SAMPLE
#endif
} StopReason;

typedef struct {
    uint64_t feedback_tick;
    uint32_t pending_sequence;
    uint32_t sample_id;
    uint32_t entry_phase;
    uint32_t quality;
    uint32_t fault;
    uint32_t calibration_version;
    uint32_t config_version;
    uint32_t model_version;
    uint32_t feedback_status;
    uint32_t target;
    uint32_t offered_version;
    uint32_t accepted_version;
    uint32_t accepted_target;
    uint32_t applied_version;
    uint32_t applied_target;
    uint32_t result;
    uint32_t flags;
    uint32_t entry_tick;
    uint32_t read_done_tick;
    uint32_t model_done_tick;
    uint32_t accept_done_tick;
    uint32_t ack_done_tick;
    uint32_t pl_status;
    uint32_t stop_status;
    uint32_t start_ticket;
    uint32_t alignment_state;
    double alignment_id;
    StopReason stop_reason;
    bool position_valid;
    bool speed_valid;
    bool reference_valid;
    bool applied_coherent;
    bool drive_permitted;
    bool stop_pending;
    bool safety_pass;
    bool start_delivered;
    bool alignment_done;
} FrameRecord;

typedef struct {
    uint32_t spurious;
    uint32_t frames;
    uint32_t duplicate;
    uint32_t safety_duplicate;
    uint32_t bad_snapshot;
    uint32_t overruns;
    uint32_t accepted;
    uint32_t rejected;
    uint32_t transport_stop;
    uint32_t safety_passes;
    uint32_t clear_confirmed;
    uint32_t clear_denied;
    uint32_t max_read;
    uint32_t max_model;
    uint32_t max_submit;
    uint32_t max_irq_window;
    uint32_t max_service_mask;
} Counters;

static XScuGic interrupt_controller;
#ifdef MOTOR_CONTROL_ETHERNET
enum { GEM_PRIORITY = 0xa0u };
#define GEM_IRQ ((XPAR_XEMACPS_0_INTERRUPTS & 0xfffu) + 32u)
static volatile bool gem_pending;
static Xil_InterruptHandler gem_handler;
static void *gem_device;
static bool startup_uart = true;

void __real_outbyte(char byte);
void __wrap_outbyte(char byte)
{
    /* Vendor DMA recovery can log from the foreground. Keep UART at startup. */
    if (startup_uart) {
        __real_outbyte(byte);
    }
}

static void gem_interrupt(void *unused)
{
    (void)unused;
    XScuGic_Disable(&interrupt_controller, GEM_IRQ);
    gem_pending = true;
}

int MotorControlGemConnect(void *device, Xil_InterruptHandler handler, uint32_t sdt_irq, UINTPTR parent)
{
    if (sdt_irq != XPAR_XEMACPS_0_INTERRUPTS || (sdt_irq >> 12) != 4u ||
        parent != XPAR_XSCUGIC_0_BASEADDR || GEM_IRQ == AX04B_FABRIC_IRQ) {
        return XST_FAILURE;
    }
    /* The vendor recovery path can reinitialize the same DMA rings. */
    if (gem_device == device) {
        return XST_SUCCESS;
    }
    if (XScuGic_Connect(&interrupt_controller, GEM_IRQ, gem_interrupt, NULL) != XST_SUCCESS) {
        return XST_FAILURE;
    }
    XScuGic_SetPriorityTriggerType(&interrupt_controller, GEM_IRQ, GEM_PRIORITY, 0x1u);
    gem_device = device;
    gem_handler = handler;
    return XST_SUCCESS;
}

void motor_control_gem_poll(void)
{
    if (gem_pending) {
        gem_pending = false;
        gem_handler(gem_device);
        XScuGic_Enable(&interrupt_controller, GEM_IRQ);
    }
}

#endif
static Ax04bCommand command_slots[2];
static volatile unsigned active_command;
static Ax04bFeedback last_feedback;
static bool have_feedback;
static uint32_t previous_overrun;
static uint32_t transport_version;
static uint32_t consumed_clear, consumed_start, consumed_init_reset, consumed_freset;
/* ISR and foreground both access this state. Foreground updates are made
 * with the IRQ masked; the command slots still have one foreground writer. */
static struct {
    bool armed;
    bool clear_confirmed;
    bool stop_pending;
    bool model_alignment_done;
    StopReason reason;
    uint32_t status;
} safety;
static uint32_t calibration_request_version;
static uint32_t real_gain_a, real_gain_b;
static bool real_gains_supplied;
static volatile bool trace_on;
static volatile unsigned trace_count;
#ifndef AX05A_ONLINE
static FrameRecord trace[TRACE_CAPACITY];
#else
/* The cooperative business recorder and IRQ timing trace share RAM, with
 * one capture owner. A new capture explicitly replaces the prior one. */
static union {
    FrameRecord irq[TRACE_CAPACITY];
    Ax05aSample online[AX05A_TRACE_CAPACITY];
#ifdef AX04B_TIMING
    TimingFrame timing[TRACE_CAPACITY];
#endif
} trace_storage;
#define trace trace_storage.irq
#define online_records trace_storage.online
#endif
static FrameRecord latest;
static Counters counters;
#ifdef AX04B_TIMING
static TimingWindow timing;
static uint32_t timing_mask_start;
#endif

#ifdef AX05A_ONLINE
#ifdef E4_CONTROL
/* Index the same 512 slots as the PL. ID advances by 500, so [10:2]
 * visits each slot once, including across the 32-bit wrap. */
enum { PS_HISTORY = 512 };
static unsigned ps_index(uint32_t id) { return (id >> 2) & (PS_HISTORY - 1u); }
static unsigned window_end;
static volatile struct {
    bool waiting, update, unload, triggered, ended;
    uint32_t revision, id, end_id;
    uint64_t tick;
} trigger;

/* Latch the boundary where the drive leaves RUN, even if the cooperative
 * reader does not get CPU time until much later. A repeated STOP is inert. */
static void end_trigger(uint32_t id)
{
    if (!trigger.ended && (trigger.waiting || trigger.triggered)) {
        trigger.waiting = false;
        trigger.end_id = id;
        trigger.ended = true;
    }
}
#else
enum { PS_HISTORY = 4 };
#endif
static Ax05aPsFrame ps_history[PS_HISTORY];
static unsigned ps_count, ps_next;
static Ax04bCommand selected;
static uint32_t online_revision, confirmed_revision, last_request_id;
static uint32_t consumed_pi_reset, online_ack_count, move_pending_revision;
static uint32_t move_accept_baseline, move_reject_baseline, host_receipt_revision;
static uint32_t host_receipt_status;
static bool have_request, have_selection, selection_confirmed;
static Ax05aTraceInfo online_trace;
#endif

static inline void barrier(void)
{
    __asm__ volatile("dmb sy" ::: "memory");
}

static inline void completion_barrier(void)
{
    __asm__ volatile("dsb sy" ::: "memory");
}

static inline uint32_t pmu_tick(void)
{
    uint32_t value;
    __asm__ volatile("mrc p15, 0, %0, c9, c13, 0" : "=r"(value) :: "memory");
    return value;
}

#if (!defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)) || defined(AX04B_TIMING)
static uint32_t pmu_divisor(void)
{
    uint32_t control;
    /* The BSP initializes the PMU. Report its actual divider, not a PL rate. */
    __asm__ volatile("mrc p15, 0, %0, c9, c12, 0" : "=r"(control));
    return (control & 8u) != 0u ? 64u : 1u;
}
#endif

static inline uint32_t irq_lock(void)
{
    uint32_t cpsr;
    __asm__ volatile("mrs %0, cpsr\n\tcpsid i" : "=r"(cpsr) :: "memory");
#ifdef AX04B_TIMING
    if (timing.active && timing.frames != 0u && (cpsr & 0x80u) == 0u) {
        timing_mask_start = pmu_tick();
    }
#endif
    return cpsr;
}

static inline void irq_unlock(uint32_t cpsr)
{
    barrier();
    if ((cpsr & 0x80u) == 0u) {
#ifdef AX04B_TIMING
        if (timing.active && timing.frames != 0u) {
            const uint32_t elapsed = pmu_tick() - timing_mask_start;
            if (elapsed > timing.max_foreground_mask) {
                timing.max_foreground_mask = elapsed;
            }
        }
#endif
        __asm__ volatile("cpsie i" ::: "memory");
    }
}

#if defined(AX04B_TIMING) && defined(MOTOR_CONTROL_ETHERNET)
void __real_Xil_DCacheFlushRange(INTPTR address, u32 length);
void __real_Xil_DCacheInvalidateRange(INTPTR address, u32 length);

static void timing_cache_range(void (*maintain)(INTPTR, u32), INTPTR address, u32 length)
{
    if (timing.active && timing.frames != 0u) {
        /* Include the BSP's IRQ/FIQ-masked GEM DMA cache maintenance. */
        const uint32_t cpsr = irq_lock();
        maintain(address, length);
        irq_unlock(cpsr);
    } else {
        maintain(address, length);
    }
}

void __wrap_Xil_DCacheFlushRange(INTPTR address, u32 length)
{
    timing_cache_range(__real_Xil_DCacheFlushRange, address, length);
}

void __wrap_Xil_DCacheInvalidateRange(INTPTR address, u32 length)
{
    timing_cache_range(__real_Xil_DCacheInvalidateRange, address, length);
}
#endif

static inline uint32_t read_rt(uint32_t offset)
{
    return Xil_In32((UINTPTR)ax04b_mmio_base + offset);
}

static inline void write_rt(uint32_t offset, uint32_t value)
{
    Xil_Out32((UINTPTR)ax04b_mmio_base + offset, value);
}

static inline uint32_t read_diag(uint32_t offset)
{
    return Xil_In32((UINTPTR)ax04b_diag_base + offset);
}

static inline void write_diag(uint32_t offset, uint32_t value)
{
    Xil_Out32((UINTPTR)ax04b_diag_base + offset, value);
}

static struct {
    uint32_t previous_id, origin, epoch;
    uint64_t previous_tick;
    bool previous_ready, qualified;
} an706_qep;

#ifdef MBDL4_CONTROL
static volatile bool referenced, aligned;
static uint32_t alignment_stages, running_frames, done_version;
static volatile StopReason trip_latch;
static volatile bool feedback_safe;

#ifdef E4_CONTROL
static double speed_trip_limit(void);
#else
#define speed_trip_limit() MC_V_TRIP
#endif

static StopReason measured_trip(uint32_t sample, bool valid, double speed)
{
#if MC_TRIP_READY
    const bool current_valid = (sample & 0x80000000u) != 0;
    if (current_valid && ((sample >> 4) & 0x7ffffffu) >= MC_TRIP_Q24)
        return AX04B_STOP_PHASE_CURRENT;
#ifndef E4_CONTROL
    if (!current_valid) return AX04B_STOP_MEASUREMENT;
#endif
    if (!valid || !isfinite(speed)) return AX04B_STOP_MEASUREMENT;
    const double limit = speed_trip_limit();
    if (limit > 0.0 && fabs(speed) >= limit) return AX04B_STOP_SPEED;
    return current_valid ? AX04B_STOP_NONE : AX04B_STOP_MEASUREMENT;
#else
    (void)sample; (void)valid; (void)speed;
    return AX04B_STOP_UNSET;
#endif
}
static bool pending_done;

// AQM30-B2 uses 1 um/count. Compare both modular distances so neither
// encoder reversal nor uint32 wrap can change the absolute travel window.
static bool travel_allowed(uint32_t mode, uint32_t raw)
{
#ifdef E4_CONTROL
    /* Voltage and current can both bypass the generated soft speed limit. */
    if (mode == AX05A_VOLTAGE) mode = AX05A_CURRENT;
#endif
    if (mode != AX05A_CURRENT && mode != AX05A_ALIGNMENT) return true;
    return referenced && an706_qep.qualified &&
        (raw - an706_qep.origin < MC_X_COUNT || an706_qep.origin - raw < MC_X_COUNT);
}

static void forget_alignment(void)
{
    aligned = pending_done = false;
    alignment_stages = running_frames = 0u;
}

uint32_t mbdl4_position_flags(void)
{
    const uint32_t lock = irq_lock();
    const uint32_t flags = (referenced ? 1u : 0u) | (aligned ? 2u : 0u);
    irq_unlock(lock);
    return flags;
}
#endif

static inline void stop_pl(void)
{
#ifdef MBDL4_CONTROL
    referenced = false;
    forget_alignment();
#endif
    write_rt(AX04B_CONTROL, AX04B_STOP);
    completion_barrier();
    if (ax04b_build_mode == AX04B_AN706) {
        an706_qep.previous_ready = false;
        an706_qep.qualified = false;
    }
}

static Ax04bCommand stopped_command(void)
{
    Ax04bCommand command = {0};
    /* Keep ticket identities across stop/reconfiguration. */
    command.clear_ticket = command_slots[active_command].clear_ticket;
    command.start_ticket = command_slots[active_command].start_ticket;
    command.init_reset_ticket = command_slots[active_command].init_reset_ticket;
    command.freset_ticket = command_slots[active_command].freset_ticket;
#ifdef AX05A_ONLINE
    command.pi_reset_ticket = command_slots[active_command].pi_reset_ticket;
    command.frame[AX04B_CMD_MOVE] = command_slots[active_command].frame[AX04B_CMD_MOVE];
#endif
    command.frame[AX04B_CMD_PI_RESET] = 1.0;
    command.oe_disable = true;
    return command;
}

static void publish_command(const Ax04bCommand *command)
{
    /* Foreground writers and E4 segment changes in the IRQ are serialized
     * by the IRQ lock. Publish only a complete inactive slot. */
    unsigned next = active_command ^ 1u;
    command_slots[next] = *command;
    barrier();
    active_command = next;
}

static StopReason pl_stop_reason(uint32_t status)
{
    if ((status & AX04B_LIVE_INVALID) != 0u) {
        return AX04B_STOP_LIVE;
    }
    if ((status & AX04B_INHIBIT_LATCHED) != 0u) {
        return AX04B_STOP_INHIBIT;
    }
    return (status & AX04B_ARMED) == 0u ? AX04B_STOP_ARM_LOST : AX04B_STOP_NONE;
}

#ifdef E4_CONTROL
static void e4_revoke(StopReason reason);
#endif

static void revoke_permission(StopReason reason, uint32_t status, const Ax04bCommand *command)
{
    stop_pl();
#ifdef E4_CONTROL
    e4_revoke(reason);
    if (trip_latch) reason = trip_latch;
#endif
    safety.armed = false;
    safety.clear_confirmed = false;
    safety.stop_pending = true;
    safety.reason = reason;
    safety.status = status;
    /* A later STOP invalidates both earlier operator actions. Only tickets
     * newly published after this command snapshot may be processed. */
    consumed_clear = command->clear_ticket;
    consumed_start = command->start_ticket;
#ifdef AX05A_ONLINE
    if (move_pending_revision != 0u) {
        host_receipt_revision = move_pending_revision;
        host_receipt_status = 7u;
        move_pending_revision = 0u;
    }
    selection_confirmed = false;
#endif
    latest.drive_permitted = false;
    latest.stop_pending = true;
    latest.stop_reason = reason;
    latest.stop_status = status;
    ++counters.transport_stop;
}

static void observe_pl_permission(uint32_t status, const Ax04bCommand *command)
{
    const StopReason reason = pl_stop_reason(status);
    if (safety.armed && reason != AX04B_STOP_NONE) {
        revoke_permission(reason, status, command);
    }
}

#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
/* Count real 100 us feedback events
 * independently of foreground TCP processing. Missing frames trip PL first. */
#ifdef E4_CONTROL
#define HOST_FRAMES MC_HEARTBEAT_N
#else
#define HOST_FRAMES 25000u
#endif
static volatile uint32_t host_frames;
static bool host_required(void)
{
#ifdef E4_CONTROL
    if (e4_relay_requested()) return true;
#endif
    return safety.armed;
}

void t11_status_received(void)
{
    const uint32_t cpsr = irq_lock();
    if (host_required()) {
        host_frames = HOST_FRAMES;
    }
    irq_unlock(cpsr);
}
#endif

static bool internal_control(void)
{
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
    return ax04b_build_mode == AX04B_AN706;
#else
    return ax04b_build_mode == AX04B_SELFTEST;
#endif
}

static void deny_drive(Ax04bCommand *command)
{
    command->frame[AX04B_CMD_PWM] = 0.0;
    command->frame[AX04B_CMD_PI_RESET] = 1.0;
    command->relcon = false;
    command->encon = false;
    command->oe_disable = true;
}

static void record_alignment(FrameRecord *record, const Ax04bModelResult *result)
{
    record->alignment_state = result->alignment_state;
    record->alignment_done = result->alignment_done;
    record->alignment_id = result->alignment_id;
    record->reference_valid = result->value[7] != 0.0;
    safety.model_alignment_done = result->alignment_done;
}

static void clear_on_feedback(const Ax04bModelResult *result)
{
    safety.clear_confirmed = false;
    if (result->value[7] != 0.0 && !result->drives[4]) {
        write_rt(AX04B_CONTROL, AX04B_CLEAR);
        completion_barrier();
        const uint32_t after = read_rt(AX04B_STATUS);
        safety.clear_confirmed = (after & (AX04B_INHIBIT_LATCHED | AX04B_ARMED |
            AX04B_LIVE_INVALID | AX04B_OVERRUN)) == 0u;
    }
    if (safety.clear_confirmed) {
        ++counters.clear_confirmed;
    } else {
        ++counters.clear_denied;
    }
}

static void maximum(uint32_t *counter, uint32_t value)
{
    if (*counter < value) {
        *counter = value;
    }
}

static Ax04bFeedback read_feedback(void)
{
    Ax04bFeedback feedback;
    feedback.sequence = read_rt(AX04B_PENDING_SEQ);
    feedback.id = read_rt(AX04B_FB_ID);
    const uint32_t tick_low = read_rt(AX04B_FB_TICK_LO);
    feedback.tick = ax04b_join_words(tick_low, read_rt(AX04B_FB_TICK_HI));
    feedback.raw_count = read_rt(AX04B_FB_COUNT);
    feedback.illegal_count = read_rt(AX04B_FB_ILLEGAL);
    feedback.quality = read_rt(AX04B_FB_QUALITY);
    feedback.calibration_version = read_rt(AX04B_FB_CAL_VERSION);
    feedback.config_version = read_rt(AX04B_FB_CFG_VERSION);
    feedback.fault = read_rt(AX04B_FB_FAULT);
    feedback.an706 = ax04b_build_mode == AX04B_AN706;
    feedback.qep_feedback_qualified = false;
    return feedback;
}

static void qualify_an706_qep(Ax04bFeedback *feedback, bool transport_invalid)
{
    const bool ready = !transport_invalid && (feedback->quality & AX04B_ENCODER_READY) != 0u &&
        (feedback->fault & AX04B_AN706_FAULT_KNOWN) != 0u && read_rt(AX04B_IO_CONTROL) == 1u;
    const uint32_t distance = feedback->id - an706_qep.previous_id;
    const uint64_t age = feedback->tick - an706_qep.previous_tick;
    // Skip the first qualifying observation: its P0 may predate the feedback enable.
    // A repeat IRQ may invalidate feedback but does not count as a new observation.
    if (!ready || distance != 0u || age != 0u) {
        const bool qualified = ready && an706_qep.previous_ready &&
            distance == AX04B_ID_STEP && age == AX04B_TICK_STEP;
        if (qualified && !an706_qep.qualified) {
            an706_qep.origin = feedback->raw_count;
#ifdef MBDL4_CONTROL
            // Same unsigned origin before direction and signed wrap in both generated cores.
            write_rt(AX04B_MECHANICAL_ZERO, an706_qep.origin);
            completion_barrier();
#endif
            ++an706_qep.epoch;
        }
        an706_qep.previous_id = feedback->id;
        an706_qep.previous_tick = feedback->tick;
        an706_qep.previous_ready = ready;
        an706_qep.qualified = qualified;
    }
    feedback->qep_feedback_qualified = an706_qep.qualified;
}

static bool submit(const Ax04bReference *reference, FrameRecord *record
#ifdef AX04B_TIMING
    , TimingFrame *measurement
#endif
)
{
    write_rt(AX04B_TARGET, reference->target);
    for (unsigned i = 0u; i < AX04B_REF_WORDS; ++i) {
        write_rt(AX04B_SHADOW + 4u * i, reference->word[i]);
    }
    barrier();
#ifdef AX04B_TIMING
    if (measurement != NULL) {
        measurement->before_id = read_rt(AX04B_P0_ID);
        measurement->before_phase = read_rt(AX04B_PHASE);
    }
#endif
    write_rt(AX04B_COMMIT, AX04B_COMMIT_KEY);
    /* A bus response is not a receipt. Read the PL result and exact identities
     * while this IRQ is the only software writer of the commit registers. */
    completion_barrier();
    record->result = read_rt(AX04B_RESULT);
    record->accepted_version = read_rt(AX04B_ACCEPTED_VERSION);
    record->accepted_target = read_rt(AX04B_ACCEPTED_TARGET);
    record->accept_done_tick = pmu_tick();
#ifdef AX04B_TIMING
    if (measurement != NULL) {
        measurement->after_phase = read_rt(AX04B_PHASE);
        measurement->after_id = read_rt(AX04B_P0_ID);
    }
#endif
    return record->result == AX04B_COMMIT_ACCEPTED &&
        record->accepted_version == reference->word[7] &&
        record->accepted_target == reference->target;
}

static void read_applied(FrameRecord *record)
{
    /* A P0 between these reads must not be reported as a coherent adoption.
     * The version changes per accepted packet, including across uint32 wrap. */
    const uint32_t before = read_rt(AX04B_APPLIED_VERSION);
    const uint32_t target = read_rt(AX04B_APPLIED_TARGET);
    const uint32_t after = read_rt(AX04B_APPLIED_VERSION);
    record->applied_coherent = before == after;
    if (record->applied_coherent) {
        record->applied_version = after;
        record->applied_target = target;
    }
}

#ifdef E4_CONTROL
#include "e4_control.h"
#endif

static void frame_interrupt(void *unused)
{
    (void)unused;
    /* The BSP IRQ vector preserves the volatile FP bank and FPSCR. Normal IRQ
     * remains masked throughout this handler, including the generated call. */
    FrameRecord record = {0};
    record.entry_tick = pmu_tick();
    uint32_t status = read_rt(AX04B_STATUS);
    if ((status & AX04B_PENDING) == 0u) {
        ++counters.spurious;
#ifdef AX04B_TIMING
        if (timing.active) {
            const TimingFrame spurious = {.entry = record.entry_tick, .irq_end = pmu_tick(),
                .pl_status = status, .events = TIMING_SPURIOUS};
            ax04b_timing_irq_end(&timing, &spurious);
        }
#endif
        return;
    }

    record.entry_phase = read_rt(AX04B_PHASE);
    Ax04bFeedback feedback = read_feedback();
#ifdef MBDL4_CONTROL
    const uint32_t phase_sample = feedback.fault;
    feedback.fault &= 15u;
#ifdef E4_CONTROL
    drive.speed_valid = false;
    /* Freeze the same output bits for adoption, supervision and telemetry. */
    drive.stage_readback = (uint8_t)(mbdl4_status() & 127u);
    drive.id = feedback.id;
    drive.sample_tick = feedback.tick;
    drive.fault = feedback.fault;
    drive.phase = phase_sample;
    drive.peak = (phase_sample >> 4) & 0x7ffffffu;
    drive.sample_flags = read_rt(E4_SAMPLE_FLAGS);
    drive.sum_q24 = (int32_t)read_rt(E4_SUM_Q24);
    e4.bus_gain_q24 = (int32_t)read_rt(E4_ACTIVE_GAIN);
    drive.detail = 0;
    drive.cal_version = feedback.calibration_version;
    drive.bus_version = feedback.config_version;
#endif
#endif
    const uint32_t check_status = read_rt(AX04B_STATUS);
    barrier();
    const Ax04bCommand *const command = &command_slots[active_command];
    if ((check_status & AX04B_PENDING) == 0u ||
        read_rt(AX04B_PENDING_SEQ) != feedback.sequence) {
        /* External/reset race. Do not ACK an identity we did not process.
         * Mask the level interrupt so a bad pending record cannot livelock. */
        ++counters.bad_snapshot;
#ifdef AX04B_TIMING
        const uint32_t snapshot_end = timing.active ? pmu_tick() : 0u;
#endif
        revoke_permission(AX04B_STOP_SNAPSHOT, check_status, command);
        XScuGic_Disable(&interrupt_controller, ax04b_fabric_irq);
#ifdef AX04B_TIMING
        if (timing.active) {
            const TimingFrame snapshot = {.id = {.seq = feedback.sequence, .sample_id = feedback.id,
                    .pl_tick = feedback.tick, .entry_phase = record.entry_phase,
                    .stop_reason = AX04B_STOP_SNAPSHOT, .mode = command->online_mode},
                .entry = record.entry_tick, .read_done = snapshot_end, .irq_end = pmu_tick(),
                .pl_status = check_status, .quality = feedback.quality, .fault = feedback.fault,
                .read_done_valid = true, .events = TIMING_SNAPSHOT};
            ax04b_timing_irq_end(&timing, &snapshot);
        }
#endif
        return;
    }
    status = check_status;
    const uint32_t overruns = read_rt(AX04B_OVERRUN_COUNT);
#ifdef AX04B_TIMING
    const uint32_t overrun_delta = overruns - previous_overrun;
    const bool collect = timing.active && ax04b_timing_collect(&timing, feedback.tick);
    const bool observe_timing = collect || (timing.active &&
        feedback.tick - timing.start_tick < (UINT64_C(1) << 63));
    TimingFrame measured;
    const uint32_t timing_mode = safety.armed ? command->online_mode : AX05A_IDLE;
    const bool timing_stop_pending = safety.stop_pending;
    if (observe_timing) {
        measured = (TimingFrame){0};
    }
    if (observe_timing && (status & AX04B_APPLIED_SEEN) != 0u) {
        read_applied(&record);
        record.applied_coherent = record.applied_coherent &&
            read_rt(AX04B_P0_ID) == feedback.id;
    }
#endif
    const bool new_overrun = overruns != previous_overrun;
    previous_overrun = overruns;
    const bool contract_ok = ax04b_feedback_contract(&feedback, ax04b_build_mode);
    const bool transport_invalid = !contract_ok || new_overrun;
    if (transport_invalid) {
        revoke_permission(!contract_ok ? AX04B_STOP_CONTRACT : AX04B_STOP_OVERRUN,
            status, command);
    }
#ifdef E4_CONTROL
    else if (safety.armed && feedback.fault != AX04B_AN706_FAULT_KNOWN) {
        revoke_permission(AX04B_STOP_FEEDBACK, status, command);
    }
#endif
    else {
        observe_pl_permission(status, command);
    }
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
    if (host_required() && (host_frames == 0u || --host_frames == 0u)) {
        revoke_permission(AX04B_STOP_HOST_TIMEOUT, status, command);
    }
#endif
    const bool init_reset = command->init_reset_ticket != consumed_init_reset;
    if (feedback.an706) {
        qualify_an706_qep(&feedback, transport_invalid);
    }
#ifdef MBDL4_CONTROL
    if (!an706_qep.qualified || feedback.illegal_count != last_feedback.illegal_count ||
        (feedback.quality & AX04B_ENCODER_REVERSE) != (last_feedback.quality & AX04B_ENCODER_REVERSE) ||
        (referenced && read_rt(AX04B_MECHANICAL_ZERO) != an706_qep.origin)) {
        referenced = false;
        forget_alignment();
    }
    if (init_reset || !ax04b_current_qualified(&feedback) || (status & AX04B_LIVE_INVALID))
        forget_alignment();
#ifdef E4_CONTROL
    const StopReason e4_stop = e4_check_frame(&feedback, status);
    if (e4_stop) revoke_permission(e4_stop, status, command);
#endif
    // Include relay and enable preparation before the first PWM command.
    uint32_t travel_mode = selected.online_mode;
#ifdef E4_CONTROL
    // END discards the selection immediately, not the alignment travel guard.
    if (e4.state == E4_STOPPING || command->online_mode == AX05A_ALIGNMENT) travel_mode = command->online_mode;
#endif
    if (safety.armed && referenced &&
#ifdef E4_CONTROL
        /* Reject unsafe starts while idle. Direct-output modes have no
         * directional speed limiter once PWM is requested or active. */
        (e4.target == 7 || drive.sent == 7 || drive.adopted == 7) &&
#endif
        !travel_allowed(travel_mode, feedback.raw_count))
        revoke_permission(AX04B_STOP_TRAVEL, status, command);
    if (safety.armed && (!referenced || (command->online_mode != AX05A_ALIGNMENT &&
#ifdef E4_CONTROL
        !command->fixed_test_angle &&
#endif
        command->online_mode != AX05A_IDLE && !aligned)))
        revoke_permission(AX04B_STOP_LIVE, status, command);
#endif
    const bool driver_reset = command->freset_ticket != consumed_freset;
#ifdef AX05A_ONLINE
    const bool pi_reset = command->pi_reset_ticket != consumed_pi_reset;
    Ax04bCommand effective;
    bool ps_valid = false;
#endif
    const Ax04bDispatch dispatch = ax04b_dispatch(have_feedback ? &last_feedback : NULL,
        &feedback, safety.stop_pending || init_reset || driver_reset);
#ifdef E4_CONTROL
    if (dispatch != AX04B_NEW_FRAME && (safety.armed || referenced)) {
#else
    if (dispatch == AX04B_SAFETY_DUPLICATE && safety.armed) {
#endif
        revoke_permission(AX04B_STOP_SAFETY_DUPLICATE, status, command);
    }
    record.read_done_tick = pmu_tick();
    ++counters.frames;
    record.feedback_tick = feedback.tick;
    record.pending_sequence = feedback.sequence;
    record.sample_id = feedback.id;
    record.quality = feedback.quality;
    record.fault = feedback.fault;
    record.calibration_version = feedback.calibration_version;
    record.config_version = feedback.config_version;
    record.pl_status = status;
    record.start_ticket = command->start_ticket;
    record.model_done_tick = record.read_done_tick;
    record.accept_done_tick = record.read_done_tick;

    if (!contract_ok) {
        ++counters.bad_snapshot;
    }
    if (new_overrun) {
        ++counters.overruns;
    }
    /* Set only when a pending stop needs the same frozen sample after the
     * ordinary call. This path runs after the exact ACK and never commits. */
    bool cancel_after_submit = false;
    bool discard_provisional_done = false;
    Ax04bModelResult result;
#ifdef E4_CONTROL
    /* Preserve the phase used for this measurement across DONE or a trip. */
    const uint8_t sample_state = (uint8_t)e4.state;
    const bool sample_speed_trip = speed_trip_limit() > 0.0;
    const bool unloading = e4.state == E4_STOPPING && e4.step == E4_UNLOAD;
#endif
    if (dispatch == AX04B_DUPLICATE) {
        ++counters.duplicate;
        record.model_version = latest.model_version;
        record.feedback_status = latest.feedback_status;
        record.position_valid = latest.position_valid;
        record.speed_valid = latest.speed_valid;
        record.reference_valid = latest.reference_valid;
        record.alignment_done = latest.alignment_done;
        record.alignment_state = latest.alignment_state;
        record.alignment_id = latest.alignment_id;
        record.drive_permitted = safety.armed && latest.drive_permitted;
    } else {
        const bool new_frame = dispatch == AX04B_NEW_FRAME;
        const bool clear = new_frame && !safety.armed && !transport_invalid &&
            command->clear_ticket != consumed_clear;
        const bool allow_drive = internal_control() && safety.armed;
        const bool start = new_frame && command->start_ticket != consumed_start;
        const bool was_done = safety.model_alignment_done;
#ifdef AX05A_ONLINE
        effective = *command;
#ifdef E4_CONTROL
        e4_motion_limits(&effective);
        e4_exit_command(&effective);
#endif
#else
        Ax04bCommand effective = *command;
#endif
        if (!allow_drive) {
            deny_drive(&effective);
        }
#ifdef AX05A_ONLINE
        if (pi_reset) {
            effective.frame[AX04B_CMD_PI_RESET] = 1.0;
        }
#endif
        record.start_delivered = allow_drive && !driver_reset && !init_reset && start;
        record.drive_permitted = allow_drive && !driver_reset &&
            effective.frame[AX04B_CMD_PWM] > 0.5 && effective.relcon &&
            effective.encon && !effective.oe_disable;
        const uint32_t raw_count = feedback.raw_count;
        if (feedback.qep_feedback_qualified) {
            /* Use the PL angle path's direction at the generated model boundary.
             * Unsigned subtraction preserves count wrap; diagnostics keep the raw count. */
            feedback.raw_count = (feedback.quality & AX04B_ENCODER_REVERSE) != 0u ?
                an706_qep.origin - raw_count : raw_count - an706_qep.origin;
        }
        ax04b_model_run(&feedback, &effective, transport_invalid, clear,
            record.start_delivered, init_reset, driver_reset, &result);
        feedback.raw_count = raw_count;
        record.model_done_tick = pmu_tick();
        record.model_version = result.model_version;
        record.feedback_status = result.feedback_status;
        record.position_valid = result.position_valid;
        record.speed_valid = result.speed_valid;
        record_alignment(&record, &result);
#ifdef MBDL4_CONTROL
        const bool speed_ok = new_frame && !transport_invalid &&
            result.speed_valid && an706_qep.qualified;
        const bool foc_ok = ax04b_current_qualified(&feedback);
#ifdef E4_CONTROL
        /* Speed is independent of CH5 qualification. Only a complete frame
         * can clear the controller or authorize the subsequent ARM. */
        const StopReason trip = measured_trip(phase_sample, speed_ok, result.speed_mm_s);
        feedback_safe = foc_ok && trip == AX04B_STOP_NONE;
        drive.speed_valid = speed_ok && result.model_sample == drive.id;
        const StopReason interlock = e4_measure(&result, trip);
        if (interlock) {
            revoke_permission(interlock, status, command);
#else
        const StopReason trip = measured_trip(phase_sample, speed_ok && foc_ok, result.speed_mm_s);
        feedback_safe = trip == AX04B_STOP_NONE;
        if (safety.armed && !feedback_safe) {
            trip_latch = trip;
            revoke_permission(trip, status, command);
#endif
            forget_alignment();
            deny_drive(&effective);
            record.drive_permitted = false;
        }
        if (aligned && (!result.alignment_done || !result.position_valid || !result.speed_valid ||
                        result.drives[4])) {
            forget_alignment();
            if (safety.armed) revoke_permission(AX04B_STOP_LIVE, status, command);
            deny_drive(&effective);
        }
#endif
#ifdef AX05A_ONLINE
        ps_valid = new_frame && !transport_invalid && result.model_sample == feedback.id;
        if (new_frame && !transport_invalid) {
            consumed_pi_reset = command->pi_reset_ticket;
        }
#endif
        safety.stop_pending = false;
        if (start) {
            consumed_start = command->start_ticket;
        }
        if (init_reset) {
            consumed_init_reset = command->init_reset_ticket;
        }
        if (driver_reset && new_frame && !transport_invalid) {
            consumed_freset = command->freset_ticket;
        }
        if (clear) {
            consumed_clear = command->clear_ticket;
#ifdef MBDL4_CONTROL
            if (!feedback_safe
#ifdef E4_CONTROL
                || !e4_enter_power()
#endif
                ) {
                safety.clear_confirmed = false;
                if (!trip_latch) safety.reason = trip;
            } else {
                clear_on_feedback(&result);
                if (safety.clear_confirmed) {
                    trip_latch = AX04B_STOP_NONE;
                    safety.reason = AX04B_STOP_NONE;
                }
            }
#else
            clear_on_feedback(&result);
#endif
        }

        if (!new_frame) {
            /* A duplicate carrying a fault/reset always reaches model safety
             * logic. It never schedules another allowed reference. */
            ++counters.safety_duplicate;
            record.safety_pass = true;
        } else if (!transport_invalid &&
#ifdef E4_CONTROL
                   /* d4 rejects all reference commits in relay-only CH5 mode. */
                   e4.state != E4_STOP && e4.state != E4_FAULT && !(e4.flags & E4_CH5_MODE) &&
#endif
                   (ax04b_build_mode != AX04B_AN706 ||
                    (ax04b_current_qualified(&feedback) && (status & AX04B_LIVE_INVALID) == 0u))) {
            Ax04bReference reference;
            /* The encoder's reset-only branch never adds PWM/REL/EN. It
             * can represent an explicit SELFTEST F_Reset even while stopped. */
            const bool allow_reset = ax04b_build_mode == AX04B_SELFTEST &&
                driver_reset && result.drives[2];
#ifdef AX05A_ONLINE
            const double auto_phase_rad = result.value[3];
#ifndef MBDL4_CONTROL
            if (allow_drive && command->fine_phase_rad != 0.0) {
                result.value[3] += command->fine_phase_rad;
            }
#endif
#endif
            bool encoded = ax04b_encode_reference(&result, feedback.id,
                ++transport_version, (allow_drive && safety.armed) || allow_reset, &reference);
#ifdef AX05A_ONLINE
            result.value[3] = auto_phase_rad;
#endif
#ifdef E4_CONTROL
            /* Never commit a different phase on verification, DONE or
             * normal closed-loop takeover. Explicit open-loop test angles
             * are bound separately and cannot be used for identification. */
            if (encoded && safety.armed && (reference.word[6] & AX04B_PWM_ENABLE)) {
                if (effective.online_mode == AX05A_ALIGNMENT) {
                    const double d = result.value[0], q = result.value[1];
                    encoded = d*d + q*q <= MC_ID_LIMIT*MC_ID_LIMIT &&
                        (result.alignment_state ? (result.value[4] != 0) == (result.alignment_state < 3) :
                         e4.state == E4_STOPPING && !d && !q) && !effective.fixed_test_angle;
                }
                if (result.alignment_state >= 3 && result.value[3] != e4.probe.bias)
                    encoded = false;
            }
            if (encoded) encoded = ax04b_bind_test_reference(&effective, &reference);
            if (encoded) e4_bind_position(&effective, &result, &reference);
            if (e4.state == E4_STOPPING && e4.step >= E4_PWM_OFF)
                reference.word[6] |= E4_NORMAL_EXIT;
#endif
            if (!encoded) {
                revoke_permission(AX04B_STOP_ENCODE, status, command);
            } else {
                record.target = reference.target;
                record.offered_version = reference.word[7];
                record.flags = reference.word[6];
                const bool accepted = submit(&reference, &record
#ifdef AX04B_TIMING
                    , observe_timing ? &measured : NULL
#endif
                );
#ifdef AX04B_TIMING
                if (observe_timing) {
                    measured.attempted = true;
                    measured.accepted = accepted;
                }
#endif
                if (accepted) {
                    ++counters.accepted;
                    if (allow_drive) {
                        /* AXI acceptance alone does not prove PL remained
                         * armed through the model invocation and transfer. */
                        const uint32_t after = read_rt(AX04B_STATUS);
                        observe_pl_permission(after, command);
#ifdef MBDL4_CONTROL
#ifdef E4_CONTROL
                        if (safety.armed) e4_alignment(&result, &record, command, after, was_done);
                        if (safety.armed) {
                            drive.sent = ((record.flags >> 4) & 3u) |
                                ((record.flags & AX04B_PWM_ENABLE) ? 4u : 0u);
                            drive.sent_mode = drive.sent == 7 ? effective.online_mode : AX05A_IDLE;
                            drive.sent_revision = drive.sent == 7 ? effective.online_revision : 0;
                            drive.sent_fixed = (record.flags & AX04B_FIXED_ANGLE) != 0;
                            drive.version = record.offered_version;
                            drive.expect = true;
                        }
#else
                        if (safety.armed && command->online_mode == AX05A_ALIGNMENT) {
                            const bool running = (mbdl4_status() & 127u) == 63u &&
                                (status & AX04B_ACTIVE_VALID) && result.position_valid && result.speed_valid &&
                                read_rt(AX04B_APPLIED_TARGET) == feedback.id;
                            if (running && !aligned) {
                                ++running_frames;
                                if (result.alignment_state <= 4u)
                                    alignment_stages |= 1u << result.alignment_state;
                                // DONE is produced one IRQ before its reference takes effect.
                                // Count the adopted DONE frame in the 10000+30000+2000 sequence.
                                if (pending_done) {
                                    if (running_frames == MC_ALIGN_N && result.alignment_done &&
                                        result.alignment_state == 4u &&
                                        read_rt(AX04B_APPLIED_VERSION) == done_version)
                                        aligned = true;
                                    else
                                        revoke_permission(AX04B_STOP_LIVE, after, command);
                                } else if (!was_done && result.alignment_done) {
                                    if (alignment_stages == 30u && running_frames == MC_ALIGN_N - 1u &&
                                        (record.flags & AX04B_PWM_ENABLE)) {
                                        pending_done = true;
                                        done_version = record.offered_version;
                                    } else {
                                        revoke_permission(AX04B_STOP_LIVE, after, command);
                                    }
                                } else if (running_frames >= MC_ALIGN_N) {
                                    revoke_permission(AX04B_STOP_LIVE, after, command);
                                }
                            } else if (!running && running_frames != 0u) {
                                revoke_permission(AX04B_STOP_LIVE, status, command);
                            }
                        }
#endif
#endif
                    }
                } else {
                    ++counters.rejected;
                    revoke_permission(AX04B_STOP_COMMIT, read_rt(AX04B_STATUS), command);
                }
            }
            if (safety.stop_pending) {
                /* Model already saw denied permission in standby. A stop
                 * after an allowed pass instead needs a safety re-entry. */
                cancel_after_submit = allow_drive;
                discard_provisional_done = !was_done && result.alignment_done;
                if (!cancel_after_submit) {
                    safety.stop_pending = false;
                }
            }
        }
    }

    last_feedback = feedback;
    have_feedback = true;
    /* These can legitimately describe an earlier P0. Record both identities.
     * The hardware applies the queued packet at the next P0, not during ACK. */
    if ((status & AX04B_APPLIED_SEEN) != 0u
#ifdef AX04B_TIMING
        && !observe_timing
#endif
    ) {
        read_applied(&record);
    }
#ifdef AX04B_TIMING
    if (observe_timing) {
        measured.ack_begin = pmu_tick();
    }
#endif
    barrier();
    write_rt(AX04B_ACK, feedback.sequence);
    completion_barrier();
    record.ack_done_tick = pmu_tick();
    if (cancel_after_submit) {
        Ax04bCommand stopped = *command;
        deny_drive(&stopped);
        Ax04bModelResult result;
        /* No extra normal step, Start delivery, clear, reference or ACK.
         * Init_Reset here rolls back only a newly reached DONE whose own
         * transaction failed. A previously established DONE is retained. */
#ifdef AX04B_TIMING
        if (observe_timing) {
            measured.safety_begin = pmu_tick();
        }
#endif
        feedback.qep_feedback_qualified = false;
        ax04b_model_run(&feedback, &stopped, false, false, false,
            discard_provisional_done, false, &result);
#ifdef AX04B_TIMING
        if (observe_timing) {
            measured.safety_done = pmu_tick();
        }
#endif
        record_alignment(&record, &result);
        record.safety_pass = true;
        safety.stop_pending = false;
    }
    if (record.safety_pass) {
        ++counters.safety_passes;
    }
    record.drive_permitted = record.drive_permitted && safety.armed;
    record.stop_reason = safety.reason;
    record.stop_status = safety.status;
    record.stop_pending = safety.stop_pending;
    maximum(&counters.max_read, record.read_done_tick - record.entry_tick);
    maximum(&counters.max_model, record.model_done_tick - record.read_done_tick);
    if (record.result != AX04B_COMMIT_NONE) {
        maximum(&counters.max_submit, record.accept_done_tick - record.model_done_tick);
    }
    latest = record;
#ifdef AX05A_ONLINE
    ++online_ack_count;
    if (ps_valid) {
        if (move_pending_revision != 0u &&
            (result.host_accept_count != move_accept_baseline ||
             result.host_reject_count != move_reject_baseline || result.host_status == 5u)) {
            host_receipt_revision = move_pending_revision;
            host_receipt_status = result.host_status;
            move_pending_revision = 0u;
        }
        Ax05aPsFrame ps_frame = {
            .sample_id = feedback.id, .tick = feedback.tick,
            .command_revision = command->online_revision, .mode = safety.armed ? command->online_mode : AX05A_IDLE,
            .quality = feedback.quality, .fault = feedback.fault,
#ifdef E4_CONTROL
            .sample_bus_valid = (e4.flags & E4_BUS_VALID) != 0u,
            .stage_readback = drive.stage_readback, .control_state = sample_state,
            .speed_trip_enabled = sample_speed_trip,
            .v_limit = e4.v_limit, .v_pos = result.v_pos_mm_s, .v_plan_mm_s = result.v_plan_mm_s,
#endif
            .host_status = host_receipt_status, .host_receipt_revision = host_receipt_revision,
            .position_mm = result.position_mm, .speed_mm_s = result.speed_mm_s,
            .position_ref_mm = result.position_ref_mm, .speed_ref_mm_s = result.speed_ref_mm_s,
            .position_loop_speed_ref_mm_s = result.position_loop_speed_ref_mm_s,
            .selected_position_mm = effective.frame[AX04B_CMD_POSITION],
            .selected_speed_mm_s = effective.frame[AX04B_CMD_SPEED],
            .selected_id_a = effective.frame[AX04B_CMD_ID_REF],
            .selected_iq_a = effective.frame[AX04B_CMD_IQ_TEST_REF],
            .fine_phase_rad = command->fine_phase_rad, .auto_phase_rad = result.value[3],
            .host_ready = result.host_ready,
            .position_valid = result.position_valid, .speed_valid = result.speed_valid,
            .qep_feedback_qualified = feedback.qep_feedback_qualified,
            .qep_feedback_epoch = feedback.an706 ? an706_qep.epoch : 0u
        };
        if (move_pending_revision == 0u) {
            move_accept_baseline = result.host_accept_count;
            move_reject_baseline = result.host_reject_count;
        }
        ps_frame.commit_version = record.offered_version;
        ps_frame.commit_target = record.target;
        ps_frame.commit_result = record.result;
        ps_frame.accepted_version = record.accepted_version;
        ps_frame.accepted_target = record.accepted_target;
        ps_frame.commit_accepted = record.result == AX04B_COMMIT_ACCEPTED &&
            record.accepted_target == record.target && record.accepted_version == record.offered_version;
        ps_frame.p0_version = record.applied_version;
        ps_frame.p0_target = record.applied_target;
        ps_frame.p0_valid = record.applied_coherent && record.applied_target == feedback.id;
#ifdef E4_CONTROL
        e4_publish_adoption(&ps_frame, &effective, &result);
        e4_loop_step(&ps_frame, &result);
#endif
        ps_frame.stop_reason = (uint32_t)record.stop_reason;
        ps_frame.alignment_state = record.alignment_state;
        ps_frame.alignment_done = record.alignment_done;
        ps_frame.reference_permitted = record.drive_permitted && record.reference_valid &&
            (record.flags & AX04B_PWM_ENABLE) != 0u;
        if (record.safety_pass) {
            ps_frame.host_ready = false;
        }
#ifdef E4_CONTROL
        e4_ptp_step(&ps_frame);
        ps_frame.ptp_phase = e4.ptp.phase;
        ps_frame.ptp_cycles = e4.ptp.cycles;
        ps_frame.ptp_leg = e4.ptp.leg;
        ps_frame.ptp_tick = e4.ptp.tick;
        /* After COMMIT and ACK. Latch identity only, never read the diagnostic
         * slave or copy a second sample from the control interrupt. */
        if (trigger.waiting && (!trigger.update || e4.state == E4_RUN) && (!trigger.unload || unloading) && ps_frame.p0_valid && (ps_frame.stage_readback & 7u) == 7u &&
            (!trigger.update || (ps_frame.adopted_revision &&
                                 ps_frame.adopted_revision != trigger.revision))) {
            trigger.id = feedback.id;
            trigger.tick = feedback.tick;
            trigger.revision = ps_frame.adopted_revision;
            trigger.waiting = false;
            trigger.triggered = true;
        }
        ps_next = ps_index(feedback.id);
#endif
        ps_history[ps_next] = ps_frame;
        ps_next = (ps_next + 1u) % PS_HISTORY;
        if (ps_count < PS_HISTORY) {
            ++ps_count;
        }
    }
#endif
#ifdef AX04B_TIMING
    if (observe_timing) {
        const bool normal_step = dispatch == AX04B_NEW_FRAME && !record.safety_pass &&
            !transport_invalid && ps_valid && result.timing_advanced;
        const bool control_edge = timing_stop_pending || init_reset ||
            driver_reset || pi_reset || record.start_delivered;
        const bool transition = timing_mode == AX05A_IDLE || control_edge;
        const bool valid = collect && normal_step && !transition && safety.armed &&
            record.reference_valid && measured.accepted;
        measured.id = (TimingIdentity){.pl_tick = record.feedback_tick,
            .seq = record.pending_sequence, .sample_id = record.sample_id,
            .version = record.offered_version, .target = record.target,
            .entry_phase = record.entry_phase, .mode = timing_mode, .result = record.result,
            .stop_reason = record.stop_reason, .rate = normal_step ? result.timing_rate : TIMING_BASE};
        measured.applied_coherent = record.applied_coherent;
        measured.applied_version = record.applied_version;
        measured.applied_target = record.applied_target;
        measured.accepted_version = record.accepted_version;
        measured.accepted_target = record.accepted_target;
        measured.pl_status = record.pl_status;
        measured.feedback_status = record.feedback_status;
        measured.quality = record.quality;
        measured.fault = record.fault;
        if (collect) {
            measured.events = (transition ? TIMING_TRANSITION : 0u) |
                (control_edge ? TIMING_CONTROL_EDGE : 0u) |
                (!valid && !transition ? TIMING_INVALID : 0u) |
                (new_overrun ? TIMING_OVERRUN : 0u);
        }
        measured.valid = valid;
        measured.model_ran = dispatch != AX04B_DUPLICATE;
        measured.safety_reentry = cancel_after_submit;
        measured.overrun_delta = overrun_delta;
        measured.entry = record.entry_tick;
        measured.read_done = record.read_done_tick;
        measured.model_done = record.model_done_tick;
        measured.accept_done = record.accept_done_tick;
        measured.ack_done = record.ack_done_tick;
        measured.read_done_valid = measured.ack_done_valid = true;
        ax04b_timing_observe(&timing, &measured, collect);
        TimingFrame *detail = NULL;
        if (collect && timing.detailed && trace_count < TRACE_CAPACITY) {
            detail = &trace_storage.timing[trace_count++];
            *detail = measured;
        }
        if (collect || measured.events != 0u) {
            measured.irq_end = pmu_tick();
            if (detail != NULL) {
                detail->irq_end = measured.irq_end;
            }
            ax04b_timing_irq_end(&timing, &measured);
        }
    }
#endif
    if (trace_on && trace_count < TRACE_CAPACITY) {
        trace[trace_count] = record;
        ++trace_count;
    }
    maximum(&counters.max_irq_window, pmu_tick() - record.entry_tick);
}

static bool setup_interrupt(void)
{
    XScuGic_Config *config = XScuGic_LookupConfig((UINTPTR)XPAR_XSCUGIC_0_BASEADDR);
    if (config == NULL ||
        XScuGic_CfgInitialize(&interrupt_controller, config, config->CpuBaseAddress) != XST_SUCCESS ||
        XScuGic_Connect(&interrupt_controller, ax04b_fabric_irq,
            frame_interrupt, NULL) != XST_SUCCESS) {
        return false;
    }
    XScuGic_SetPriorityTriggerType(&interrupt_controller, ax04b_fabric_irq, 0x90u, 0x1u);
    Xil_ExceptionInit();
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_IRQ_INT,
        (Xil_ExceptionHandler)XScuGic_InterruptHandler, &interrupt_controller);
    XScuGic_Enable(&interrupt_controller, ax04b_fabric_irq);
    Xil_ExceptionEnableMask(XIL_EXCEPTION_IRQ);
    return true;
}

static void disarm_from(bool disconnected)
{
    const uint32_t cpsr = irq_lock();
    const Ax04bCommand command = stopped_command();
#ifdef E4_CONTROL
    const uint32_t ends = loops.ends;
#else
    (void)disconnected;
#endif
    revoke_permission(AX04B_STOP_REQUEST, read_rt(AX04B_STATUS), &command);
    publish_command(&command);
#ifdef E4_CONTROL
    if (disconnected && loops.ends != ends && loops.end_reason == ASSIST_STOP)
        loops.end_reason = ASSIST_LINK;
#endif
    irq_unlock(cpsr);
}

static void disarm(void)
{
    disarm_from(false);
}

#ifdef MBDL4_CONTROL
void mbdl4_disconnected(void)
{
    disarm_from(true);
#ifdef E4_CONTROL
    same_power = false;
#endif
}
#endif

#if defined(AX04B_QEP_FEEDBACK) || AX04B_BUILD_MODE == 3
bool motor_control_qep_feedback_enable(void)
{
    const uint32_t cpsr = irq_lock();
    const uint32_t status = read_rt(AX04B_STATUS);
    const Ax04bCommand *command = &command_slots[active_command];
    bool enabled = false;
#ifdef E4_CONTROL
    if (e4.state != E4_STOP || !e4_idle_outputs() || read_rt(AX04B_IO_CONTROL)) {
        irq_unlock(cpsr);
        return false;
    }
#endif
    if (!safety.armed && !safety.stop_pending && command->online_mode == AX05A_IDLE &&
        (status & (AX04B_ARMED | AX04B_INHIBIT_LATCHED)) == AX04B_INHIBIT_LATCHED) {
        /* Only the existing shared buffer request. STOP and reset clear it in PL. */
        write_rt(AX04B_IO_CONTROL, 1u);
        completion_barrier();
        enabled = read_rt(AX04B_IO_CONTROL) == 1u;
    }
    if (!enabled) {
        stop_pl();
    }
#ifdef E4_CONTROL
    else {
        e4 = (E4Status){.state = E4_FEEDBACK, .v_limit = MC_V_LIMIT, .flags = same_power ? E4_REOPEN : 0};
        memset(&drive, 0, sizeof(drive));
    }
#endif
    irq_unlock(cpsr);
    return enabled;
}
#endif

static bool configure_zero_current(void)
{
    if (ax04b_build_mode == AX04B_AN706) {
        return false; /* Requires the dedicated command with explicit confirmation. */
    }
    if (ax04b_build_mode == AX04B_REAL && !real_gains_supplied) {
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
        xil_printf("AX04B CAL DENIED: supply measured REAL Q24 gains with g first\r\n");
#endif
        return false;
    }
    disarm();
    const bool test = ax04b_build_mode == AX04B_SELFTEST;
    write_diag(CAL_OFFSET_A, 0u);
    write_diag(CAL_OFFSET_B, 0u);
    write_diag(CAL_GAIN_A, test ? UINT32_C(65536) : real_gain_a);
    write_diag(CAL_GAIN_B, test ? UINT32_C(65536) : real_gain_b);
    write_diag(CAL_LOG2, test ? 4u : 10u);
    write_diag(CAL_VERSION, ++calibration_request_version);
    barrier();
    write_diag(CAL_CONTROL, 5u); /* apply the staged bundle and enable automatic zero offset */
    completion_barrier();
    if (!test) {
        write_rt(AX04B_IO_CONTROL, 1u);
    }
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
    xil_printf("AX04B %s calibration requested, output disabled\r\n",
        test ? "synthetic" : "REAL provisional no-power");
#endif
    return true;
}

bool motor_control_stage_real_gains(const char *line)
{
    if (ax04b_build_mode != AX04B_REAL) {
        return false;
    }
    char *end_a, *end_b;
    errno = 0;
    const intmax_t a = strtoimax(line, &end_a, 10);
    const intmax_t b = strtoimax(end_a, &end_b, 10);
    const bool parsed = errno == 0 && end_a != line &&
        isspace((unsigned char)*end_a) && end_b != end_a;
    while (isspace((unsigned char)*end_b)) {
        ++end_b;
    }
    if (!parsed || *end_b != '\0' || a == 0 || b == 0 ||
        a < INT32_MIN || a > INT32_MAX || b < INT32_MIN || b > INT32_MAX) {
        return false;
    }
    disarm();
    real_gain_a = (uint32_t)(int32_t)a;
    real_gain_b = (uint32_t)(int32_t)b;
    real_gains_supplied = true;
    return true;
}

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
static void read_real_gains(void)
{
    if (ax04b_build_mode != AX04B_REAL) {
        xil_printf("AX04B TEST gains fixed\r\n");
        return;
    }
    char line[80];
    if (fgets(line, sizeof(line), stdin) == NULL) {
        return;
    }
    if (!motor_control_stage_real_gains(line)) {
        xil_printf("AX04B expected g <signed_gain_a_q24> <signed_gain_b_q24>\r\n");
        return;
    }
#ifdef AX05A_ONLINE
    xil_printf("AX05A REAL gains staged, request CALIBRATE with zero current\r\n");
#else
    xil_printf("AX04B REAL gain words staged in PS, use c with zero current\r\n");
#endif
}
#endif

#ifdef MBDL4_CONTROL
#if defined(T11_PREVIEW) || !defined(MOTOR_CONTROL_AN706_UNIFIED) || !defined(AX05A_ONLINE)
#error MBDL4 requires the dedicated online AN706 unified build
#endif
uint32_t mbdl4_status(void)
{
    return read_rt(AX04B_DRIVE_STATUS);
}

#ifdef E3_PROFILE
#include "link_ro.h"
_Static_assert(AX04B_APPLICATION_ID == E3_APP_ID, "E3 BSP mismatch");

/* Foreground only. Check the actual IRQ sample and PL grant again at the
 * write, never enable the normal drive or invent ADC/position qualification. */
uint32_t e3_request(const Call *call, Result *result)
{
    const uint32_t cpsr = irq_lock();
    const uint32_t status = read_rt(AX04B_STATUS);
    const uint32_t live = mbdl4_status();
    const uint32_t fault = last_feedback.fault & 15u;
    const uint64_t tick = ((uint64_t)call->ticket.hi << 32) | call->ticket.lo;
    const uint64_t elapsed = last_feedback.tick - tick;
    result->tick = last_feedback.tick;
    result->revision = fault;
    result->firmware_id = live;
    uint32_t decision;
    if (!have_feedback || elapsed >= 500u * AX04B_TICK_STEP ||
        elapsed % AX04B_TICK_STEP != 0 ||
        last_feedback.id - call->ticket.sample != (elapsed / AX04B_TICK_STEP) * AX04B_ID_STEP)
        decision = E3_STALE;
    else if (safety.armed || safety.stop_pending ||
             command_slots[active_command].online_mode != AX05A_IDLE ||
             (status & (AX04B_INHIBIT_LATCHED | AX04B_ARMED)) != AX04B_INHIBIT_LATCHED)
        decision = E3_NOT_IDLE;
    else if (call->op == E3_OPEN) {
        // Opening the shared transceivers is independent of the one-shot.
        if ((live & 63u) || read_rt(AX04B_IO_CONTROL)) decision = E3_BUFFER;
        else {
            write_rt(AX04B_IO_CONTROL, 1u);
            completion_barrier();
            decision = read_rt(AX04B_IO_CONTROL) == 1u ? E3_ACCEPT : E3_BUFFER;
        }
    } else if (call->op != E3_ONCE ||
               (E3_PROFILE == 3 ? call->arg != E3_REL && call->arg != E3_EN && call->arg != E3_RESET
                                : call->arg != E3_PROFILE)) decision = E3_INVALID;
    else if (live & 128u) decision = E3_SPENT;
    else if (!(live & 32u) || read_rt(AX04B_IO_CONTROL) != 1u) decision = E3_BUFFER;
    else if (!(fault & AX04B_AN706_FAULT_KNOWN)) decision = E3_INVALID;
    else if (call->arg == E3_RESET &&
             (call->value != 1u || fault != call->revision ||
              ((fault & 3u) != 0u) != ((fault & AX04B_AN706_FAULT) != 0u))) decision = E3_INVALID;
    else if (call->arg != E3_RESET && (fault & 3u)) decision = E3_ERRI + (fault & 3u) - 1u;
    else if (call->arg != E3_RESET && (fault & AX04B_AN706_FAULT)) decision = E3_AGGREGATE;
    else if ((live & 255u) != 96u) decision = E3_UNQUALIFIED;
    else {
        const uint32_t address = call->arg == E3_RESET ? E3_RESET_REQUEST :
            (E3_PROFILE == 3 && call->arg == E3_EN) ? E3_ENCON_REQUEST : E3_REQUEST;
        write_rt(address, call->ticket.sample);
        completion_barrier();
        decision = (mbdl4_status() & 159u) == (128u | call->arg) ? E3_ACCEPT : E3_VETO;
    }
    irq_unlock(cpsr);
    return decision;
}
#endif

/* Bit 7 is the reset receipt. Require calibrated, ready, no reset, no PWM
 * and the preceding stage actually adopted by PL. */
static bool drive_at(uint32_t stage)
{
    return (mbdl4_status() & 0x7fu) == (0x30u | stage);
}
#endif

static bool arm_test(void)
{
    if (!internal_control()) {
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
        xil_printf("AX04B REAL ARM DENIED: physical validation pending\r\n");
#endif
        return false;
    }
    const uint32_t cpsr = irq_lock();
    const uint32_t status = read_rt(AX04B_STATUS);
    const Ax04bCommand *const requested = &command_slots[active_command];
    observe_pl_permission(status, requested);
    const bool ready =
#ifdef MBDL4_CONTROL
#ifdef E4_CONTROL
        e4_enter_power() &&
#else
        MC_TRIP_READY && feedback_safe && !trip_latch &&
        referenced && an706_qep.qualified && travel_allowed(selected.online_mode, last_feedback.raw_count) &&
        (selected.online_mode == AX05A_ALIGNMENT ? !safety.model_alignment_done : aligned) &&
#endif
        (mbdl4_status() & 0x7fu) == 0x20u &&
#endif
        latest.position_valid && latest.speed_valid &&
        latest.reference_valid && safety.clear_confirmed && !safety.stop_pending;
    if (!ready || safety.armed ||
        (status & (AX04B_ARMED | AX04B_INHIBIT_LATCHED | AX04B_LIVE_INVALID)) != 0u) {
        irq_unlock(cpsr);
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
        xil_printf("AX04B ARM DENIED: wait for qualification and explicit clear\r\n");
#endif
        return false;
    }
    write_rt(AX04B_CONTROL, AX04B_ARM);
    completion_barrier();
    const uint32_t after = read_rt(AX04B_STATUS);
    const StopReason stopped = pl_stop_reason(after);
    if (stopped != AX04B_STOP_NONE) {
        if (stopped != AX04B_STOP_ARM_LOST) {
            revoke_permission(stopped, after, requested);
        }
        irq_unlock(cpsr);
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
        xil_printf("AX04B PL ARM rejected\r\n");
#endif
        return false;
    }
    Ax04bCommand command = stopped_command();
#ifndef AX05A_ONLINE
    command.frame[AX04B_CMD_PWM] = 1.0;
    command.frame[AX04B_CMD_PI_RESET] = 0.0;
    command.relcon = true;
    command.encon = true;
    command.oe_disable = false;
#endif
    consumed_start = command.start_ticket;
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
    host_frames = HOST_FRAMES;
#endif
#ifdef E4_CONTROL
    e4.state = E4_ARMED;
    e4.wait = 1;
    drive.expect = false;
#endif
    safety.armed = true;
    safety.clear_confirmed = false;
    publish_command(&command);
    irq_unlock(cpsr);
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
#ifdef MBDL4_CONTROL
    xil_printf("MBDL4 armed, waiting for PL stage readback\r\n");
#elif defined(T11_PREVIEW)
    xil_printf("T11 internal preview only, outputs disabled\r\n");
#else
    xil_printf("AX04B internal SELFTEST armed\r\n");
#endif
#endif
    return true;
}

static bool clear_request(void)
{
    const uint32_t cpsr = irq_lock();
    Ax04bCommand command = command_slots[active_command];
    observe_pl_permission(read_rt(AX04B_STATUS), &command);
    if (safety.armed
#ifdef E4_CONTROL
        || !e4_enter_power() || command.clear_ticket != consumed_clear
#endif
        ) {
        irq_unlock(cpsr);
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
        xil_printf("AX04B CLEAR DENIED: stop first\r\n");
#endif
        return false;
    }
    safety.clear_confirmed = false;
    ++command.clear_ticket;
    publish_command(&command);
    irq_unlock(cpsr);
#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
    xil_printf("AX04B clear requested on the next clean frame\r\n");
#endif
    return true;
}

#ifndef AX05A_ONLINE
static void test_command(char key)
{
    const uint32_t cpsr = irq_lock();
    Ax04bCommand command = command_slots[active_command];
    const uint32_t status = read_rt(AX04B_STATUS);
    observe_pl_permission(status, &command);
    /* Init_Reset and a reset-only F_Reset packet remain available while
     * stopped. The independent REAL output policy continues to deny them. */
    if (ax04b_build_mode != AX04B_SELFTEST ||
        ((key == 'i' || key == 'j') && !safety.armed)) {
        irq_unlock(cpsr);
        xil_printf("AX04B test reference denied\r\n");
        return;
    }
    if (key == 'j') {
        command.frame[AX04B_CMD_ALIGN_ENABLE] = 0.0;
        command.frame[AX04B_CMD_IQ_TEST] = 1.0;
        command.frame[AX04B_CMD_IQ_TEST_REF] = 0.1;
    } else if (key == 'i') {
        command.frame[AX04B_CMD_IQ_TEST] = 0.0;
        command.frame[AX04B_CMD_IQ_TEST_REF] = 0.0;
        command.frame[AX04B_CMD_ALIGN_ENABLE] = 1.0;
        ++command.start_ticket;
    } else if (key == 'z') {
        ++command.init_reset_ticket;
    } else {
        ++command.freset_ticket;
    }
    publish_command(&command);
    irq_unlock(cpsr);
    xil_printf("AX04B internal SELFTEST command %c queued\r\n", key);
}
#endif

#ifdef AX05A_ONLINE
static uint32_t next_revision(void)
{
    if (++online_revision == 0u) {
        ++online_revision;
    }
    return online_revision;
}

static Ax05aDecision validate_setpoints(const Ax05aRequest *request, Ax05aMode mode)
{
    if (!isfinite(request->position_mm) || !isfinite(request->speed_mm_s) ||
        !isfinite(request->id_a) || !isfinite(request->iq_a)) {
        return AX05A_BAD_REQUEST;
    }
#ifdef E4_CONTROL
    if (!isfinite(request->fine_phase_rad)) return AX05A_BAD_REQUEST;
    if (fabs(request->fine_phase_rad) > 0x1.921fb54442d18p+1) return AX05A_OUT_OF_RANGE;
    if (mode == AX05A_VOLTAGE) {
        /* The fixed-width request uses its d/q slots in V in this mode. */
        if (request->position_mm != 0 || request->speed_mm_s != 0) return AX05A_BAD_REQUEST;
        return fabs(request->id_a) <= MC_U_TEST_LIMIT && fabs(request->iq_a) <= MC_U_TEST_LIMIT
            ? AX05A_ACCEPTED : AX05A_OUT_OF_RANGE;
    }
    if (request->fine_phase_rad != 0 && (mode != AX05A_CURRENT || aligned))
        return AX05A_BAD_REQUEST;
    const double v_limit = e4.v_limit;
#else
    const double v_limit = MC_V_LIMIT;
#endif
    if (fabs(request->position_mm) > MC_X_SOFT || fabs(request->speed_mm_s) > v_limit ||
        fabs(request->id_a) > MC_ID_LIMIT || fabs(request->iq_a) > MC_IQ_LIMIT) {
        return AX05A_OUT_OF_RANGE;
    }
    if ((mode != AX05A_POSITION && request->position_mm != 0.0) ||
        (mode != AX05A_SPEED && request->speed_mm_s != 0.0) ||
        (mode != AX05A_CURRENT && request->iq_a != 0.0) ||
        (mode == AX05A_ALIGNMENT && request->id_a != 0.0)) {
        return AX05A_BAD_REQUEST;
    }
    return AX05A_ACCEPTED;
}

static void setpoints(Ax04bCommand *command, const Ax05aRequest *request)
{
    command->frame[AX04B_CMD_POSITION] = request->position_mm;
    command->frame[AX04B_CMD_SPEED] = request->speed_mm_s;
#ifdef E4_CONTROL
    command->fine_phase_rad = request->fine_phase_rad;
    if (request->mode == AX05A_VOLTAGE) {
        command->ud_v = request->id_a;
        command->uq_v = request->iq_a;
        command->frame[AX04B_CMD_ID_REF] = command->frame[AX04B_CMD_IQ_TEST_REF] = 0;
        return;
    }
#endif
    command->frame[AX04B_CMD_ID_REF] = request->id_a;
    command->frame[AX04B_CMD_IQ_TEST_REF] = request->iq_a;
}

static Ax05aDecision change_selection(const Ax05aRequest *request, uint32_t *revision)
{
#ifndef E4_CONTROL
    if (safety.armed) {
        return AX05A_STOP_FIRST;
    }
#endif
    if (request->action == AX05A_SELECT) {
#if defined(MBDL4_CONTROL) && !defined(E4_CONTROL) && !defined(MC_CURRENT_RESEARCH)
        if (request->mode == AX05A_CURRENT) return AX05A_BAD_REQUEST;
#endif
        if (request->mode < AX05A_CURRENT || request->mode > AX05A_LAST_MODE) {
            return AX05A_BAD_REQUEST;
        }
        const Ax05aDecision decision = validate_setpoints(request, request->mode);
        if (decision != AX05A_ACCEPTED) {
            return decision;
        }
#ifdef E4_CONTROL
        selected = (Ax04bCommand){0};
        confirmed_revision = 0;
#endif
        selected.online_mode = (uint32_t)request->mode;
        setpoints(&selected, request);
        have_selection = true;
    } else if (request->action == AX05A_FINE_PHASE) {
        if (!have_selection || request->selected_revision != selected.online_revision) {
            return AX05A_NOT_READY;
        }
#ifdef MBDL4_CONTROL
        // Keep the generated alignment bias, never add an operator offset.
        return AX05A_REAL_INHIBITED;
#else
        if (!isfinite(request->fine_phase_rad)) {
            return AX05A_BAD_REQUEST;
        }
        if (fabs(request->fine_phase_rad) > 0x1.921fb54442d18p+1) {
            return AX05A_OUT_OF_RANGE;
        }
        selected.fine_phase_rad = request->fine_phase_rad;
#endif
    } else {
        if (!have_selection || request->selected_revision != selected.online_revision) {
            return AX05A_NOT_READY;
        }
        confirmed_revision = selected.online_revision;
        selection_confirmed = true;
        *revision = confirmed_revision;
        return AX05A_ACCEPTED;
    }
    selected.online_revision = next_revision();
    selection_confirmed = false;
    *revision = selected.online_revision;
    return AX05A_ACCEPTED;
}

static Ax05aDecision apply_command(const Ax05aRequest *request, uint32_t *revision)
{
    Ax04bCommand command = command_slots[active_command];
    observe_pl_permission(read_rt(AX04B_STATUS), &command);
#ifdef E4_CONTROL
    if (!e4_allowed(request)) return AX05A_NOT_READY;
#endif
    switch (request->action) {
#ifdef MBDL4_CONTROL
    case AX05A_REFERENCE:
        if (safety.armed || safety.stop_pending || !an706_qep.qualified || referenced ||
            !latest.position_valid || !latest.speed_valid || an706_qep.origin != last_feedback.raw_count ||
            read_rt(AX04B_MECHANICAL_ZERO) != an706_qep.origin ||
            !(read_rt(AX04B_STATUS) & AX04B_INHIBIT_LATCHED)) return AX05A_NOT_READY;
        referenced = true;
        selected.fine_phase_rad = 0.0;
        have_selection = selection_confirmed = false;
        forget_alignment();
        ++command.init_reset_ticket;
        break;
#ifndef E4_CONTROL
    case AX05A_PAUSE: {
        if (!safety.armed || !aligned || !referenced || (mbdl4_status() & 127u) != 63u)
            return AX05A_NOT_READY;
        // A revoke before P300 invalidates this slot. Pause only after the
        // feedback IRQ and leave the end-of-period guard for the AXI write.
        const uint32_t phase = read_rt(AX04B_PHASE);
        if (phase < 300u || phase > 4400u) return AX05A_PENDING;
        write_rt(AX04B_CONTROL, AX04B_PAUSE);
        completion_barrier();
        if ((read_rt(AX04B_STATUS) & (AX04B_ARMED | AX04B_INHIBIT_LATCHED)) != AX04B_INHIBIT_LATCHED ||
            read_rt(AX04B_IO_CONTROL) != 1u || (mbdl4_status() & 31u)) {
            revoke_permission(AX04B_STOP_LIVE, read_rt(AX04B_STATUS), &command);
            return AX05A_PL_DENIED;
        }
        command = stopped_command();
        safety.armed = safety.clear_confirmed = selection_confirmed = false;
        safety.stop_pending = true;
        if (move_pending_revision != 0u) {
            host_receipt_revision = move_pending_revision;
            host_receipt_status = 7u;
            move_pending_revision = 0u;
        }
        break;
    }
#endif
#endif
    case AX05A_SELECT:
    case AX05A_FINE_PHASE:
    case AX05A_CONFIRM:
        return change_selection(request, revision);
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
    case AX05A_RELAY:
    case AX05A_ENABLE:
        if (!safety.armed || safety.stop_pending ||
#ifdef E4_CONTROL
            (request->action == AX05A_ENABLE &&
             (!selection_confirmed || request->selected_revision != confirmed_revision)) ||
#else
            !selection_confirmed || request->selected_revision != confirmed_revision ||
#endif
            command.online_mode != AX05A_IDLE || command.encon ||
            (request->action == AX05A_ENABLE) != command.relcon) {
            return AX05A_NOT_READY;
        }
#ifdef MBDL4_CONTROL
        if (!drive_at(command.relcon ? 1u : 0u)) {
            return AX05A_PENDING;
        }
#endif
        command.relcon = true;
        command.encon = request->action == AX05A_ENABLE;
        command.oe_disable = false;
        break;
#endif
    case AX05A_START:
    case AX05A_ALIGN_START: {
#if defined(T11_PREVIEW) || defined(MBDL4_CONTROL)
        if (!command.relcon || !command.encon || command.oe_disable) {
            return AX05A_NOT_READY;
        }
#endif
        const bool align = request->action == AX05A_ALIGN_START;
        if (ax04b_build_mode == AX04B_REAL) {
            return AX05A_REAL_INHIBITED;
        }
        if (!safety.armed || safety.stop_pending || !selection_confirmed ||
            request->selected_revision != confirmed_revision ||
            command.online_mode != AX05A_IDLE ||
            align != (selected.online_mode == AX05A_ALIGNMENT)) {
            return AX05A_NOT_READY;
        }
#ifdef MBDL4_CONTROL
        if (!travel_allowed(selected.online_mode, last_feedback.raw_count)) {
            revoke_permission(AX04B_STOP_TRAVEL, read_rt(AX04B_STATUS), &command);
            return AX05A_OUT_OF_RANGE;
        }
#ifndef E4_CONTROL
        if (!referenced || (!align && !aligned) || (align && safety.model_alignment_done))
            return AX05A_NOT_READY;
#endif
        if (align) forget_alignment();
#ifdef E4_CONTROL
        if (selected.online_mode == AX05A_POSITION) {
            drive.ptp_revision = e4.arrival_revision = 0;
            e4.ptp = (E4Ptp){0};
        }
#endif
        if (!drive_at(3u)) {
            return AX05A_PENDING;
        }
#endif
        command.online_mode = selected.online_mode;
        command.fine_phase_rad = selected.fine_phase_rad;
        command.frame[AX04B_CMD_IQ_TEST] = command.online_mode == AX05A_CURRENT;
        command.frame[AX04B_CMD_POSITION_LOOP] = command.online_mode == AX05A_POSITION;
        command.frame[AX04B_CMD_SPEED_LOOP] = command.online_mode == AX05A_POSITION ||
            command.online_mode == AX05A_SPEED;
        command.frame[AX04B_CMD_ALIGN_ENABLE] = align;
        command.frame[AX04B_CMD_PWM] = 1.0;
        command.frame[AX04B_CMD_PI_RESET] = 0.0;
#ifdef E4_CONTROL
        /* Bind one angle source at START. Loss of an established QEP
         * alignment must stop the drive, never switch a running current loop. */
        command.fixed_test_angle = command.online_mode == AX05A_VOLTAGE ||
            (command.online_mode == AX05A_CURRENT && !aligned);
        command.ud_v = selected.ud_v;
        command.uq_v = selected.uq_v;
        if (command.online_mode == AX05A_VOLTAGE) {
            command.frame[AX04B_CMD_IQ_TEST] = 1.0;
            command.frame[AX04B_CMD_PI_RESET] = 1.0;
        }
#endif
        command.relcon = true;
        command.encon = true;
        command.oe_disable = false;
        command.frame[AX04B_CMD_ID_REF] = selected.frame[AX04B_CMD_ID_REF];
        command.frame[AX04B_CMD_IQ_TEST_REF] = selected.frame[AX04B_CMD_IQ_TEST_REF];
        command.frame[AX04B_CMD_SPEED] = selected.frame[AX04B_CMD_SPEED];
        command.frame[AX04B_CMD_POSITION] = selected.frame[AX04B_CMD_POSITION];
        /* Ready is produced by the running Host; a position SEND is separate. */
        if (align) {
            ++command.start_ticket;
        }
        break;
    }
#ifdef E4_CONTROL
    case AX05A_PTP:
#endif
    case AX05A_SETPOINT: {
        if (ax04b_build_mode == AX04B_REAL) {
            return AX05A_REAL_INHIBITED;
        }
        const Ax05aMode mode = (Ax05aMode)command.online_mode;
        if (!safety.armed || mode == AX05A_IDLE || mode == AX05A_ALIGNMENT ||
            request->mode != mode || request->selected_revision != confirmed_revision) {
            return AX05A_NOT_READY;
        }
#ifdef MBDL4_CONTROL
        if (!travel_allowed(mode, last_feedback.raw_count)) {
            revoke_permission(AX04B_STOP_TRAVEL, read_rt(AX04B_STATUS), &command);
            return AX05A_OUT_OF_RANGE;
        }
        if ((mbdl4_status() & 0x7fu) != 0x3fu) {
            return AX05A_PENDING;
        }
#endif
        const Ax05aDecision decision = validate_setpoints(request, mode);
        if (decision != AX05A_ACCEPTED) {
            return decision;
        }
        if (mode == AX05A_POSITION) {
            if (move_pending_revision != 0u) {
                return AX05A_PENDING;
            }
            if (ps_count == 0u) {
                return AX05A_NOT_READY;
            }
            /* Ready must come from a control frame that consumed this command. */
            const Ax05aPsFrame *ready_frame = &ps_history[(ps_next + PS_HISTORY - 1u) % PS_HISTORY];
            if (!ready_frame->host_ready || ready_frame->mode != AX05A_POSITION ||
                ready_frame->command_revision != command.online_revision) {
                return AX05A_NOT_READY;
            }
#ifdef E4_CONTROL
            if (request->action == AX05A_PTP && !e4_plan_valid(request))
                return AX05A_OUT_OF_RANGE;
            e4_begin_move(request, ready_frame->selected_position_mm);
#endif
            command.frame[AX04B_CMD_MOVE] = 1.0 - command.frame[AX04B_CMD_MOVE];
        }
        setpoints(&command, request);
#ifdef E4_CONTROL
        if (request->action == AX05A_PTP) command.frame[AX04B_CMD_POSITION] = e4.ptp.target_mm;
#endif
        break;
    }
    case AX05A_ALIGN_RESET:
    case AX05A_DRIVER_RESET:
        if (ax04b_build_mode == AX04B_REAL) {
            return AX05A_REAL_INHIBITED;
        }
        if (safety.armed) {
            return AX05A_STOP_FIRST;
        }
        if (request->action == AX05A_ALIGN_RESET) {
            if (command.init_reset_ticket != consumed_init_reset) {
                return AX05A_PENDING;
            }
#ifdef MBDL4_CONTROL
            forget_alignment();
#endif
            ++command.init_reset_ticket;
        } else {
#ifdef MBDL4_CONTROL
            // Driver minimum pulse width still awaits device confirmation.
            return AX05A_REAL_INHIBITED;
#else
            if (command.freset_ticket != consumed_freset) {
                return AX05A_PENDING;
            }
            ++command.freset_ticket;
#endif
        }
        break;
    case AX05A_PI_RESET:
        if (command.pi_reset_ticket != consumed_pi_reset) {
            return AX05A_PENDING;
        }
        ++command.pi_reset_ticket;
        break;
    default:
        return AX05A_BAD_REQUEST;
    }
    command.online_revision = next_revision();
#ifdef E4_CONTROL
    if (request->action == AX05A_PTP) drive.ptp_revision = move_pending_revision = command.online_revision;
#endif
    if (request->action == AX05A_SETPOINT && command.online_mode == AX05A_POSITION) {
        move_pending_revision = command.online_revision;
    }
    publish_command(&command);
    *revision = command.online_revision;
    return AX05A_ACCEPTED;
}

Ax05aReply ax05a_submit(const Ax05aRequest *request)
{
    Ax05aReply reply = {.decision = AX05A_BAD_REQUEST};
    if (request == NULL) {
        return reply;
    }
    reply.request_id = request->request_id;
    if (request->schema == AX05A_SCHEMA && request->action == AX05A_STOP) {
        disarm();
        reply.decision = AX05A_ACCEPTED;
        return reply;
    }
#ifdef AX04B_QEP_FEEDBACK
    if (request->schema == AX05A_SCHEMA) {
        reply.decision = AX05A_REAL_INHIBITED;
        return reply;
    }
#endif
#ifdef MBDL4_CONTROL
    /* Old clients cannot use the internal ARM command for a live drive. */
    if (request->schema == AX05A_SCHEMA && request->action == AX05A_ARM) {
#else
    if (ax04b_build_mode == AX04B_AN706 && request->schema == AX05A_SCHEMA &&
        (!internal_control() || request->action == AX05A_DRIVER_RESET)) {
#endif
        reply.decision = AX05A_REAL_INHIBITED;
        return reply;
    }
    const uint32_t distance = request->request_id - last_request_id;
    if (request->schema != AX05A_SCHEMA ||
        (have_request && (distance == 0u || distance >= UINT32_C(0x80000000)))) {
        return reply;
    }
    have_request = true;
    last_request_id = request->request_id;
#ifdef E4_CONTROL
    if ((request->action == AX05A_REFERENCE || request->action == AX05A_PREPARE ||
         request->action == AX05A_CH5_ENTER) && !e4_snapshot_matches(true)) {
        reply.decision = AX05A_NOT_READY;
        return reply;
    }
    if ((e4.flags & E4_CH5_MODE) && request->action != AX05A_CH5_EXIT &&
        request->action != AX05A_CH5_RELAY && request->action != AX05A_CONTACT) {
        reply.decision = AX05A_NOT_READY;
        return reply;
    }
    if (request->action == AX05A_PAUSE ||
        (request->action >= AX05A_PRECHARGE && request->action != AX05A_PTP)) {
        const uint32_t lock = irq_lock();
        const uint32_t status = read_rt(AX04B_STATUS);
        observe_pl_permission(status, &command_slots[active_command]);
        reply.decision = e4_special(request, status, &reply.accepted_revision);
        irq_unlock(lock);
        return reply;
    }
#endif
#ifdef MBDL4_CONTROL
    if (request->action == AX05A_ARM_MBDL4) {
#else
    if (request->action == AX05A_ARM) {
#endif
        if (!internal_control()) {
            reply.decision = AX05A_REAL_INHIBITED;
#ifndef E4_CONTROL
        } else if (!selection_confirmed || request->selected_revision != confirmed_revision) {
            reply.decision = AX05A_NOT_READY;
#endif
        } else {
            reply.decision = arm_test() ? AX05A_ACCEPTED : AX05A_PL_DENIED;
        }
    } else if (request->action == AX05A_CLEAR) {
        reply.decision = clear_request() ? AX05A_ACCEPTED : AX05A_STOP_FIRST;
    } else if (request->action == AX05A_CALIBRATE) {
        if (ax05a_control_status().armed) {
            reply.decision = AX05A_STOP_FIRST;
        } else {
            reply.decision = configure_zero_current() ? AX05A_ACCEPTED : AX05A_NOT_READY;
        }
    } else {
        const uint32_t cpsr = irq_lock();
        reply.decision = apply_command(request, &reply.accepted_revision);
#ifdef E4_CONTROL
        if (reply.decision == AX05A_ACCEPTED) e4_accepted(request->action);
#endif
        irq_unlock(cpsr);
    }
    return reply;
}

Ax05aControlStatus ax05a_control_status(void)
{
    const uint32_t cpsr = irq_lock();
    const bool permission_lost = safety.armed &&
        pl_stop_reason(read_rt(AX04B_STATUS)) != AX04B_STOP_NONE;
    const Ax05aControlStatus control = {
        .selected_revision = selected.online_revision,
        .confirmed_revision = confirmed_revision,
        .dispatched_revision = command_slots[active_command].online_revision,
        .selected_mode = (Ax05aMode)selected.online_mode,
        .selection_confirmed = selection_confirmed && !permission_lost,
        .armed = safety.armed && !permission_lost,
        .clear_confirmed = safety.clear_confirmed,
        .stop_pending = safety.stop_pending || permission_lost
    };
    irq_unlock(cpsr);
    return control;
}
#endif

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
static void status_report(void)
{
    double values[AX04B_TELEMETRY_WORDS];
    const uint32_t cpsr = irq_lock();
    const uint32_t service_start = pmu_tick();
    const uint32_t status = read_rt(AX04B_STATUS);
    observe_pl_permission(status, &command_slots[active_command]);
    const uint32_t services = ax04b_model_service(values);
    const FrameRecord record = latest;
    const Counters counts = counters;
    const bool armed = safety.armed && !safety.stop_pending;
    maximum(&counters.max_service_mask, pmu_tick() - service_start);
    irq_unlock(cpsr);

    printf("AX04B mode=%" PRIu32 " status=%08" PRIx32 " events=%" PRIu32
        " spur=%" PRIu32 " duplicate=%" PRIu32 " safety_dup=%" PRIu32
        " snapshot_error=%" PRIu32 " overrun=%" PRIu32 " receipt_ok=%" PRIu32
        " rejected=%" PRIu32 " stop=%" PRIu32 "\r\n",
        ax04b_build_mode, status, counts.frames, counts.spurious,
        counts.duplicate, counts.safety_duplicate, counts.bad_snapshot,
        counts.overruns, counts.accepted, counts.rejected, counts.transport_stop);
    printf("armed=%u permit=%u stop_pending=%u stop_reason=%u stop_pl=%08" PRIx32
        " clear_ok=%" PRIu32 " clear_denied=%" PRIu32 " safety_calls=%" PRIu32
        " state=%" PRIu32 " done=%u align_id=%.6f start_ticket=%" PRIu32 "\r\n",
        (unsigned)armed, (unsigned)record.drive_permitted, (unsigned)record.stop_pending,
        (unsigned)record.stop_reason, record.stop_status, counts.clear_confirmed,
        counts.clear_denied, counts.safety_passes, record.alignment_state,
        (unsigned)record.alignment_done, record.alignment_id, record.start_ticket);
    printf("sample=%" PRIu32 " tick=%" PRIu64 " source=%s quality=%08" PRIx32
        " cal=%" PRIu32 " config=%" PRIu32 " fault=%08" PRIx32
        " pos=%.6f speed=%.6f pv=%u sv=%u model_ver=%" PRIu32
        " receipt=%" PRIu32 ":%" PRIu32 " applied=%" PRIu32 ":%" PRIu32
        " applied_coherent=%u service=%" PRIu32 "\r\n", record.sample_id, record.feedback_tick,
        (record.quality & AX04B_TEST_SOURCE) != 0u ? "TEST" : "REAL",
        record.quality, record.calibration_version, record.config_version,
        record.fault, values[2], values[3], (unsigned)record.position_valid,
        (unsigned)record.speed_valid, record.model_version,
        record.accepted_version, record.accepted_target, record.applied_version,
        record.applied_target, (unsigned)record.applied_coherent, services);
    printf("PMU divider=%" PRIu32 " max_read=%" PRIu32 " max_model=%" PRIu32
        " max_submit=%" PRIu32 " max_irq_body=%" PRIu32
        " last_max_service_mask=%" PRIu32 "\r\n",
        pmu_divisor(), counts.max_read, counts.max_model, counts.max_submit,
        counts.max_irq_window, counts.max_service_mask);
}

static void trace_start(void)
{
    const uint32_t cpsr = irq_lock();
#ifdef AX05A_ONLINE
    if (online_trace.active) {
        irq_unlock(cpsr);
        return;
    }
    online_trace.count = 0u;
#endif
    trace_count = 0u;
    trace_on = true;
    irq_unlock(cpsr);
    xil_printf("AX04B recording up to 256 IRQ records\r\n");
}

static void print_irq_record(const FrameRecord *record)
{
    printf("%" PRIu32 ",%" PRIu32 ",%" PRIu64 ",%" PRIu32 ",%" PRIu32 ",%"
        PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32
        ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%"
        PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32
        ",%" PRIu32 ",%u,%u,%u,%u,%" PRIu32 ",%" PRIu32 ",%u,%u,%u,%u,"
        "%" PRIu32 ",%u,%" PRIu32 ",%u,%.9f\r\n",
        record->pending_sequence, record->sample_id, record->feedback_tick,
        record->entry_phase, record->quality, record->fault, record->calibration_version,
        record->config_version, record->model_version, record->feedback_status,
        record->target, record->offered_version, record->accepted_version,
        record->accepted_target, record->applied_version, record->applied_target,
        record->result, record->flags, record->entry_tick, record->read_done_tick,
        record->model_done_tick, record->accept_done_tick, record->ack_done_tick,
        (unsigned)record->position_valid, (unsigned)record->speed_valid,
        (unsigned)record->reference_valid, (unsigned)record->applied_coherent,
        record->pl_status, record->stop_status, (unsigned)record->stop_reason,
        (unsigned)record->stop_pending, (unsigned)record->drive_permitted,
        (unsigned)record->safety_pass, record->start_ticket, (unsigned)record->start_delivered,
        record->alignment_state, (unsigned)record->alignment_done, record->alignment_id);
}

static void trace_dump(void)
{
    const uint32_t cpsr = irq_lock();
    trace_on = false;
    const unsigned count = trace_count;
    irq_unlock(cpsr);
    printf("seq,id,tick,phase50MHz,quality,fault,cal_ver,cfg_ver,model_ver,fb_status,"
        "target,offer,accept_ver,accept_target,apply_ver,apply_target,result,flags,"
        "entry_pmu,read_pmu,model_pmu,accept_pmu,ack_pmu,pv,sv,rv,applied_coherent,"
        "pl_status,stop_pl,stop_reason,stop_pending,drive_permitted,safety_pass,"
        "start_ticket,start_delivered,alignment_state,alignment_done,alignment_id\r\n");
    for (unsigned i = 0u; i < count; ++i) {
        print_irq_record(&trace[i]);
    }
}

#endif

static bool diagnostic_begin(uint32_t *sequence)
{
    /* The AN706 publishes after the PWM receipt even when PL has adopted no reference.
     * Two completed IRQs guarantee at least one observation was published. */
    if (ax04b_build_mode == AX04B_AN706 ? counters.frames < 2u :
        (read_rt(AX04B_STATUS) & AX04B_APPLIED_SEEN) == 0u) {
        return false;
    }
    *sequence = read_diag(0x0u);
    return true;
}

static uint32_t diagnostic_word(unsigned index)
{
    return read_diag(0x0cu + index * 4u);
}

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
static void diagnostics_dump(void)
{
#ifdef AX05A_ONLINE
    Ax05aDiagnostics diagnostics;
    if (!ax05a_read_diagnostics(&diagnostics)) {
        xil_printf("AX05A no diagnostic snapshot yet\r\n");
        return;
    }
    printf("AX05A diag seq=%" PRIu32 " rt_sample=%" PRIu32 " fault=%08" PRIx32
        " ack=%" PRIu32 " commit=%" PRIu32 " rejected=%" PRIu32
        " adopted_compare=%" PRIu32 ":%" PRIu32 ",%" PRIu32 ",%" PRIu32 " coherent=%u\r\n",
        diagnostics.sequence, diagnostics.rt_sample_id, diagnostics.rt_fault,
        diagnostics.exact_ack_count, diagnostics.commits, diagnostics.rejects,
        diagnostics.pwm_adopted_sequence, diagnostics.pwm_compare[0], diagnostics.pwm_compare[1],
        diagnostics.pwm_compare[2], (unsigned)diagnostics.pwm_receipt_coherent);
    for (unsigned i = 0u; i < DIAG_WORDS; ++i) {
        printf("%u,%08" PRIx32 "\r\n", i, diagnostics.words[i]);
    }
#else
    uint32_t words[DIAG_WORDS];
    uint32_t sequence;
    if (!diagnostic_begin(&sequence)) {
        xil_printf("AX04B wait for first adopted frame before diagnostic snapshot\r\n");
        return;
    }
    for (unsigned i = 0u; i < DIAG_WORDS; ++i) {
        words[i] = diagnostic_word(i);
    }
    printf("AX04B legacy 80-word adopted-PWM diagnostic seq=%" PRIu32 "\r\n", sequence);
    for (unsigned i = 0u; i < DIAG_WORDS; ++i) {
        printf("%u,%08" PRIx32 "\r\n", i, words[i]);
    }
#endif
}

#endif

#ifdef AX05A_ONLINE
static double diagnostic_fixed(uint32_t raw, double scale)
{
    const int64_t signed_raw = raw <= INT32_MAX ? raw : (int64_t)raw - INT64_C(4294967296);
    return (double)signed_raw * scale;
}

static bool matching_ps_frame(Ax05aSample *sample, bool history)
{
    const uint32_t cpsr = irq_lock();
    const uint32_t service_start = pmu_tick();
    bool found = false;
#ifdef E4_CONTROL
    const Ax05aPsFrame *slot = &ps_history[ps_index(sample->sample_id)];
    if (ps_count && slot->sample_id == sample->sample_id && slot->tick == sample->tick) {
        sample->ps = *slot;
        found = true;
    }
#else
    for (unsigned i = 0u; i < ps_count; ++i) {
        const Ax05aPsFrame *frame = &ps_history[(ps_next + PS_HISTORY - 1u - i) % PS_HISTORY];
        if (frame->sample_id == sample->sample_id && frame->tick == sample->tick) {
            sample->ps = *frame;
            found = true;
            break;
        }
    }
#endif
    if (history) {
        sample->an706.qep_buffer_requested = found && sample->ps.qep_feedback_qualified;
    } else if (sample->an706.present) {
        sample->an706.qep_buffer_requested = read_rt(AX04B_IO_CONTROL) == 1u;
        if (!sample->an706.qep_buffer_requested || !an706_qep.qualified ||
            sample->ps.qep_feedback_epoch != an706_qep.epoch) {
            sample->ps.qep_feedback_qualified = false;
            sample->ps.position_valid = false;
            sample->ps.speed_valid = false;
        }
    }
    maximum(&counters.max_service_mask, pmu_tick() - service_start);
    irq_unlock(cpsr);
    return found;
}

static bool an706_sample_fresh(const Ax05aSample *sample)
{
    const uint32_t cpsr = irq_lock();
    const uint64_t age = last_feedback.tick - sample->tick;
    const uint32_t distance = last_feedback.id - sample->sample_id;
    irq_unlock(cpsr);
    // The diagnostic snapshot can lag the P300 IRQ by one control slot.
    return (age == 0u && distance == 0u) ||
        (age == AX04B_TICK_STEP && distance == AX04B_ID_STEP);
}

static bool an706_snapshot_header(uint32_t epoch, uint32_t flags, uint32_t ident, uint32_t schema)
{
    return (flags & 1u) != 0u && epoch == AN706_DIAG_EPOCH &&
        ident == AN706_DIAG_IDENT && schema == AN706_DIAG_SCHEMA;
}

static int32_t signed_word(uint32_t word)
{
    return word <= INT32_MAX ? (int32_t)word : (int32_t)((int64_t)word - INT64_C(4294967296));
}

static void read_an706(Ax05aSample *sample)
{
    Ax05aAn706 *adc = &sample->an706;
    const uint32_t quality = sample->adc_quality;
    adc->present = true;
    adc->valid_mask = quality & 0x3fu;
    adc->raw_valid = (quality & 0x780u) == 0x80u;
    uint32_t pair = 0;
    for (unsigned i = 0u; i < AN706_LANES; ++i) {
        if ((i & 1u) == 0u) {
            pair = diagnostic_word(6u + i / 2u);
        }
        const uint32_t raw = (pair >> (16u * (i & 1u))) & 0xffffu;
        adc->raw[i] = (int16_t)(raw < 0x8000u ? (int32_t)raw : (int32_t)raw - 65536);
        adc->sample_version[i] = diagnostic_word(17u + i);
        adc->active_bias_q16[i] = signed_word(diagnostic_word(34u + i));
        if (i + 1u < AN706_LANES) {
            adc->active_version[i] = diagnostic_word(i < 2u ? 39u + i : 75u + i);
        }
    }
    adc->convst_count = diagnostic_word(22);
    adc->cal_samples = diagnostic_word(23) & 0xffffu;
    adc->qep_count = signed_word(diagnostic_word(24));
    const uint32_t status = diagnostic_word(26);
    adc->z_seen = (status & 1u) != 0u;
    sample->encoder_angle_valid = (status & 2u) != 0u;
    adc->active_enable = (status >> 15) & 31u;
    adc->fault = (status >> 20) & 15u;
    adc->z_count = signed_word(diagnostic_word(27));
    const uint32_t z_tick_low = diagnostic_word(28);
    adc->z_tick = ax04b_join_words(z_tick_low, diagnostic_word(29));
    const uint32_t theta_low = diagnostic_word(30);
    sample->encoder_angle_rad = diagnostic_fixed(diagnostic_word(31), 1.0) + (double)theta_low * 0x1p-32;
    adc->phase_count = diagnostic_word(32);
    adc->encoder_version = diagnostic_word(33);
    sample->ia_a = diagnostic_fixed(diagnostic_word(10), 0x1p-24);
    sample->ib_a = diagnostic_fixed(diagnostic_word(11), 0x1p-24);
    sample->ic_a = diagnostic_fixed(diagnostic_word(12), 0x1p-24);
    adc->idc_a = diagnostic_fixed(diagnostic_word(13), 0x1p-24);
    adc->vdc_v = (double)diagnostic_word(14) * 0x1p-24;
    const uint32_t sum_low = diagnostic_word(15);
    adc->current_sum_a = diagnostic_fixed(diagnostic_word(16), 256.0) + (double)sum_low * 0x1p-24;
    sample->current_valid = (adc->valid_mask & 7u) == 7u;
    sample->offset_a_counts = (double)adc->active_bias_q16[0] * 0x1p-16;
    sample->offset_b_counts = (double)adc->active_bias_q16[1] * 0x1p-16;
    sample->adc_calibration_version = adc->sample_version[0];
    adc->foc_vdc_v = (double)diagnostic_word(55) * 0x1p-24;
}

static bool read_snapshot(Ax05aSample *sample, bool history, uint32_t id)
{
#ifndef E4_CONTROL
    (void)id;
#endif
    if (sample == NULL) {
        return false;
    }
    *sample = (Ax05aSample){.schema = AX05A_SCHEMA};
#ifdef E4_CONTROL
    if (history) {
        sample->pl_sequence = read_diag(0x800u + (id & 0x7fcu));
    } else
#endif
    if (!diagnostic_begin(&sample->pl_sequence)) {
        return false;
    }
    const uint32_t epoch = read_diag(0x04u);
    const uint32_t flags = read_diag(0x08u);
    const uint32_t ident = diagnostic_word(0);
    const uint32_t schema = diagnostic_word(1);
    const bool an706 = ax04b_build_mode == AX04B_AN706;
    if (an706 && !an706_snapshot_header(epoch, flags, ident, schema)) {
        (void)diagnostic_word(DIAG_WORDS - 1u);
        return false;
    }
    sample->adc_quality = diagnostic_word(2);
    sample->sample_id = diagnostic_word(3);
    const uint32_t tick_lo = diagnostic_word(4);
    sample->tick = ax04b_join_words(tick_lo, diagnostic_word(5));
    if (an706) {
        read_an706(sample);
    } else {
        sample->ia_a = diagnostic_fixed(diagnostic_word(8), 0x1p-24);
        sample->ib_a = diagnostic_fixed(diagnostic_word(9), 0x1p-24);
        sample->ic_a = diagnostic_fixed(diagnostic_word(10), 0x1p-24);
        sample->offset_a_counts = diagnostic_fixed(diagnostic_word(11), 0x1p-16);
        sample->offset_b_counts = diagnostic_fixed(diagnostic_word(12), 0x1p-16);
        sample->adc_calibration_version = diagnostic_word(15);
        const uint32_t encoder_angle_lo = diagnostic_word(32);
        sample->encoder_angle_rad = diagnostic_fixed(diagnostic_word(33), 1.0) +
            (double)encoder_angle_lo * 0x1p-32;
    }
    const uint32_t foc_flags = diagnostic_word(41);
    const uint32_t foc_id = diagnostic_word(42);
    const uint32_t foc_tick_lo = diagnostic_word(43);
    const uint64_t foc_tick = ax04b_join_words(foc_tick_lo, diagnostic_word(44));
    sample->foc_reference_version = diagnostic_word(45);
    sample->id_ref_a = diagnostic_fixed(diagnostic_word(49), 0x1p-24);
    sample->iq_ref_a = diagnostic_fixed(diagnostic_word(50), 0x1p-24);
    const uint32_t theta_lo = diagnostic_word(51);
    const uint32_t theta_hi = diagnostic_word(52);
    sample->electrical_angle_rad = diagnostic_fixed(theta_hi, 1.0) + (double)theta_lo * 0x1p-32;
    const bool dq_extension = an706 || diagnostic_word(77) == AX05A_DQ_IDENT;
    if (dq_extension) {
        sample->dq_extension_id = AX05A_DQ_IDENT;
        sample->id_a = diagnostic_fixed(diagnostic_word(73), 0x1p-20);
        sample->iq_a = diagnostic_fixed(diagnostic_word(74), 0x1p-20);
        sample->ud_v = diagnostic_fixed(diagnostic_word(75), 0x1p-20);
        sample->uq_v = diagnostic_fixed(diagnostic_word(76), 0x1p-20);
    }
#ifdef E4_CONTROL
    bool receipt_matches = false;
    {
        sample->duty_u_q30 = diagnostic_word(57);
        sample->duty_v_q30 = diagnostic_word(58);
        sample->duty_w_q30 = diagnostic_word(59);
        const uint32_t offer = diagnostic_word(63);
        const uint32_t receipt = diagnostic_word(64);
        receipt_matches = offer == sample->sample_id && receipt == offer && !(foc_flags & 0x70u);
    }
#endif
    const uint32_t last_word = diagnostic_word(79u);
#ifdef MBDL4_CONTROL
    sample->ud_raw_v = diagnostic_fixed(diagnostic_word(80u), 0x1p-20);
    sample->uq_raw_v = diagnostic_fixed(diagnostic_word(81u), 0x1p-20);
#endif
    if (an706) {
        sample->an706.active_version[4] = last_word;
#ifdef E4_CONTROL
        /* A snapshot may still contain the preceding configuration. A stale
         * CH5 result must never become a bus reading in this session. */
        Ax05aAn706 *adc = &sample->an706;
        const uint32_t key = irq_lock();
        const bool bus = e4.state != E4_STOP && e4.state != E4_FAULT &&
            drive.config && !e4.bus_pending && e4.bus_version && (drive.expected_enable & 16u) &&
            adc->active_enable == drive.expected_enable && adc->raw_valid &&
            adc->active_version[4] == e4.bus_version && adc->sample_version[4] == e4.bus_version &&
            adc->active_bias_q16[4] == drive.bus_bias && e4.bus_gain_q24 == drive.bus_gain;
        irq_unlock(key);
        if (!history && !bus) adc->valid_mask &= ~16u;
#endif
        if (!history && !an706_sample_fresh(sample)) {
            return false;
        }
    }
    if (!an706 && (epoch != UINT32_C(0x4d430003) || ident != UINT32_C(0x4d435431) ||
        schema != 3u || (flags & 1u) == 0u)) {
        return false;
    }
    sample->groups = AX05A_ADC;
    if (!an706) {
        sample->calibration_done_a = (sample->adc_quality & (1u << 5)) != 0u;
        sample->calibration_done_b = (sample->adc_quality & (1u << 6)) != 0u;
        sample->current_valid = (sample->adc_quality & UINT32_C(0x1ff)) == UINT32_C(0xe7);
        sample->encoder_angle_valid = (sample->adc_quality & (1u << 11)) != 0u;
    }
#ifdef E4_CONTROL
    if (history && sample->sample_id != id) return false; /* expired or not yet published */
#endif
    if (matching_ps_frame(sample, history)) {
        sample->groups |= AX05A_PS;
#ifdef E4_CONTROL
        if (history && !sample->ps.sample_bus_valid) sample->an706.valid_mask &= ~16u;
        if ((history || sample->ps.adopted_revision) &&
            (!sample->ps.p0_valid || sample->ps.p0_version != sample->foc_reference_version))
            return true;  /* Retain the real ADC/PS frame, invalidate unmatched FOC. */
#endif
    }
#ifdef E4_CONTROL
    else if (history) return true; /* Cannot tie FOC/PWM to an adopted P0. */
#endif
    if ((foc_flags & 6u) == 2u && foc_id == sample->sample_id && foc_tick == sample->tick) {
#ifdef E4_CONTROL
        sample->ps.voltage_ref = (foc_flags & (1u << 8)) != 0;
#endif
        sample->groups |= AX05A_FOC_REF;
        sample->an706.foc_vdc_valid = an706;
#ifdef E4_CONTROL
        if (!(sample->an706.valid_mask & 16u)) sample->an706.foc_vdc_valid = false;
#endif
        if (dq_extension && (foc_flags & 1u) != 0u) {
            sample->groups |= AX05A_DQ;
#ifdef E4_CONTROL
            sample->ps.pwm_receipt = receipt_matches;
            if (history && !receipt_matches) sample->groups &= ~AX05A_DQ;
#endif
        }
    }
    return true;
}

bool ax05a_read_sample(Ax05aSample *sample)
{
    return read_snapshot(sample, false, 0);
}

static uint32_t read_pwm(uint32_t offset)
{
    return Xil_In32((UINTPTR)UINT32_C(0x80001000) + offset);
}

bool ax05a_read_diagnostics(Ax05aDiagnostics *diagnostics)
{
    if (diagnostics == NULL) {
        return false;
    }
    *diagnostics = (Ax05aDiagnostics){0};
    if (!diagnostic_begin(&diagnostics->sequence)) {
        return false;
    }
    const uint32_t epoch = ax04b_build_mode == AX04B_AN706 ? read_diag(4u) : 0u;
    const uint32_t flags = ax04b_build_mode == AX04B_AN706 ? read_diag(8u) : 0u;
    for (unsigned i = 0u; i < DIAG_WORDS; ++i) {
        diagnostics->words[i] = diagnostic_word(i);
    }
    if (ax04b_build_mode == AX04B_AN706) {
        if (!an706_snapshot_header(epoch, flags, diagnostics->words[0], diagnostics->words[1])) {
            return false;
        }
        diagnostics->diagnostic_schema = AN706_DIAG_SCHEMA;
        diagnostics->diagnostic_epoch = epoch;
    }
    if (read_pwm(0) == UINT32_C(0x50574d01)) {
        diagnostics->pwm_status = read_pwm(0x04u);
        const uint32_t seq = read_pwm(0x0cu);
        for (unsigned i = 0u; i < 3u; ++i) {
            diagnostics->pwm_compare[i] = read_pwm(0x30u + i * 4u);
        }
        diagnostics->pwm_adopted_sequence = seq;
        diagnostics->pwm_receipt_coherent = (diagnostics->pwm_status & 8u) != 0u &&
            seq == read_pwm(0x0cu) && diagnostics->pwm_status == read_pwm(0x04u);
        diagnostics->pwm_period = read_pwm(0x40u);
        diagnostics->pwm_deadtime = read_pwm(0x44u);
        diagnostics->pwm_use_permission = read_pwm(0x24u);
    }
    const uint32_t cpsr = irq_lock();
    diagnostics->status = read_rt(AX04B_STATUS);
    diagnostics->irq_frames = counters.frames;
    diagnostics->exact_ack_count = online_ack_count;
    diagnostics->overruns = previous_overrun;
    diagnostics->commits = counters.accepted;
    diagnostics->rejects = counters.rejected;
    diagnostics->stop_reason = (uint32_t)safety.reason;
#ifdef MBDL4_CONTROL
    if (!MC_TRIP_READY) diagnostics->stop_reason = AX04B_STOP_UNSET;
    else if (trip_latch) diagnostics->stop_reason = trip_latch;
#endif
    diagnostics->rt_sample_id = latest.sample_id;
    diagnostics->rt_quality = latest.quality;
    diagnostics->rt_fault = latest.fault;
    diagnostics->rt_drive_flags = latest.flags;
    diagnostics->rt_tick = latest.feedback_tick;
    diagnostics->rt_ctrl_enable = read_rt(AX04B_IO_CONTROL);
    irq_unlock(cpsr);
    return true;
}

#ifndef E4_CONTROL
static bool an706_idle(void)
{
    const uint32_t status = read_rt(AX04B_STATUS);
    return !safety.armed && !safety.stop_pending &&
        command_slots[active_command].online_mode == AX05A_IDLE &&
        (status & (AX04B_ARMED | AX04B_INHIBIT_LATCHED)) == AX04B_INHIBIT_LATCHED;
}
#endif

uint64_t ax05a_an706_receipt_tick(void)
{
    const uint32_t cpsr = irq_lock();
    const uint64_t tick = last_feedback.tick;
    irq_unlock(cpsr);
    return tick;
}

bool ax05a_an706_configure(uint32_t version, uint32_t enable,
    const int32_t bias[AN706_LANES], const int32_t gain[AN706_LANES])
{
    if (ax04b_build_mode != AX04B_AN706 || version == 0u || enable > 31u || !bias || !gain) {
        return false;
    }
    for (unsigned i = 0; i < AN706_LANES; ++i) {
        if ((enable & (1u << i)) != 0u && (gain[i] == 0 || (i == 4u && gain[i] < 0))) {
            return false;
        }
    }
#ifdef E4_CONTROL
    const uint32_t lock = irq_lock();
    if (!e4_accept_config(version, enable, gain)) {
        irq_unlock(lock);
        return false;
    }
#else
    if (!an706_idle()) {
        return false;
    }
#endif
    for (unsigned i = 0; i < AN706_LANES; ++i) {
        write_diag(0x100u + 4u * i, (uint32_t)bias[i]);
        write_diag(0x114u + 4u * i, (uint32_t)gain[i]);
    }
    write_diag(0x128u, enable);
    write_diag(0x12cu, version);
    barrier();
    write_diag(0x130u, 1u);
    completion_barrier();
#ifdef E4_CONTROL
    irq_unlock(lock);
#endif
    return true;
}

bool ax05a_an706_calibration(uint32_t operation, uint32_t version)
{
    if (ax04b_build_mode != AX04B_AN706 ||
        (operation != 2u && operation != 4u && operation != 8u)) {
        return false;
    }
#ifdef E4_CONTROL
    return e4_calibration(operation, version);
#else
    if (operation == 2u) {
        if (version == 0u || !an706_idle()) {
            return false;
        }
        write_diag(0x12cu, version);
        barrier();
    }
    write_diag(0x130u, operation);
    completion_barrier();
    return true;
#endif
}

#ifdef E4_CONTROL
bool ax05a_trace_start(uint32_t groups)
{
    return e4_start_capture(groups, 0);
}

bool e4_start_capture(uint32_t groups, uint32_t saved)
#else
bool ax05a_trace_start(uint32_t groups)
#endif
{
    if (online_trace.active || !ax05a_trace_mask_valid(groups)) {
        return false;
    }
    uint32_t capture_id = online_trace.capture_id + 1u;
    if (!capture_id) ++capture_id;
    const uint32_t cpsr = irq_lock();
    if (trace_on
#ifdef E4_CONTROL
        || (online_trace.count && saved != online_trace.capture_id)
        || ((groups == E4_ALIGN_TRACE || groups == E4_UNLOAD_TRACE) && (e4.wait ||
            (groups == E4_ALIGN_TRACE ?
                (e4.state != E4_DRIVE_ENABLED && e4.state != E4_RUN &&
                 e4.state != E4_READY && e4.state != E4_RELAY_ON) :
                (e4.state != E4_ALIGNMENT && e4.state != E4_RUN && e4.state != E4_DRIVE_ENABLED))))
#endif
#ifdef AX04B_TIMING
        || timing.detailed
#endif
    ) {
        irq_unlock(cpsr);
        return false;
    }
    trace_count = 0u;
#ifdef E4_CONTROL
    window_end = 0;
    trigger.triggered = false;
    trigger.ended = false;
    trigger.update = groups == E4_ALIGN_TRACE && e4.state == E4_RUN;
    trigger.unload = groups == E4_UNLOAD_TRACE;
    trigger.revision = drive.adopted_revision;
    trigger.waiting = groups == E4_ALIGN_TRACE || trigger.unload;
#endif
    irq_unlock(cpsr);
    online_trace = (Ax05aTraceInfo){
#ifdef E4_CONTROL
        .update_trigger = trigger.update, .unload_trigger = trigger.unload,
#endif
        .schema = AX05A_SCHEMA, .application_id = ax04b_application_id,
        .pl_interface_id = AX04B_INTERFACE_ID, .hardware_profile = ax04b_build_mode,
        .pl_ticks_hz = 50000000u, .channel_mask = groups, .capture_id = capture_id, .active = true
    };
    return true;
}

#ifdef AX04B_TIMING
bool motor_control_timing_start(uint32_t delay_ms, uint32_t duration_ms, bool detailed)
{
    const uint32_t cpsr = irq_lock();
    if (timing.active || (detailed && online_trace.active)) {
        irq_unlock(cpsr);
        return false;
    }
    if (detailed) {
        online_trace.count = 0u;
        online_trace.schema = 0u;
    }
    trace_count = 0u;
    ax04b_timing_start(&timing, delay_ms, duration_ms, detailed);
    irq_unlock(cpsr);
    return true;
}

void motor_control_timing_freeze(void)
{
    const uint32_t cpsr = irq_lock();
    ax04b_timing_freeze(&timing);
    irq_unlock(cpsr);
}

bool motor_control_timing_info(uint32_t *capture_id, uint32_t *count)
{
    const uint32_t cpsr = irq_lock();
    *capture_id = timing.capture_id;
    *count = trace_count;
    const bool active = timing.active;
    irq_unlock(cpsr);
    return active;
}

const TimingWindow *motor_control_timing_summary(void)
{
    return timing.active || timing.duration_ms == 0u ? NULL : &timing;
}

const TimingFrame *motor_control_timing_read(uint32_t capture_id, uint32_t index)
{
    return !timing.active && timing.detailed && capture_id == timing.capture_id &&
        index < trace_count ? &trace_storage.timing[index] : NULL;
}

uint32_t motor_control_timing_clock(uint32_t *divisor)
{
    *divisor = pmu_divisor();
    return XPAR_CPU_CORE_CLOCK_FREQ_HZ;
}
#endif

#ifdef E4_CONTROL
/* Cooperative consumer for P2509 history. One slot per pass, with mailbox
 * service between passes. A failed read never holds an IRQ or delays STOP. */
static Ax05aSample first_frame;
static bool first_valid, first_expired;

static bool published(uint32_t id, uint32_t now)
{
    return id == now ? read_rt(AX04B_PHASE) >= 2510u : now - id < UINT32_C(0x80000000);
}

void e4_fault_poll(void)
{
    /* Unlatched is the common path. No interrupt masking or diagnostic IO. */
    if (!e4.first_reason) {
        first_valid = first_expired = false;
        return;
    }
    const uint32_t id = e4.first_sample;
    if ((first_valid || first_expired) && first_frame.sample_id == id) return;
    const uint32_t now = last_feedback.id;
    if (!published(id, now)) return;
    const bool expired = now - id >= PS_HISTORY * AX04B_ID_STEP;
    first_expired = expired;
    if (expired) first_frame.sample_id = id; /* never retry after ID wrap */
    first_valid = !expired && read_snapshot(&first_frame, true, id);
    /* Do not reintroduce a retained latch rejected at the stop boundary. */
    if (drive.first_pl_reason && read_rt(E4_TRIP_REASON) == drive.first_pl_reason &&
        read_rt(E4_TRIP_ID) == id) {
        if (!first_valid) {
            /* A long foreground stall can lose the P2509 slot. Only the
             * separate PL trip registers survive. No timestamp substitution. */
            first_frame = (Ax05aSample){.schema = AX05A_SCHEMA, .sample_id = id,
                .tick = UINT64_MAX, .groups = AX05A_ADC, .an706 = {.present = true}};
            first_valid = true;
        }
        /* These words persist across the urgent PL inhibit. Do not substitute
         * the next conversion or put a current through another gain. */
        const uint32_t valid = read_rt(E4_TRIP_PHASE);
        Ax05aAn706 *adc = &first_frame.an706;
        if ((valid & 0x700u) == 0x700u) {
            first_frame.ia_a = diagnostic_fixed(read_rt(E4_TRIP_IA), 0x1p-24);
            first_frame.ib_a = diagnostic_fixed(read_rt(E4_TRIP_IB), 0x1p-24);
            first_frame.ic_a = diagnostic_fixed(read_rt(E4_TRIP_IC), 0x1p-24);
            first_frame.current_valid = true;
            adc->current_sum_a = first_frame.ia_a + first_frame.ib_a + first_frame.ic_a;
            adc->valid_mask |= 7u | 32u;
        }
        if (valid & 0x800u) {
            adc->vdc_v = read_rt(E4_TRIP_UDC) * 0x1p-24;
            adc->valid_mask |= 16u;
        }
        if (valid & 0x1000u) {
            for (unsigned i = 0; i < AN706_LANES; i += 2u) {
                uint32_t pair = read_rt(E4_TRIP_AB_RAW + 2u*i);
                adc->raw[i] = (int16_t)pair;
                if (i+1u < AN706_LANES) adc->raw[i+1u] = (int16_t)(pair >> 16);
            }
            adc->raw_valid = true;
        }
    }
}

bool e4_fault_read(uint32_t id, Ax05aSample *sample)
{
    if (!sample || !first_valid || first_frame.sample_id != id ||
        !e4.first_reason || e4.first_sample != id) return false;
    *sample = first_frame;
    return true;
}

static void freeze_window(void)
{
    trigger.waiting = false;
    online_trace.active = false;
    online_trace.ended_early = !online_trace.full &&
        online_trace.count + online_trace.missed < AX05A_TRACE_CAPACITY;
}

static bool next_window_sample(Ax05aSample *sample)
{
    Ax05aTraceInfo *t = &online_trace;
    const uint32_t key = irq_lock();
    const uint32_t state = e4.state, now = last_feedback.id;
    const bool ended = trigger.ended;
    const uint32_t end = trigger.end_id;
    if (!t->triggered && trigger.triggered) {
        t->triggered = true;
        t->trigger_id = trigger.id;
        t->trigger_tick = trigger.tick;
        t->trigger_revision = trigger.revision;
    }
    irq_unlock(key);
    if (!t->triggered) {
        if (ended || (t->update_trigger && state != E4_RUN)) freeze_window();
        return false;
    }
    if (ended && !window_end) {
        /* Resolve the last included sample with unsigned wrap. No trailing
         * zeros, and the unobserved tail after STOP is not a loss count. */
        const uint32_t delta = end - t->trigger_id;
        window_end = delta >= (AX05A_TRACE_CAPACITY - 1u) * AX04B_ID_STEP ?
            AX05A_TRACE_CAPACITY : 1u + delta / AX04B_ID_STEP;
    }
    const uint32_t n = t->count + t->missed;
    if (window_end && n >= window_end) {
        freeze_window();
        return false;
    }
    const uint32_t id = t->trigger_id + n * AX04B_ID_STEP;
    if (!published(id, now)) return false;
    if (!(e4_fault_read(id, sample) || read_snapshot(sample, true, id)) ||
        sample->tick != t->trigger_tick + (uint64_t)n * AX04B_TICK_STEP) {
        if (id == now) return false; /* possible rollover during BEGIN */
        t->discontinuous = true;
        ++t->missed;
        if (n+1u == AX05A_TRACE_CAPACITY || n+1u == window_end) freeze_window();
        return false;
    }
    if (!(sample->groups & AX05A_PS)) ++t->control_missing;
    return true;
}

bool e4_trace_active(void)
{
    return online_trace.active && (online_trace.channel_mask == E4_ALIGN_TRACE ||
        online_trace.channel_mask == E4_UNLOAD_TRACE);
}
#endif

bool ax05a_trace_poll(void)
{
    if (!online_trace.active) return false;
#ifdef E4_CONTROL
    const bool fast = e4_trace_active();
    Ax05aSample sample;
    if (fast) {
        if (!next_window_sample(&sample)) return false;
    } else
#else
    const bool fast = false;
    Ax05aSample sample;
#endif
    if (!read_snapshot(&sample, false, 0)) return false;
    if (online_trace.count == 0u) {
        online_trace.first_groups = sample.groups;
        online_trace.first_mode = sample.ps.mode;
        online_trace.first_command_revision = sample.ps.command_revision;
        online_trace.first_foc_reference_version = sample.foc_reference_version;
        online_trace.first_id_ref_a = sample.id_ref_a;
        online_trace.first_iq_ref_a = sample.iq_ref_a;
        online_trace.first_offset_a_counts = sample.offset_a_counts;
        online_trace.first_offset_b_counts = sample.offset_b_counts;
    }
    if (!fast && online_trace.count != 0u) {
        const Ax05aSample *previous = &online_records[online_trace.count - 1u];
        const uint64_t delta = sample.tick - previous->tick;
        if (delta == 0u && sample.sample_id == previous->sample_id &&
            sample.pl_sequence == previous->pl_sequence &&
            sample.dq_extension_id == previous->dq_extension_id) {
            ++online_trace.duplicates;
            return false;
        }
        const uint64_t frames = delta / AX04B_TICK_STEP;
        if (sample.dq_extension_id != previous->dq_extension_id ||
            delta % AX04B_TICK_STEP != 0u || frames == 0u ||
            frames > UINT32_MAX || sample.sample_id - previous->sample_id !=
                (uint32_t)frames * AX04B_ID_STEP ||
            sample.pl_sequence - previous->pl_sequence != (uint32_t)frames) {
            online_trace.discontinuous = true;
            online_trace.active = false;
            return false;
        }
        const uint64_t missed = (uint64_t)online_trace.missed + frames - 1u;
        online_trace.missed = missed > UINT32_MAX ? UINT32_MAX : (uint32_t)missed;
    }
    sample.groups &= online_trace.channel_mask;
    if (sample.an706.present && (sample.groups & AX05A_ADC) == 0u) {
        sample.an706.valid_mask = 0u;
        sample.an706.raw_valid = false;
    }
    if (sample.an706.present && (sample.groups & AX05A_PS) == 0u) {
        sample.ps.qep_feedback_qualified = false;
        sample.ps.position_valid = false;
        sample.ps.speed_valid = false;
    }
    if ((sample.groups & AX05A_FOC_REF) == 0u) {
        sample.an706.foc_vdc_valid = false;
    }
    online_trace.dq_extension_id = sample.dq_extension_id;
    online_records[online_trace.count++] = sample;
#ifdef E4_CONTROL
    if (fast && (online_trace.count + online_trace.missed == AX05A_TRACE_CAPACITY ||
                 online_trace.count + online_trace.missed == window_end)) {
        online_trace.full = online_trace.count == AX05A_TRACE_CAPACITY;
        freeze_window();
    } else
#endif
    if (online_trace.count == AX05A_TRACE_CAPACITY) {
        online_trace.full = true;
        online_trace.active = false;
    }
    return true;
}

void ax05a_trace_stop(void)
{
#ifdef E4_CONTROL
    if (e4_trace_active()) freeze_window();
#endif
    online_trace.active = false;
}

Ax05aTraceInfo ax05a_trace_info(void)
{
    return online_trace;
}

bool ax05a_trace_read(uint32_t capture_id, uint32_t index, Ax05aSample *sample)
{
    if (sample == NULL || online_trace.active || capture_id != online_trace.capture_id ||
        index >= online_trace.count) {
        return false;
    }
#ifdef E4_CONTROL
    /* Check again on R5. A cached A53 READY snapshot cannot grant access. */
    if (safety.armed && !e4_ready_read(&e4, mbdl4_status())) return false;
#endif
    *sample = online_records[index];
    return true;
}

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
static void print_sample(const Ax05aSample *sample)
{
    printf("AX05A id=%" PRIu32 " tick=%" PRIu64 " groups=%x"
        " mode=%" PRIu32 " revision=%" PRIu32 " move=%" PRIu32 ":%" PRIu32
        " pos=%.6f/%.6f speed=%.6f/%.6f pos_valid=%u speed_valid=%u"
        " align=%" PRIu32 " fault=%08" PRIx32 " commit=%" PRIu32 ":%" PRIu32
        ":%" PRIu32 " p0=%" PRIu32 ":%" PRIu32 ":%u"
        " abc=%.6f,%.6f,%.6f current_valid=%u dq_ref=%.6f,%.6f theta=%.6f"
        " offset=%.4f,%.4f cal=%u,%u enc_theta=%.6f:%u"
        " dq=%.6f,%.6f uv=%.6f,%.6f\r\n",
        sample->sample_id, sample->tick, (unsigned)sample->groups,
        sample->ps.mode, sample->ps.command_revision,
        sample->ps.host_receipt_revision, sample->ps.host_status,
        sample->ps.position_mm, sample->ps.position_ref_mm, sample->ps.speed_mm_s,
        sample->ps.speed_ref_mm_s, (unsigned)sample->ps.position_valid,
        (unsigned)sample->ps.speed_valid, sample->ps.alignment_state, sample->ps.fault,
        sample->ps.commit_version, sample->ps.commit_target, sample->ps.commit_result,
        sample->ps.p0_version, sample->ps.p0_target, (unsigned)sample->ps.p0_valid,
        sample->ia_a, sample->ib_a, sample->ic_a, (unsigned)sample->current_valid,
        sample->id_ref_a, sample->iq_ref_a, sample->electrical_angle_rad,
        sample->offset_a_counts, sample->offset_b_counts,
        (unsigned)sample->calibration_done_a, (unsigned)sample->calibration_done_b,
        sample->encoder_angle_rad, (unsigned)sample->encoder_angle_valid,
        sample->id_a, sample->iq_a, sample->ud_v, sample->uq_v);
}

#endif

#ifndef E2_DUAL
#include "ax05a_parse.h"
#endif

Ax05aReply motor_control_submit(Ax05aRequest request)
{
    static uint32_t transport_request_id;
    const uint32_t distance = last_request_id - transport_request_id;
    if (distance != 0u && distance < UINT32_C(0x80000000)) {
        transport_request_id = last_request_id;
    }
    request.request_id = ++transport_request_id;
    return ax05a_submit(&request);
}

#if !defined(MOTOR_CONTROL_ETHERNET) && !defined(RO_CONTROL)
static void online_uart_command(void)
{
    char input[192];
    if (fgets(input, sizeof(input), stdin) == NULL) {
        return;
    }
    if (strchr(input, '\n') == NULL) {
        int byte;
        do {
            byte = getchar();
        } while (byte != '\n' && byte != EOF);
        xil_printf("AX05A command line too long\r\n");
        return;
    }
    Ax05aRequest request;
    if (!motor_control_parse_request(input, &request)) {
        xil_printf("AX05A expected o <action> <mode> <selected_rev> <x> <v> <id> <iq> <fine>\r\n");
        return;
    }
    const Ax05aReply reply = motor_control_submit(request);
    const Ax05aControlStatus status = ax05a_control_status();
    printf("AX05A request=%" PRIu32 " decision=%u revision=%" PRIu32
        " selected=%" PRIu32 " confirmed=%" PRIu32 " valid=%u dispatched=%" PRIu32
        " armed=%u clear_confirmed=%u\r\n", reply.request_id, (unsigned)reply.decision,
        reply.accepted_revision, status.selected_revision, status.confirmed_revision,
        (unsigned)status.selection_confirmed, status.dispatched_revision,
        (unsigned)status.armed, (unsigned)status.clear_confirmed);
}

static void online_trace_dump(void)
{
    ax05a_trace_stop();
    const Ax05aTraceInfo info = ax05a_trace_info();
    printf("AX05A trace=%" PRIu32 " schema=%" PRIu32 " app=%08" PRIx32
        " pl=%08" PRIx32 " dq_schema=%08" PRIx32 " profile=%" PRIu32 " tick_hz=%" PRIu32
        " mask=%" PRIx32 " frames=%" PRIu32 " missed=%" PRIu32
        " duplicate=%" PRIu32 " full=%u discontinuous=%u\r\n",
        info.capture_id, info.schema, info.application_id, info.pl_interface_id,
        info.dq_extension_id, info.hardware_profile, info.pl_ticks_hz, info.channel_mask, info.count,
        info.missed, info.duplicates, (unsigned)info.full, (unsigned)info.discontinuous);
    for (uint32_t i = 0; i < info.count; ++i) {
        Ax05aSample sample;
        if (ax05a_trace_read(info.capture_id, i, &sample)) {
            print_sample(&sample);
        }
    }
}
#endif
#endif

#ifdef RO_CONTROL
#include "link_ro.h"
#include "xil_mpu.h"

uint32_t ro_irq_frame(void)
{
    return *(volatile const uint32_t *)&counters.frames;
}
#endif

int main(void)
{
    Xil_ExceptionDisableMask(XIL_EXCEPTION_IRQ);
#ifdef RO_CONTROL
    if (Xil_SetMPURegion(RO_BASE, 0x200000, NORM_SHARED_NCACHE | PRIV_RW_USER_RW) != XST_SUCCESS)
        return 3;
#endif
    Xil_ICacheEnable();
    Xil_DCacheEnable();
    /* PL reset independently inhibits output. Avoid writes to an address
     * mapped to a different bitstream until the read-only identity matches. */
    if (read_rt(AX04B_IDENT) != AX04B_INTERFACE_ID ||
#ifdef MBDL4_CONTROL
        read_rt(0x60u) != MC_PL_HASH || read_rt(0x64u) != MC_IQ_Q24 ||
        read_rt(0x68u) != MC_ID_Q24 ||
#ifdef E4_CONTROL
        read_rt(E4_TRIP_Q24) != MC_TRIP_Q24 || read_rt(E4_BUS_GAIN) != MC_U_Q24 ||
#endif
#endif
        read_rt(AX04B_MODE) != ax04b_build_mode ||
        read_rt(AX04B_SCALE) != AX04B_NM_PER_COUNT) {
        xil_printf("AX04B IDENTITY MISMATCH: no IRQ or command writes\r\n");
        return 1;
    }
    stop_pl();
    const uint32_t status = read_rt(AX04B_STATUS);
    if ((status & AX04B_ACCEPTED_SEEN) != 0u) {
        transport_version = read_rt(AX04B_ACCEPTED_VERSION);
    }
    if ((status & AX04B_PENDING) != 0u) {
        write_rt(AX04B_ACK, read_rt(AX04B_PENDING_SEQ));
        completion_barrier();
    }
    previous_overrun = read_rt(AX04B_OVERRUN_COUNT);
    publish_command(&(Ax04bCommand){
        .frame = {[AX04B_CMD_PI_RESET] = 1.0},
        .oe_disable = true
    });
    ax04b_model_initialize();
    if (!setup_interrupt()) {
        stop_pl();
        xil_printf("AX04B GIC setup failed, stopped\r\n");
        return 2;
    }
#ifdef RO_CONTROL
    ro_publish();
#elif defined(MOTOR_CONTROL_ETHERNET)
    if (motor_control_net_start() && gem_device != NULL) {
        XScuGic_Enable(&interrupt_controller, GEM_IRQ);
    } else {
        xil_printf("GEM3 unavailable\r\n");
    }
    startup_uart = false;
    for (;;) {
        motor_control_net_poll();
    }
#else
    printf("AX04B WAIT app=%08" PRIx32 " mode=%" PRIu32 " base=%08" PRIx32
        " GIC_INTID=%" PRIu32 " feedback_nm_per_count=%u PMU_divider=%" PRIu32 "\r\n",
        ax04b_application_id, ax04b_build_mode, ax04b_mmio_base, ax04b_fabric_irq,
        AX04B_NM_PER_COUNT, pmu_divisor());
#ifdef AX05A_ONLINE
    xil_printf("o=AX05A command s=status g=REAL gains x=stop d=diagnostics n=sample "
        "L=trace start K=trace poll P=trace freeze/download l/p=IRQ trace\r\n");
#else
    xil_printf("c=calibrate g=REAL gains r=clear a=SELFTEST arm j=q-test i=align "
        "z=alignment-reset f=SELFTEST driver-reset x=stop s=status l=capture p=CSV d=PL snapshot\r\n");
#endif
    for (;;) {
        const char command = inbyte();
        switch (command) {
        case 'g': read_real_gains(); break;
#ifdef AX05A_ONLINE
        case 'o': online_uart_command(); break;
        case 'n': {
            Ax05aSample sample;
            if (ax05a_read_sample(&sample)) {
                print_sample(&sample);
            } else {
                xil_printf("AX05A no diagnostic snapshot yet\r\n");
            }
            break;
        }
        case 'L':
            if (ax05a_trace_start(AX05A_ALL)) {
                xil_printf("AX05A trace enabled, use K to sample\r\n");
            }
            break;
        case 'K': (void)ax05a_trace_poll(); break;
        case 'P': online_trace_dump(); break;
#else
        case 'c': configure_zero_current(); break;
        case 'r': clear_request(); break;
        case 'a': arm_test(); break;
        case 'j':
        case 'i':
        case 'z':
        case 'f': test_command(command); break;
#endif
        case 'x': disarm(); xil_printf("AX04B STOPPED\r\n"); break;
        case 's': status_report(); break;
        case 'l': trace_start(); break;
        case 'p': trace_dump(); break;
        case 'd': diagnostics_dump(); break;
        default: break;
        }
    }
#endif
}
