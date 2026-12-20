idf_component_register(SRCS "journal.cpp" "measurement.cpp" "app_main.cpp" "model_runner.cpp"
                       PRIV_REQUIRES esp_app_format esp_hw_support esp_system esp_timer nvs_flash esp_rom)

# Apply after the default C++ dialect inherited from ESP-IDF.
set_source_files_properties(app_main.cpp model_runner.cpp measurement.cpp PROPERTIES COMPILE_OPTIONS "-std=c++17")

idf_build_get_property(python PYTHON)
set(model_dir "${CMAKE_CURRENT_SOURCE_DIR}/../model")
set(header "${CMAKE_CURRENT_BINARY_DIR}/model_data.h")
add_custom_command(OUTPUT "${header}"
    COMMAND "${python}" "${model_dir}/embed.py" "${header}"
    DEPENDS "${model_dir}/embed.py" "${model_dir}/reference.json"
            "${model_dir}/input.bin" "${model_dir}/micro_speech_quantized.tflite"
    VERBATIM)
target_sources(${COMPONENT_LIB} PRIVATE "${header}")
target_include_directories(${COMPONENT_LIB} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")

set(config_dir "${CMAKE_CURRENT_SOURCE_DIR}/../config")
set(generator "${CMAKE_CURRENT_SOURCE_DIR}/../tests/config_id.py")
if(TML_CONTROL)
    set(config_dir "${config_dir}/control")
    set(generator "${CMAKE_CURRENT_SOURCE_DIR}/../tests/control.py")
    target_compile_definitions(${COMPONENT_LIB} PRIVATE TML_CONTROL=1)
endif()
set(passport "${CMAKE_CURRENT_BINARY_DIR}/passport.h")
idf_build_get_property(sdk SDKCONFIG)
add_custom_command(OUTPUT "${passport}"
    COMMAND "${python}" "${generator}" "${sdk}" "${passport}"
    DEPENDS "${generator}" "${sdk}" "${config_dir}/config.json" "${config_dir}/experiment.json"
            "${CMAKE_CURRENT_SOURCE_DIR}/../tests/config_id.py"
            "${CMAKE_CURRENT_SOURCE_DIR}/../docs/control-v2.md"
            "${model_dir}/reference.json" "${CMAKE_CURRENT_SOURCE_DIR}/../docs/pilot.md"
            "${CMAKE_CURRENT_SOURCE_DIR}/../docs/pilot-v2.md"
            "${CMAKE_CURRENT_SOURCE_DIR}/../dependencies.lock"
    VERBATIM)
target_sources(${COMPONENT_LIB} PRIVATE "${passport}")
target_add_binary_data(${COMPONENT_LIB} "${config_dir}/config.json" BINARY)
target_add_binary_data(${COMPONENT_LIB} "${config_dir}/experiment.json" BINARY)
target_link_libraries(${COMPONENT_LIB} INTERFACE "-u _binary_config_json_start" "-u _binary_experiment_json_start")
set_source_files_properties(journal.cpp PROPERTIES COMPILE_OPTIONS "-std=gnu++17")

if(TML_LOAD)
    if(NOT TML_CONTROL)
        message(FATAL_ERROR "TML_LOAD requires the validated TML_CONTROL baseline")
    endif()
    target_sources(${COMPONENT_LIB} PRIVATE "load.cpp")
    set_source_files_properties(load.cpp PROPERTIES COMPILE_OPTIONS "-std=gnu++17")
    target_compile_definitions(${COMPONENT_LIB} PRIVATE TML_LOAD=1)
endif()
