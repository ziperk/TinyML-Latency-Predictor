#include "journal.h"
#include <cstdio>
#include "esp_rom_uart.h"
#include "esp_system.h"

namespace journal {
#ifdef TML_CONTROL
static constexpr char mode[] = "control";
#else
static constexpr char mode[] = "pilot";
#endif
bool drain()
{
    if (fflush(stdout) || ferror(stdout)) return false;
    esp_rom_output_tx_wait_idle(0);
    return true;
}

static void prefix(Session &s, const char *kind)
{
    printf("TML1 {\"v\":1,\"kind\":\"%s\",\"exp\":\"%s\",\"run\":\"%s\",\"line\":%d",
           kind, s.cfg.exp, s.run, ++s.line);
}

static void counts(const int *n)
{
    printf("{\"empty\":%d,\"warmup\":%d,\"control\":%d}", n[0], n[1], n[2]);
}

void begin(Session &s)
{
    const auto &c = s.cfg;
    prefix(s, "begin");
    printf(",\"mode\":\"%s\",\"board_id\":\"%s\",\"build_id\":\"%s\",\"config_id\":\"%s\","
           "\"model_id\":\"%s\",\"input_id\":\"%s\",\"reference_id\":\"%s\",\"protocol_id\":\"%s\","
           "\"block_size\":%d,\"pause_ticks\":%d,\"baud\":115200,\"reset_reason\":%d,\"expected\":",
           mode, c.board, s.build, c.id, c.model, c.input, c.reference, c.protocol, c.size, c.pause,
           int(esp_reset_reason()));
    counts(c.counts);
    puts("}");
}

void state(Session &s, const State &d, const char *point)
{
    prefix(s, "state");
    printf(",\"point\":\"%s\",\"chip\":\"ESP32\",\"cpu_hz\":%u,\"pm\":false,"
           "\"tick_hz\":100,\"core\":1,\"priority\":2,\"free_bytes\":%u,"
           "\"min_free_bytes\":%u,\"largest_bytes\":%u,\"arena_bytes\":40960,"
           "\"arena_used_bytes\":%u,\"stack_free_bytes\":%u,\"tasks\":[",
           point, d.cpu, d.free, d.minimum, d.largest, unsigned(model::used()), d.stack);
    const char *names[] = {"running", "ready", "blocked", "suspended", "deleted", "invalid"};
    for (unsigned i = 0; i < d.count; ++i) {
        const auto &t = d.tasks[i];
        printf("%s{\"name\":\"%s\",\"state\":\"%s\",\"priority\":%u,\"core\":",
               i ? "," : "", t.pcTaskName, names[t.eCurrentState], unsigned(t.uxCurrentPriority));
        if (t.xCoreID == tskNO_AFFINITY) printf("\"unbound\"");
        else printf("%d", int(t.xCoreID));
        printf("}");
    }
    puts("]}");
}

static void result(const model::Output &o, int diff)
{
    printf(",\"output\":[%d,%d,%d,%d],\"max_abs_error\":%d", o[0], o[1], o[2], o[3], diff);
}

void reference(Session &s, const model::Output &o)
{
    prefix(s, "reference");
    printf(",\"input_id\":\"%s\"", s.cfg.input);
    result(o, difference(o));
    printf(",\"pass\":%s}\n", difference(o) ? "false" : "true");
}

void clock(Session &s)
{
    prefix(s, "clock");
    printf(",\"source\":\"esp_timer_get_time\",\"nominal_us\":1,\"reads\":%d,\"delta_hist\":[",
           s.cfg.reads);
    for (int i = 0, j; i < s.cfg.reads-1; i = j) {
        j = i+1;
        while (j < s.cfg.reads-1 && ticks.delta[j] == ticks.delta[i]) ++j;
        printf("%s[%d,%d]", i ? "," : "", ticks.delta[i], j-i);
    }
    printf("],\"min_positive_us\":");
    if (ticks.minimum) printf("%d", ticks.minimum);
    else printf("null");
    printf(",\"zero_count\":%d,\"scale_check\":%s,\"pass\":%s", ticks.zeros,
           ticks.scale >= 980000 && ticks.scale <= 1020000 ? "true" : "false",
           ticks.error ? "false" : "true");
    if (ticks.error) printf(",\"error_code\":\"%s\"", ticks.error);
    puts("}");
}

void send(Session &s)
{
    const auto &b = block;
    for (int i = 0; i < b.count; ++i) {
        const auto &x = b.samples[i];
        prefix(s, "sample");
        printf(",\"phase\":\"%s\",\"block\":%d,\"seq\":%d,\"start_us\":%lld,"
               "\"end_us\":%lld,\"elapsed_us\":%lld", phases[b.phase], b.number,
               x.seq, x.start, x.end, x.end-x.start);
        if (!b.phase) printf(",\"input_id\":null,\"output\":null,\"max_abs_error\":null");
        else {
            printf(",\"input_id\":\"%s\"", s.cfg.input);
            if (x.error && !x.difference) printf(",\"output\":null,\"max_abs_error\":null");
            else result(x.output, x.difference);
        }
        if (x.error) {
            printf(",\"status\":\"error\",\"pass\":false,\"error_code\":\"%s\"}\n", x.error);
            ++s.failed;
        } else puts(",\"status\":\"ok\",\"pass\":true}");
        ++s.actual[b.phase];
    }
    prefix(s, "window");
    printf(",\"block\":%d,\"phase\":\"%s\",\"first_seq\":%d,\"last_seq\":%d,"
           "\"core\":1,\"start_us\":%lld,\"end_us\":%lld,\"idle_before_us\":%lld,"
           "\"idle_after_us\":%lld,\"worker_before_us\":%lld,\"worker_after_us\":%lld,"
           "\"residual_us\":%lld,\"valid\":%s}\n", b.number, phases[b.phase], b.first,
           b.first+b.count-1, b.before.time, b.after.time, b.before.idle, b.after.idle,
           b.before.worker, b.after.worker, b.residual, b.error ? "false" : "true");
    ++s.blocks;
}

void finish(Session &s, const char *error, const char *phase)
{
    if (error) {
        prefix(s, "error");
        printf(",\"error_code\":\"%s\",\"phase\":\"%s\",\"seq\":null,\"detail\":\"stopped\"}\n",
               error, phase);
    }
    prefix(s, "end");
    printf(",\"actual\":");
    counts(s.actual);
    printf(",\"failed\":%d,\"blocks\":%d,\"lines\":%d,\"status\":\"%s\"}\n",
           s.failed, s.blocks, s.line, error ? "aborted" : "complete");
}
}
