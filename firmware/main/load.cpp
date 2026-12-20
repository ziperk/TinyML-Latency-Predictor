#include <algorithm>
#include <atomic>
#include <cstdio>
#include "esp_timer.h"
#include "journal.h"

namespace {
constexpr int levels[] = {0, 2000, 1000, 4000, 1000};
constexpr const char *profiles[] = {"control", "constant", "low1", "high", "low2"};
std::atomic<int> busy_us{0};
TaskHandle_t rival = nullptr;

void compete(void *)
{
    for (;;) {
        vTaskDelay(1);
        const auto duration = busy_us.load();
        if (!duration) break;
        const auto start = esp_timer_get_time();
        while (esp_timer_get_time() - start < duration) {
            asm volatile("nop");
        }
    }
    vTaskDelete(nullptr);
}

// Both tasks are pinned to core 1. The rival cannot be running during this read.
int64_t usage(bool twice = false)
{
    if (!rival) return 0;
    TaskStatus_t task{};
    if (twice) vTaskGetInfo(rival, &task, pdFALSE, eInvalid);
    vTaskGetInfo(rival, &task, pdFALSE, eInvalid);
    return task.ulRunTimeCounter;
}

bool costs(int phase)
{
    int empty[100], reads[100];
    for (int i = 0; i < 100; ++i) {
        const auto a = esp_timer_get_time();
        const auto b = esp_timer_get_time();
        usage();
        usage();
        const auto c = esp_timer_get_time();
        empty[i] = b-a;
        reads[i] = c-b;
    }
    std::sort(empty, empty+100);
    std::sort(reads, reads+100);
    printf("TML3 {\"kind\":\"cost\",\"profile\":\"%s\",\"busy_us\":%d,"
           "\"step_us\":%d,\"scale_us\":%lld,\"empty95_us\":%d,\"read95_us\":%d}\n",
           profiles[phase], levels[phase], ticks.minimum, ticks.scale, empty[94], reads[94]);
    return journal::drain();
}

bool sample(int phase, int i)
{
    if (model::prepare_input()) return false;
    const bool twice = i % 2;
    const auto a = esp_timer_get_time();
    const auto first = usage(twice);
    vTaskDelay(5);
    const auto second = usage(twice);
    const auto b = esp_timer_get_time();
    const auto third = usage(twice);
    int64_t start, end;
    if (model::timed_invoke(start, end)) return false;
    const auto fourth = usage(twice);
    const auto c = esp_timer_get_time();
    model::Output y{};
    if (model::read_output(y)) return false;
    printf("TML3 {\"kind\":\"sample\",\"seq\":%d,\"profile\":\"%s\","
           "\"busy_us\":%d,\"warmup\":%s,\"reads\":%d,"
           "\"pre_start\":%lld,\"pre_end\":%lld,\"pre_cpu\":%lld,"
           "\"start\":%lld,\"end\":%lld,\"post_end\":%lld,\"during_cpu\":%lld,"
           "\"output\":[%d,%d,%d,%d]}\n",
           phase*10+i+1, profiles[phase], levels[phase], i < 2 ? "true" : "false",
           1+twice, a, b, second-first, start, end, c, fourth-third,
           y[0], y[1], y[2], y[3]);
    return journal::drain() && !difference(y);
}

bool scenario()
{
    check_clock(1001);
    if (ticks.error) return false;
    for (int p = 0; p < 5; ++p) {
        busy_us.store(levels[p]);
        if (p == 1 && xTaskCreatePinnedToCore(compete, "rival", 3072, nullptr,
                                              3, &rival, 1) != pdPASS) return false;
        vTaskDelay(3);
        if (!costs(p)) return false;
        for (int i = 0; i < 10; ++i) {
            if (!sample(p, i)) return false;
        }
    }
    return true;
}
}

void load_session(const char *run, const char *build)
{
    vTaskPrioritySet(nullptr, 2);
    printf("READY3 %s %s\n", run, build);
    journal::drain();
    while (getchar() != 'G') {
        clearerr(stdin);
        vTaskDelay(1);
    }
    const bool ok = scenario();
    busy_us.store(0);
    puts(ok ? "TML3 {\"kind\":\"end\",\"count\":50}" : "FAIL scenario");
    journal::drain();
}
