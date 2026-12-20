#pragma once

#include <array>
#include <cstdint>

namespace model {
using Output = std::array<int8_t, 4>;
const char *initialize();
const char *prepare_input();
const char *invoke();
const char *read_output(Output &result);
const char *check();
}  // namespace model
