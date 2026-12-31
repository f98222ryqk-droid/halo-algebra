#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <x86intrin.h>

#define NL 1024
static H1 h1a[NL], h1b[NL], h1o[NL], h1o2[NL];
static float fa[NL], fb[NL], fo[NL], fo2[NL];
static volatile double sink;

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}
static uint64_t rng_state = 0x13198a2e03707344ULL;
static uint64_t rnd64(void) {
    uint64_t x = rng_state;
    x ^= x << 13; x ^= x >> 7; x ^= x << 17;
    rng_state = x;
    return x;
}
static double rnd_range(double lo, double hi) {
    return lo + (hi - lo) * ((double)(rnd64() >> 11) / (double)(1ULL << 53));
}

typedef H1 (*h1_bin)(H1, H1);
typedef float (*f32_bin)(float, float);
typedef H1 (*h1_un)(H1);
typedef float (*f32_un)(float);

#define OPS 5
static const char *opname[OPS] = {"add", "mul", "div", "exp", "sin"};

static double run_cycles_h1(int op, int trials) {
    double best = 1e30;
    for (int t = 0; t < trials; ++t) {
        unsigned long long t0 = __rdtsc();
        for (int rep = 0; rep < 200; ++rep) {
            if (op == 0) for (int i = 0; i < NL; ++i) h1o[i] = g1_add(h1a[i], h1b[i]);
            else if (op == 1) for (int i = 0; i < NL; ++i) h1o[i] = g1_mul(h1a[i], h1b[i]);
            else if (op == 2) for (int i = 0; i < NL; ++i) h1o[i] = g1_div(h1a[i], h1b[i]);
            else if (op == 3) for (int i = 0; i < NL; ++i) h1o[i] = g1_exp(h1a[i]);
            else for (int i = 0; i < NL; ++i) h1o[i] = g1_sin(h1a[i]);
            sink += h1o[rep & (NL - 1)].hi;
        }
        unsigned long long t1 = __rdtsc();
        double cpl = (double)(t1 - t0) / (200.0 * NL);
        if (cpl < best) best = cpl;
    }
    return best;
}
static double run_cycles_f32(int op, int trials) {
    double best = 1e30;
    for (int t = 0; t < trials; ++t) {
        unsigned long long t0 = __rdtsc();
        for (int rep = 0; rep < 200; ++rep) {
            if (op == 0) for (int i = 0; i < NL; ++i) fo[i] = f32_add(fa[i], fb[i]);
            else if (op == 1) for (int i = 0; i < NL; ++i) fo[i] = f32_mul(fa[i], fb[i]);
            else if (op == 2) for (int i = 0; i < NL; ++i) fo[i] = f32_div(fa[i], fb[i]);
            else if (op == 3) for (int i = 0; i < NL; ++i) fo[i] = f32_exp(fa[i]);
            else for (int i = 0; i < NL; ++i) fo[i] = f32_sin(fa[i]);
            sink += (double)fo[rep & (NL - 1)];
        }
        unsigned long long t1 = __rdtsc();
        double cpl = (double)(t1 - t0) / (200.0 * NL);
        if (cpl < best) best = cpl;
    }
    return best;
}

int main(int argc, char **argv) {
    int samples = (argc > 1) ? atoi(argv[1]) : 200000;
    double err_h1[OPS] = {0}, err_f32[OPS] = {0};
    for (int op = 0; op < OPS; ++op) {
        for (int s = 0; s < samples; ++s) {
            double a, b, ref;
            int is_arith = (op < 3);
            if (is_arith) {
                double mag = rnd_range(0.5, 2.0);
                double magb = rnd_range(0.5, 2.0);
                int sgn = (op == 0) ? 0 : (int)(rnd64() & 1ULL);
                a = mag;
                b = sgn ? -magb : magb;
                if (op == 0) ref = a + b;
                else if (op == 1) ref = a * b;
                else ref = a / b;
            } else {
                a = rnd_range(-8.0, 8.0);
                b = 0.0;
                if (op == 3) ref = exp(a);
                else ref = sin(a);
            }
            H1 ha = g1_from_double(a), hb = g1_from_double(b), hr;
            if (op == 0) hr = g1_add(ha, hb);
            else if (op == 1) hr = g1_mul(ha, hb);
            else if (op == 2) hr = g1_div(ha, hb);
            else if (op == 3) hr = g1_exp(ha);
            else hr = g1_sin(ha);
            double hv = g1_to_double(hr);
            double denom = fabs(ref) > 1.0 ? fabs(ref) : 1.0;
            double eh = fabs(hv - ref) / denom;
            if (eh > err_h1[op]) err_h1[op] = eh;
            float fv;
            if (op == 0) fv = f32_add((float)a, (float)b);
            else if (op == 1) fv = f32_mul((float)a, (float)b);
            else if (op == 2) fv = f32_div((float)a, (float)b);
            else if (op == 3) fv = f32_exp((float)a);
            else fv = f32_sin((float)a);
            double ef = fabs((double)fv - ref) / denom;
            if (ef > err_f32[op]) err_f32[op] = ef;
        }
        for (int i = 0; i < NL; ++i) {
            double mag = 0.9 + 0.15 * ((double)(rnd64() & 1023) / 1023.0);
            h1a[i] = g1_from_double(mag);
            h1b[i] = g1_from_double(0.75 + 0.1 * ((double)(rnd64() & 1023) / 1023.0));
            fa[i] = (float)mag;
            fb[i] = (float)h1b[i].hi;
        }
        double ch1 = run_cycles_h1(op, 5);
        double cf32 = run_cycles_f32(op, 5);
        printf("ERR %s H1 %.9g F32 %.9g\n", opname[op], err_h1[op], err_f32[op]);
        printf("CYCLE %s H1 %.4f F32 %.4f\n", opname[op], ch1, cf32);
    }
    return 0;
}
