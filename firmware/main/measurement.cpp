#include "measurement.h"
#include <algorithm>
#include <cstdlib>
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_private/esp_clk.h"

const char *const phases[] = {"empty", "warmup", "control"};
TaskHandle_t worker;
Block block;
Clock ticks;
int64_t snapshot_cost, counter_cost;

void check_clock(int reads)
{
    auto start = esp_timer_get_time();
    vTaskDelay(100);
    ticks.scale = esp_timer_get_time() - start;
    if (ticks.scale < 980000 || ticks.scale > 1020000) ticks.error = "scale";
    int64_t previous = esp_timer_get_time();
    for (int i = 0; i < reads-1; ++i) {
        const auto now = esp_timer_get_time();
        const auto delta = now - previous;
        if (delta < 0 || delta > INT32_MAX) {
            ticks.error = "clock_order";
            return;
        }
        ticks.delta[i] = delta;
        previous = now;
    }
    std::sort(ticks.delta, ticks.delta + reads-1);
    while (ticks.zeros < reads-1 && !ticks.delta[ticks.zeros]) ++ticks.zeros;
    if (ticks.zeros == reads-1) ticks.error = "no_step";
    else ticks.minimum = ticks.delta[ticks.zeros];
}

int difference(const model::Output &output)
{
    int result = 0;
    for (size_t i = 0; i < output.size(); ++i)
        result = std::max(result, std::abs(output[i] - model::expected()[i]));
    return result;
}

void execute_block()
{
    for (int i = 0; i < block.count; ++i) {
        Sample &s = block.samples[i];
        s = {};
        s.seq = block.first + i;
        if (block.phase == 0) {
            const auto start = esp_timer_get_time();
            const auto end = esp_timer_get_time();
            s.start = start;
            s.end = end;
        } else {
            s.error = model::prepare_input();
            if (!s.error) s.error = model::timed_invoke(s.start, s.end);
            if (!s.error) s.error = model::read_output(s.output);
            if (!s.error) {
                s.difference = difference(s.output);
                if (s.difference) s.error = "output";
            }
        }
        if (!s.error && (s.end < s.start || (block.phase && s.end == s.start)))
            s.error = "duration";
        if (s.error) {
            block.count = i+1;
            block.error = s.error;
            return;
        }
    }
}

static_assert(sizeof(TaskStatus_t::ulRunTimeCounter) == 4);
static_assert(configTICK_RATE_HZ == 100 && configNUMBER_OF_CORES == 2);

bool snapshot(State &s)
{
    auto start = esp_timer_get_time();
    s.count = uxTaskGetSystemState(s.tasks, 24, nullptr);
    snapshot_cost += esp_timer_get_time() - start;
    constexpr auto caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    s.cpu = esp_clk_cpu_freq();
    s.free = heap_caps_get_free_size(caps);
    s.minimum = heap_caps_get_minimum_free_size(caps);
    s.largest = heap_caps_get_largest_free_block(caps);
    s.stack = std::min(uxTaskGetStackHighWaterMark(worker), uxTaskGetStackHighWaterMark(nullptr));
    for (unsigned i = 0; i < s.count; ++i) {
        for (auto p = s.tasks[i].pcTaskName; *p; ++p)
            if (*p < 32 || *p == '"' || *p == '\\') return false;
    }
    return s.count && s.cpu == 160000000 && s.stack >= 2048 && s.minimum >= 65536 &&
           xPortGetCoreID() == 1 && xTaskGetCoreID(worker) == 1 &&
           uxTaskPriorityGet(nullptr) == 1 && uxTaskPriorityGet(worker) == 2 &&
           eTaskGetState(worker) == eBlocked;
}

bool boundary(Boundary &point, bool after, bool repeat)
{
    auto start = esp_timer_get_time();
    if (!after) point.time = start;
    for (int i = 0; i <= int(repeat); ++i) {
        TaskStatus_t task{};
        if (!after) point.idle = ulTaskGetIdleRunTimeCounterForCore(1);
        vTaskGetInfo(worker, &task, pdFALSE, eInvalid);
        point.worker = task.ulRunTimeCounter;
        if (after) point.idle = ulTaskGetIdleRunTimeCounterForCore(1);
        if (task.eCurrentState != eBlocked || task.xCoreID != 1 || task.uxCurrentPriority != 2)
            return false;
    }
    auto end = esp_timer_get_time();
    if (after) point.time = end;
    counter_cost += end-start;
    return start >= 0 && end >= start && end < (1LL << 32);
}
