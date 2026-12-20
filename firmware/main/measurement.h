#pragma once
#include "model_runner.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

struct Config {
    const char *exp, *protocol, *id, *board, *model, *input, *reference, *observation;
    int counts[3], size, pause, reads;
};
struct Session {
    const Config &cfg;
    char run[48], build[65];
    int line, actual[3], failed, blocks;
};
struct Sample {
    int seq;
    int64_t start, end;
    model::Output output;
    int difference;
    const char *error;
};
struct Boundary {
    int64_t time, idle, worker;
};
struct Block {
    int number, phase, first, count;
    Sample samples[4];
    Boundary before, after;
    int64_t residual;
    const char *error;
};
struct Clock {
    int delta[2001], minimum, zeros;
    int64_t scale;
    const char *error;
};
struct State {
    TaskStatus_t tasks[24];
    unsigned count, cpu, free, minimum, largest, stack;
};
extern const char *const phases[3];
extern TaskHandle_t worker;
extern Block block;
extern Clock ticks;
extern int64_t snapshot_cost, counter_cost;
void check_clock(int reads);
int difference(const model::Output &output);
void execute_block();
bool snapshot(State &state);
bool boundary(Boundary &point, bool after, bool repeat);
