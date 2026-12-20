#include <cstdio>

#include "esp_app_desc.h"
#include "esp_chip_info.h"
#include "esp_system.h"
#include "sdkconfig.h"
#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "model_runner.h"

static void report_memory(const char *phase)
{
    constexpr auto caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    std::printf("Memory phase=%s free=%zu largest=%zu minimum=%zu stack_free_min=%u\n",
                phase, heap_caps_get_free_size(caps), heap_caps_get_largest_free_block(caps),
                heap_caps_get_minimum_free_size(caps),
                static_cast<unsigned>(uxTaskGetStackHighWaterMark(nullptr)));
}

extern "C" void app_main()
{
    const auto *app = esp_app_get_description();
    esp_chip_info_t chip{};
    esp_chip_info(&chip);

    std::printf("TinyML boot project=%s version=%s idf=%s build_id=",
                app->project_name, app->version, app->idf_ver);
    for (const auto byte : app->app_elf_sha256) {
        std::printf("%02x", static_cast<unsigned>(byte));
    }
    std::printf("\nTarget=%s chip_model=%d revision=%u.%u cores=%u reset_reason=%d\n",
                CONFIG_IDF_TARGET, static_cast<int>(chip.model),
                static_cast<unsigned>(chip.revision / 100),
                static_cast<unsigned>(chip.revision % 100),
                static_cast<unsigned>(chip.cores), static_cast<int>(esp_reset_reason()));
    report_memory("before");
    const char *error = model::initialize();
    report_memory("allocated");
    if (!error) error = model::check();
    report_memory("after");
    std::printf("Model check %s\n", error ? error : "PASS");
    std::fflush(stdout);
}
