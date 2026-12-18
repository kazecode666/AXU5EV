#pragma once
#include "ax05a_online.h"
#include <string.h>

#define RO_BASE 0x20000000U
#define RO_ABI 0x524f0001U
#define RO_BUILD "mbdl4-ro-1"

/* Paired little-endian GCC images only. Pin layout in both targets. */
typedef struct {
    uint32_t abi, boot, peer, stop;
} Request;

typedef struct {
    uint32_t abi, boot, peer, ack;
    uint32_t app, pl, profile, hash, position, drive;
    char params[65];
    Ax05aControlStatus status;
    Ax05aSample sample;
    Ax05aDiagnostics diag;
    uint32_t ready;
} Snapshot;

typedef struct {
    _Alignas(64) uint32_t tx;
    Request request;
    _Alignas(64) uint32_t rx;
    Snapshot snapshot;
} Mailbox;

#include <stddef.h>
_Static_assert(sizeof(Snapshot) == 1088 && offsetof(Snapshot, sample) == 128 &&
    offsetof(Snapshot, diag) == 640 && sizeof(Mailbox) == 1216, "RO ABI mismatch");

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
bool ro_stop(Snapshot *s);
void ro_publish(void);
