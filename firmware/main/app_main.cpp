#include <cstdio>
#include <cstring>
#include "esp_app_desc.h"
#include "esp_chip_info.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include "journal.h"
#include "passport.h"

#ifdef TML_LOAD
void load_session(const char *run, const char *build);
#endif

namespace {
Session session{cfg, {}, {}, 0, {}, 0, 0};
TaskHandle_t manager;
State state;
const char *phase = "setup";

bool reserve()
{
    if (nvs_flash_init() != ESP_OK) return false;
    nvs_handle_t handle;
    if (nvs_open("tml", NVS_READWRITE, &handle) != ESP_OK) return false;
    uint32_t previous = 0, current = 0;
    auto status = nvs_get_u32(handle, "run", &previous);
    bool ok = (status == ESP_OK || status == ESP_ERR_NVS_NOT_FOUND) && previous < UINT32_MAX &&
              nvs_set_u32(handle, "run", previous+1) == ESP_OK && nvs_commit(handle) == ESP_OK;
    nvs_close(handle);
    if (!ok || nvs_open("tml", NVS_READONLY, &handle) != ESP_OK) return false;
    ok = nvs_get_u32(handle, "run", &current) == ESP_OK && current == previous+1;
    nvs_close(handle);
    snprintf(session.run, sizeof(session.run), "%s-%lu", cfg.board, (unsigned long)current);
    return ok;
}

void work(void *)
{
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        execute_block();
        xTaskNotifyGive(manager);
    }
}

const char *measure()
{
    const bool extra = !strcmp(cfg.observation, "snapshots");
    const bool repeat = !strcmp(cfg.observation, "counters");
    int seq = 1;
    for (int p = 0; p < 3; ++p) {
        phase = phases[p];
        for (int i = 0; i < cfg.counts[p]; i += cfg.size) {
            if (!journal::drain()) return "uart";
            vTaskDelay(cfg.pause);
            block = {};
            block.phase = p;
            block.first = seq;
            block.count = cfg.size;
            block.number = session.blocks+1;
            if (extra && !snapshot(state)) return "snapshot";
            auto &a = block.before;
            auto &b = block.after;
            if (!boundary(a, false, repeat)) return "before";
            xTaskNotifyGive(worker);
            ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
            bool ok = boundary(b, true, repeat);
            block.residual = b.time-a.time-(b.idle-a.idle)-(b.worker-a.worker);
            if (!ok || b.time <= a.time || b.time-a.time >= 1000000 || b.idle < a.idle ||
                b.worker <= a.worker || block.residual < 0) block.error = "window";
            if (extra && !snapshot(state)) block.error = "snapshot";
            journal::send(session);
            if (block.error) return block.error;
            seq += cfg.size;
        }
    }
    return nullptr;
}

const char *run()
{
    journal::begin(session);
    if (!snapshot(state)) return "before_state";
    journal::state(session, state, "before");
    phase = "reference";
    model::Output output{};
    if (model::prepare_input() || model::invoke() || model::read_output(output)) return "reference";
    journal::reference(session, output);
    if (difference(output)) return "reference";
    phase = "clock";
    if (!journal::drain()) return "uart";
    check_clock(cfg.reads);
    if (!ticks.error || ticks.minimum) journal::clock(session);
    if (ticks.error) return ticks.error;
    if (auto error = measure()) return error;
    phase = "finish";
    if (!journal::drain()) return "uart";
    if (!snapshot(state)) return "after_state";
    journal::state(session, state, "after");
    return nullptr;
}

void manage(void *)
{
    manager = xTaskGetCurrentTaskHandle();
    if (xTaskCreatePinnedToCore(work, "worker", 8192, nullptr, 2, &worker, 1) != pdPASS ||
        !snapshot(state) || !reserve()) {
        puts("FAIL setup");
        vTaskDelete(nullptr);
        return;
    }
    auto app = esp_app_get_description();
    for (int i = 0; i < 32; ++i)
        snprintf(session.build+2*i, 3, "%02x", app->app_elf_sha256[i]);
#ifdef TML_LOAD
    load_session(session.run, session.build);
    vTaskDelete(nullptr);
    return;
#endif
    printf("READY exp=%s run=%s config_id=%s protocol_id=%s build_id=%s\n",
           cfg.exp, session.run, cfg.id, cfg.protocol, session.build);
    journal::drain();
    while (getchar() != 'S') {
        clearerr(stdin);
        vTaskDelay(1);
    }
    auto error = run();
    journal::finish(session, error, phase);
    printf("Costs scale_us=%lld snapshots_us=%lld counters_us=%lld\n",
           ticks.scale, snapshot_cost, counter_cost);
    journal::drain();
    vTaskDelete(nullptr);
}
}

extern "C" void app_main()
{
    esp_chip_info_t chip{};
    esp_chip_info(&chip);
    if (chip.model != CHIP_ESP32 || chip.revision != 301 || chip.cores != 2 ||
        model::initialize() ||
        xTaskCreatePinnedToCore(manage, "manager", 8192, nullptr, 1, nullptr, 1) != pdPASS)
        puts("FAIL initialization");
}
