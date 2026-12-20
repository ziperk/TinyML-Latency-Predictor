#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace model {
using Output = std::array<int8_t, 4>;
const char *initialize();
const char *prepare_input();
const char *invoke();
const char *read_output(Output &result);
const char *check();
const Output &expected();
size_t used();
const char *timed_invoke(int64_t &start, int64_t &end);
}
