static Request request;
static Progress progress;
static bool negotiated;

bool ro_read(Snapshot *s, bool version)
{
    if (!version && !negotiated) return false;
    for (unsigned i = 0; i < 8; ++i) {
        if (!get_snapshot(BOX, s)) continue;
        if (s->boot != request.peer) {
            request.peer = s->boot;
            request.stop = 0;
            put_request(BOX, &request);
            break;
        }
        if (s->peer != request.boot || !s->ready) break;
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
    put_request(BOX, &request);
}

void mbdl4_disconnected(void)
{
    negotiated = false;
    progress = (Progress){0};
    request_stop();
}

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
