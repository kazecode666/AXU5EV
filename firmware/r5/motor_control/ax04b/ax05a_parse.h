#pragma once
/* Included once by the CPU owning the text protocol. */
bool motor_control_parse_request(const char *line, Ax05aRequest *request)
{
    *request = (Ax05aRequest){.schema = AX05A_SCHEMA};
    unsigned header[3];
    double *const value[] = {
        &request->position_mm, &request->speed_mm_s, &request->id_a,
        &request->iq_a, &request->fine_phase_rad
    };
    const char *read_from = line;
    char *end;
    errno = 0;
    for (unsigned i = 0u; i < 3u; ++i) {
        const intmax_t parsed = strtoimax(read_from, &end, 10);
        if (end == read_from || errno != 0 || parsed < 0 || parsed > UINT32_MAX) {
            return false;
        }
        header[i] = (unsigned)parsed;
        read_from = end;
    }
    for (unsigned i = 0u; i < sizeof(value) / sizeof(*value); ++i) {
        *value[i] = strtod(read_from, &end);
        if (end == read_from || errno != 0 || !isfinite(*value[i])) {
            return false;
        }
        read_from = end;
    }
    while (isspace((unsigned char)*read_from)) {
        ++read_from;
    }
    if (*read_from != '\0' || header[0] > AX05A_LAST_ACTION || header[1] > AX05A_ALIGNMENT) {
        return false;
    }
    request->action = (Ax05aAction)header[0];
    request->mode = (Ax05aMode)header[1];
    request->selected_revision = header[2];
    return true;
}
