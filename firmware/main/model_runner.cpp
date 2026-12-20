#include "model_runner.h"
#include "esp_timer.h"

#include <cstdio>
#include <cstring>
#include "sdkconfig.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"

#ifdef CONFIG_ESP_TFLITE_MICRO_USE_ESP_NN
#error "Control build requires ESP-NN kernels disabled"
#endif
static_assert(CONFIG_ESP_MAIN_TASK_STACK_SIZE >= 8192, "Use the US2 sdkconfig.defaults");

namespace model {
namespace {
#include "model_data.h"
alignas(16) uint8_t arena[40 * 1024];
tflite::MicroInterpreter *runner = nullptr;

bool matches(const TfLiteTensor *t, int width, float scale)
{
    return t && t->data.int8 && t->type == kTfLiteInt8 && t->dims &&
           t->dims->size == 2 && t->dims->data[0] == 1 && t->dims->data[1] == width &&
           t->bytes == static_cast<size_t>(width) &&
           t->params.scale == scale && t->params.zero_point == -128;
}

int first_difference(const Output &actual, const Output &expected)
{
    for (size_t i = 0; i < actual.size(); ++i) {
        if (actual[i] != expected[i]) return static_cast<int>(i);
    }
    return -1;
}

const char *run_once(Output &result)
{
    if (auto error = prepare_input()) return error;
    if (auto error = invoke()) return error;
    if (auto error = read_output(result)) return error;
    std::printf("Output=[%d,%d,%d,%d]\n", result[0], result[1], result[2], result[3]);
    return nullptr;
}
}  // namespace

const char *initialize()
{
    if (runner) return nullptr;
    if (!tflite::ModelBufferHasIdentifier(kModel)) return "FAIL identifier";
    const auto *graph = tflite::GetModel(kModel);
    if (graph->version() != TFLITE_SCHEMA_VERSION) return "FAIL schema";
    static tflite::MicroMutableOpResolver<4> ops;
    if (ops.AddReshape() != kTfLiteOk) return "FAIL reshape";
    if (ops.AddDepthwiseConv2D() != kTfLiteOk) return "FAIL depthwise";
    if (ops.AddFullyConnected() != kTfLiteOk) return "FAIL fully_connected";
    if (ops.AddSoftmax() != kTfLiteOk) return "FAIL softmax";
    static tflite::MicroInterpreter interpreter(graph, ops, arena, sizeof(arena));
    if (interpreter.AllocateTensors() != kTfLiteOk) return "FAIL allocate_tensors";
    if (interpreter.inputs_size() != 1 || interpreter.outputs_size() != 1)
        return "FAIL tensor_count";
    if (!matches(interpreter.input(0), sizeof(kInput), 0.10171568393707275f))
        return "FAIL input_format";
    if (!matches(interpreter.output(0), kExpected.size(), 1.0f / 256))
        return "FAIL output_format";
    std::printf("Arena reserved=%zu used=%zu model_bytes=%zu\n",
                sizeof(arena), interpreter.arena_used_bytes(), sizeof(kModel));
    runner = &interpreter;
    return nullptr;
}

const char *prepare_input()
{
    if (!runner) return "FAIL not_ready";
    std::memcpy(runner->input(0)->data.int8, kInput, sizeof(kInput));
    return nullptr;
}

const char *invoke()
{
    if (!runner) return "FAIL not_ready";
    return runner->Invoke() == kTfLiteOk ? nullptr : "FAIL invoke";
}

const char *read_output(Output &result)
{
    if (!runner) return "FAIL not_ready";
    std::memcpy(result.data(), runner->output(0)->data.int8, result.size());
    return nullptr;
}

const char *check()
{
    Output actual{};
    if (auto error = run_once(actual)) return error;
    if (first_difference(actual, kExpected) != -1) return "FAIL reference";
    auto altered = kExpected;
    ++altered[1];
    if (first_difference(actual, altered) != 1) return "FAIL negative_control";
    std::printf("Negative control rejected index=1 expected=%d actual=%d\n",
                altered[1], actual[1]);
    if (auto error = run_once(actual)) return error;
    if (first_difference(actual, kExpected) != -1) return "FAIL restored_reference";
    std::printf("Restored reference_id=%s\n", kReferenceId);
    return nullptr;
}

const Output &expected() { return kExpected; }
size_t used() { return runner->arena_used_bytes(); }

const char *timed_invoke(int64_t &start, int64_t &end)
{
    const auto t0 = esp_timer_get_time();
    const auto status = runner->Invoke();
    const auto t1 = esp_timer_get_time();
    start = t0;
    end = t1;
    return status == kTfLiteOk ? nullptr : "invoke";
}
}
