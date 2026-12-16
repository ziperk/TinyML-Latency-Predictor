idf_component_register(SRCS "app_main.cpp"
                       PRIV_REQUIRES esp_app_format esp_hw_support esp_system)

# Apply after the default C++ dialect inherited from ESP-IDF.
set_source_files_properties(app_main.cpp PROPERTIES COMPILE_OPTIONS "-std=c++17")
