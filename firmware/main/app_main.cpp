#include <cstdio>

#include "esp_app_desc.h"
#include "esp_chip_info.h"
#include "esp_system.h"
#include "sdkconfig.h"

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
    std::fflush(stdout);
}
