static Request request;
static Progress progress;
static bool negotiated;
#ifdef E4_CONTROL
const char *r5_build_error;
/* app4 through app15 share the seqlock and header, but have shorter snapshots. Only
 * diagnose a live old publisher, never negotiate or parse its payload.
 * A lone old header can survive reset until R5F starts. */
static uint32_t old_boot, old_rx;
static bool prior_e4_publisher(volatile Mailbox *box)
{
    const uint32_t seq = box->rx;
    fence_ro();
    const uint32_t abi = box->snapshot.abi, boot = box->snapshot.boot;
    fence_ro();
    if ((seq & 1u) || seq != box->rx || !boot || (abi != 0x45340003U && abi != 0x45340004U && abi != 0x45340005U && abi != 0x45340006U))
        return false;
    if (boot == old_boot && seq != old_rx) r5_build_error = "R5_ABI_MISMATCH";
    old_boot = boot;
    old_rx = seq;
    return true;
}

static bool compatible_build(const Snapshot *s)
{
    if (!s->r5_commit[0]) r5_build_error = "R5_COMMIT_MISSING";
    else if (memcmp(s->r5_commit, E4_COMMIT, sizeof(s->r5_commit)))
        r5_build_error = "R5_COMMIT_MISMATCH";
    else return true;
    return false;
}
#endif
#ifdef E2_DUAL
static uint32_t last_pc;
static bool owns_drive;

bool e2_ordered(uint32_t id)
{
    if (last_pc && (id == last_pc || id - last_pc >= 0x80000000U)) return false;
    last_pc = id;
    return true;
}
#endif

bool ro_read(Snapshot *s, bool version)
{
#ifdef E4_CONTROL
    r5_build_error = NULL;
#endif
    if (!version && !negotiated) return false;
    for (unsigned i = 0; i < 8; ++i) {
#ifdef E4_CONTROL
        if (version && prior_e4_publisher(BOX)) break;
#endif
        if (!get_snapshot(BOX, s)) continue;
#ifdef E4_CONTROL
        old_boot = 0;
#endif
        if (s->boot != request.peer) {
            request.peer = s->boot;
            request.stop = 0;
#ifdef E2_DUAL
            owns_drive = false;
            request.call = (Call){0};
#endif
            put_request(BOX, &request);
            break;
        }
#ifdef E4_CONTROL
        if (!compatible_build(s)) break;
#endif
        if (s->peer != request.boot || !s->ready) break;
#ifdef E4_CONTROL
        if (!heartbeat_required(s)) owns_drive = false;
        if (heartbeat_required(s) && !owns_drive) break;
#endif
#ifdef E2_DUAL
        if (s->ack != request.stop) break;
#endif
        negotiated = progressing(&progress, s, sys_now());
        return negotiated;
    }
    negotiated = false;
    progress = (Progress){0};
    return false;
}

static void request_stop(void)
{
    request.stop = advance(request.stop);
#ifdef E2_DUAL
    request.call = (Call){.serial = advance(request.call.serial)};
#endif
    put_request(BOX, &request);
}

void mbdl4_disconnected(void)
{
#ifdef E4_CONTROL
    old_boot = 0;
#endif
    negotiated = false;
    progress = (Progress){0};
#ifdef E2_DUAL
    last_pc = 0;
    owns_drive = false;
#endif
    request_stop();
}

#ifdef E2_DUAL
bool e2_exchange(Snapshot *s, Call call)
{
    const bool stop = call.op == E2_COMMAND && call.arg == AX05A_STOP;
    if (!stop && !negotiated) return false;
    if (stop) owns_drive = false;
    if (call.op == E2_HEARTBEAT && !owns_drive) return false;
    const uint32_t start = sys_now();
    call.serial = advance(request.call.serial);
    call.frame = s->diag.irq_frames;
    request.call = call;
    if (stop) request.stop = advance(request.stop);
    put_request(BOX, &request);
    do {
        if (!get_snapshot(BOX, s)) continue;
        if (s->boot != request.peer || s->peer != request.boot) break;
#ifdef E4_CONTROL
        if (!stop && !compatible_build(s)) break;
#endif
        if (s->result.serial != call.serial || s->result.pc != call.pc ||
            s->ack != request.stop) continue;
        if (stop) {
            if (confirmed(&request, s) && s->result.ok &&
                s->result.decision == AX05A_ACCEPTED) return true;
        } else if (s->ready) {
            if (!heartbeat_required(s)) owns_drive = false;
            else if (call.op == E2_COMMAND && (call.arg == AX05A_ARM_MBDL4
#ifdef E4_CONTROL
                     || call.arg == AX05A_CH5_RELAY
#endif
                     ) &&
                     s->result.ok && s->result.decision == AX05A_ACCEPTED)
                owns_drive = true;
            return true;
        }
    } while (sys_now() - start < (stop ? 50U : 10U));
    /* Outcome unknown. Supersede the slot and force a new handshake. */
    mbdl4_disconnected();
    return false;
}
#else
bool ro_stop(Snapshot *s)
{
    uint32_t start = sys_now();
    request_stop();
    do {
        if (get_snapshot(BOX, s) && confirmed(&request, s))
            return true;
    } while (sys_now() - start < 50U);
    return false;
}
#endif
