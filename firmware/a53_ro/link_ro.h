#pragma once
#include "ax05a_online.h"
#include <string.h>

#define RO_BASE 0x20000000U
#ifdef E2_DUAL
#ifdef E3_PROFILE
#include "ax04b_registers.h"
#define RO_ABI (0x45330010u + E3_PROFILE)
#if E3_PROFILE == 3
#define RO_BUILD "mbdl4-e3-control-1"
#define E3_ACTION "one-of-three"
#elif E3_PROFILE == 2
#define RO_BUILD "mbdl4-e3-encon-1"
#define E3_ACTION "e3-encon"
#else
#define RO_BUILD "mbdl4-e3-relcon-1"
#define E3_ACTION "e3-relcon"
#endif
enum { E3_OPEN = 32, E3_ONCE };
enum { E3_REL = 1, E3_EN = 2, E3_RESET = 4 };
enum {
    E3_ACCEPT, E3_SESSION, E3_STALE, E3_NOT_IDLE, E3_BUFFER, E3_INVALID,
    E3_ERRI, E3_ERRU, E3_BOTH, E3_AGGREGATE, E3_UNQUALIFIED, E3_SPENT, E3_VETO
};
_Static_assert(MC_TRIP_READY == 0, "Use the unchanged E2 release parameters");
#elif defined(E4_CONTROL)
#define RO_ABI 0x4534000aU
#define RO_BUILD "mbdl4-e4-unified-4"
#define E4_STRINGIFY_INNER(x) #x
#define E4_STRINGIFY(x) E4_STRINGIFY_INNER(x)
#define E4_COMMIT E4_STRINGIFY(E4_SOURCE_GIT)
_Static_assert(sizeof(E4_COMMIT) == 41, "Missing E4 source revision");
extern const char *r5_build_error;
#else
#define RO_ABI 0x45320001U
#define RO_BUILD "mbdl4-e2-1"
#endif
enum {
    E2_NONE, E2_COMMAND, E2_HEARTBEAT, E2_QEP, E2_CONFIG, E2_CAL,
    E2_TRACE_START, E2_TRACE_STOP, E2_TRACE_READ, E4_FAULT_READ
};

/* Never exchange pointers or target-dependent enum representations. */
typedef struct {
    uint32_t op, serial, pc, frame;
    uint32_t arg, value, revision;
    union {
        struct { int32_t bias[AN706_LANES], gain[AN706_LANES]; };
#ifdef E3_PROFILE
        struct { uint32_t boot, peer, stop, sample, lo, hi; } ticket;
#endif
    };
    double position, speed, id, iq, phase;
#ifdef E4_CONTROL
    E4Plan plan;
#endif
} Call;

typedef struct {
    uint32_t serial, pc, ok, firmware_id, decision, revision;
    uint64_t tick;
    Ax05aTraceInfo capture;
    Ax05aSample record;
} Result;
#else
#define RO_ABI 0x524f0001U
#define RO_BUILD "mbdl4-ro-1"
#endif

/* Paired little-endian GCC images only. Pin layout in both targets. */
typedef struct {
    uint32_t abi, boot, peer, stop;
#ifdef E2_DUAL
    Call call;
#endif
} Request;

typedef struct {
    uint32_t abi, boot, peer, ack;
    uint32_t app, pl, profile, hash, position, drive;
    char params[65];
    Ax05aControlStatus status;
    Ax05aSample sample;
    Ax05aDiagnostics diag;
    uint32_t ready;
#ifdef E2_DUAL
    Result result;
#ifdef E4_CONTROL
    E4Status e4;
    char r5_commit[41];
    E4Loops loops;
#endif
#endif
} Snapshot;

#ifdef E2_DUAL
static inline bool heartbeat_required(const Snapshot *s)
{
#ifdef E4_CONTROL
    if ((s->e4.flags & E4_CH5_MODE) && s->e4.target == 1u) return true;
#endif
    return s->status.armed;
}
#endif

typedef struct {
    _Alignas(64) uint32_t tx;
    Request request;
    _Alignas(64) uint32_t rx;
    Snapshot snapshot;
} Mailbox;

#include <stddef.h>
#ifdef E2_DUAL
_Static_assert(offsetof(Call, position) == 72 && offsetof(Mailbox, rx) == 192 &&
    offsetof(Snapshot, sample) == 128, "dual ABI mismatch");
#ifdef E4_CONTROL
_Static_assert(sizeof(E4Plan) == 56 && sizeof(Call) == 168 && sizeof(Request) == 184 &&
    offsetof(Ax05aPsFrame, sample_bus_valid) == 76 && offsetof(Ax05aPsFrame, position_mm) == 80 &&
    offsetof(Snapshot, diag) == 752 && offsetof(Snapshot, result) == 1200 &&
    offsetof(Result, record) == 160 && offsetof(Snapshot, e4) == 1984 && sizeof(E4Probe) == 128 && sizeof(E4Status) == 720 &&
    offsetof(Snapshot, r5_commit) == 2704 && offsetof(Snapshot, loops) == 2752 &&
    offsetof(E4Loops, pending) == 264 && sizeof(E4Loops) == 272 && sizeof(Snapshot) == 3024 && sizeof(Mailbox) == 3264, "E4 ABI mismatch");
#else
_Static_assert(sizeof(Call) == 112 && sizeof(Request) == 128 &&
    offsetof(Snapshot, diag) == 640 && offsetof(Snapshot, result) == 1088 &&
    offsetof(Result, record) == 136 && sizeof(Snapshot) == 1736 && sizeof(Mailbox) == 1984, "E2 ABI mismatch");
#endif
bool e2_ordered(uint32_t id);
bool e2_exchange(Snapshot *s, Call call);
#else
_Static_assert(sizeof(Snapshot) == 1088 && offsetof(Snapshot, sample) == 128 &&
    offsetof(Snapshot, diag) == 640 && sizeof(Mailbox) == 1216, "RO ABI mismatch");
#endif

#define BOX ((volatile Mailbox *)(uintptr_t)RO_BASE)
#if defined(__arm__) || defined(__aarch64__)
#define fence_ro() __asm__ volatile("dmb sy" ::: "memory")
#else
#define fence_ro() __atomic_thread_fence(__ATOMIC_SEQ_CST)
#endif

/* Single writer per sequence. Never spin on a paused or reset peer. */
#define CHANNEL(type, seq, field) \
static inline void put_##field(volatile Mailbox *b, const type *v) { \
    uint32_t n = b->seq | 1U; \
    b->seq = n; fence_ro(); b->field = *v; fence_ro(); b->seq = n + 1U; \
} \
static inline bool get_##field(volatile Mailbox *b, type *v) { \
    uint32_t n = b->seq; fence_ro(); *v = b->field; fence_ro(); \
    return !(n & 1U) && n == b->seq && v->abi == RO_ABI && v->boot; \
}
CHANNEL(Request, tx, request)
CHANNEL(Snapshot, rx, snapshot)

static inline uint32_t advance(uint32_t n)
{
    return n == UINT32_MAX ? 1 : n + 1;
}

typedef struct {
    uint32_t frame, sample, since;
    bool seen, valid;
} Progress;

static inline bool progressing(Progress *p, const Snapshot *s, uint32_t now)
{
    uint32_t frame = s->diag.irq_frames;
    uint32_t sample = s->sample.sample_id;
    if (!p->seen || now - p->since >= 350U) {
        *p = (Progress){frame, sample, now, true, false};
    } else if (frame != p->frame && sample != p->sample) {
        bool forward = frame - p->frame < 0x80000000U && sample - p->sample < 0x80000000U;
        *p = (Progress){frame, sample, now, true, forward};
    }
    return p->valid;
}

static inline bool confirmed(const Request *r, const Snapshot *s)
{
    return s->boot == r->peer && s->peer == r->boot && r->stop && s->ack == r->stop &&
           !s->status.armed && !(s->drive & 31U);
}

bool ro_read(Snapshot *s, bool version);
#ifndef E2_DUAL
bool ro_stop(Snapshot *s);
#endif
void ro_publish(void);
