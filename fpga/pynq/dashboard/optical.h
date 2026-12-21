#include "input.h"
#define FP "/sys/class/fpga_manager/fpga0/"
#define PATH "/sys/module/firmware_class/parameters/path"
static int put(char *path, char *value) {
  int f = S(openat, -100, path, 1);
  if (f < 0)
    return 0;
  int n = len(value), w = S(write, f, value, n);
  S(close, f, 0, 0);
  return w == n;
}
static int state(char *path, char *prefix) {
  char b[64];
  int f = S(openat, -100, path, 0);
  if (f < 0)
    return 0;
  int n = S(read, f, b, 63);
  S(close, f, 0, 0);
  if (n < 0)
    return 0;
  b[n] = 0;
  return starts(b, prefix);
}
static int configured(U id) {
  if (!state(FP "state", "operating"))
    return 0;
  for (int k = 0; k < 2; k++)
    if (m[k][9] != id || m[k][10] != k || (m[k][1] & 1))
      return 0;
  return 1;
}
static int load(int optical) {
  if (!state(PATH, "\n") || !state(FP "flags", "0") || !put(PATH, FIRMWARE_DIR))
    return 0;
  int ok = put(FP "firmware", optical ? "optical.bin" : "dual.bin");
  int reset = put(PATH, "\n");
  return ok && reset && configured(0x554d4102 + optical);
}
static L now() {
  long ts[2];
  S(clock_gettime, 1, ts, 0);
  return ts[0] * 1000000000UL + ts[1];
}
static int ref[2][512], y[2][512];
static void reference() {
  for (int i = 0; i < 512; i++)
    for (int t = 0; t < 512; t++) {
      int a = x[0][i + t], b = x[1][i + t], c = h[0][511 - t],
          d = h[1][511 - t];
      ref[0][i] += a * c - b * d;
      ref[1][i] += a * d + b * c;
    }
}
struct Frame {
  U us, cyc, full, correct, errors, evm, seq, gpu, dma, overlap;
};
static struct Frame rows[3][3];
/* One frame = four output blocks x 128 tap groups. Each AXI upload packs
 * RR, II, RI, IR jobs of 131 input values and four reversed coefficients. */
static int frame(int mode, struct Frame *f) {
  volatile U *r = m[mode != 0];
  U bank = 26 + (mode == 2), seq = r[12], cycles = 0, total = 0, gpu = 0,
    dma = 0, overlap = 0;
  if (r[9] != 0x554d4103 || r[10] != (mode != 0) || r[1] & 1)
    return 0;
  L t0 = now();
  for (int j = 0; j < 512; j++)
    y[0][j] = y[1][j] = 0;
  for (int block = 0; block < 512; block += 128)
    for (int t = 0; t < 512; t += 4) {
      volatile U *w = r + 256;
      for (int job = 0; job < 4; job++) {
        for (int i = 0; i < 131; i++)
          *w++ = (unsigned short)x[job & 1][block + t + i];
        for (int i = 0; i < 4; i++)
          *w++ = (unsigned short)h[(job == 1 || job == 2)][511 - t - i];
      }
      asm volatile("dsb sy" ::: "memory");
      r[0] = bank;
      asm volatile("dsb sy" ::: "memory");
      int timeout = 1000000;
      while (!(r[1] & 6) && --timeout) {
      }
      if (!timeout || r[1] != 2 || r[11] != bank || r[12] != ++seq ||
          r[7] != 512)
        return 0;
      cycles += r[2];
      gpu += r[3];
      dma += r[4];
      overlap += r[5];
      total += r[8];
      for (int i = 0; i < 128; i++) {
        U a = r[512 + i], b = r[640 + i], c = r[768 + i], d = r[896 + i];
        if ((a | b | c | d) > 65535)
          return 0;
        y[0][block + i] += (short)a - (short)b;
        y[1][block + i] += (short)c + (short)d;
      }
    }
  f->us = (now() - t0 + 500) / 1000;
  if (!gpu || !f->us || !!dma != !!mode || !!overlap != (mode == 2))
    return 0;
  f->seq = seq;
  f->cyc = cycles;
  f->full = total;
  f->gpu = gpu;
  f->dma = dma;
  f->overlap = overlap;
  double e = 0, p = 0;
  U errors = 0, ok = 0;
  for (int i = 0; i < 512; i++) {
    ok += y[0][i] == ref[0][i] && y[1][i] == ref[1][i];
    for (int j = 0; j < 2; j++) {
      double a = target[j][i], b = y[j][i];
      e += (a - b) * (a - b);
      p += a * a;
      if (!(i & 1))
        errors += (a > 0) != (b > 0);
    }
  }
  f->evm = (U)(__builtin_sqrt(e / p) * 1000000 + .5);
  f->correct = ok;
  f->errors = errors;
  return 1;
}
static U serial;
static char *append(char *p, U n) {
  *p++ = ',';
  return num(p, n);
}
static int optical() {
  if (!configured(0x554d4102))
    return 0;
  int ok = load(1);
  for (int rep = 0; ok && rep < 3; rep++)
    for (int k = 0; k < 3; k++) {
      int mode = (k + rep) % 3;
      if (!frame(mode, &rows[mode][rep])) {
        ok = 0;
        break;
      }
    }
  if (!load(0) || !ok)
    return 0;
  char *p = out;
  *p++ = '[';
  p = num(p, ++serial);
  for (int k = 0; k < 3; k++) {
    struct Frame *f = rows[k];
    *p++ = ',';
    *p++ = '[';
    p = num(p, f->cyc);
    p = append(p, f->full);
    U correct = 512, err = 0, evm = 0;
    for (int j = 0; j < 3; j++) {
      struct Frame *g = f + j;
      if (g->cyc != f->cyc || g->full != f->full)
        return 0;
      p = append(p, g->us);
      if (g->correct < correct)
        correct = g->correct;
      if (g->errors > err)
        err = g->errors;
      if (g->evm > evm)
        evm = g->evm;
    }
    p = append(p, correct);
    p = append(p, err);
    p = append(p, evm);
    p = append(p, f->gpu);
    p = append(p, f->dma);
    p = append(p, f->overlap);
    p = append(p, f[2].seq);
    *p++ = ']';
  }
  for (int k = 0; k < 2; k++) {
    *p++ = ',';
    *p++ = '[';
    for (int i = 0; i < 512; i += 2) {
      if (i)
        *p++ = ',';
      for (int j = 0; j < 2; j++) {
        if (j)
          *p++ = ',';
        double v = k ? y[j][i] / SCALE : impaired[j][i];
        p = num(p, (U)(5000 + v * 1000));
      }
    }
    *p++ = ']';
  }
  *p++ = ']';
  *p = 0;
  return 1;
}
