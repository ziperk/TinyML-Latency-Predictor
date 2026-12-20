#pragma once
#include "measurement.h"

namespace journal {
bool drain();
void begin(Session &s);
void state(Session &s, const State &data, const char *point);
void reference(Session &s, const model::Output &output);
void clock(Session &s);
void send(Session &s);
void finish(Session &s, const char *error, const char *phase);
}
