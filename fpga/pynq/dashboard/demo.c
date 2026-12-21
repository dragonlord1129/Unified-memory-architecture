#include <asm/unistd.h>
typedef unsigned int U;
typedef unsigned long L;
static long call(long n, long a, long b, long c, long d, long e, long f) {
  register long x0 asm("x0") = a, x1 asm("x1") = b, x2 asm("x2") = c,
                   x3 asm("x3") = d, x4 asm("x4") = e, x5 asm("x5") = f,
                   x8 asm("x8") = n;
  asm volatile("svc 0"
               : "+r"(x0)
               : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
               : "memory");
  return x0;
}
#define S(n, a, b, c) call(__NR_##n, (long)(a), (long)(b), (long)(c), 0, 0, 0)
static int fd;
static char buf[8192], out[16000];
static int len(char *s) {
  int i = 0;
  while (s[i])
    i++;
  return i;
}
static int starts(char *a, char *b) {
  while (*b)
    if (*a++ != *b++)
      return 0;
  return 1;
}
static int has(char *a, char *b) {
  while (*a)
    if (starts(a++, b))
      return 1;
  return 0;
}
static void sendbuf(char *s, int n) {
  while (n > 0) {
    long r = call(__NR_sendto, fd, (L)s, n, 0x4000, 0, 0);
    if (r <= 0)
      return;
    s += r;
    n -= r;
  }
}
static void sendstr(char *s) { sendbuf(s, len(s)); }
static char *num(char *p, U n) {
  if (n > 9)
    p = num(p, n / 10);
  *p++ = '0' + n % 10;
  return p;
}
static volatile U *m[2];
#include "optical.h"
/* Dual overlay: command selects reuse bank. Read the entire result window. */
static int run(U n) {
  char *p = out;
  *p++ = '[';
  for (int k = 0; k < 2; k++) {
    volatile U *r = m[k];
    if (r[9] != 0x554d4102 || r[10] != k || (r[1] & 1))
      return 0;
  }
  for (int k = 0; k < 2; k++) {
    volatile U *r = m[k];
    U prev = r[12];
    r[0] = n;
    asm volatile("dsb sy" ::: "memory");
    int t = 10000000;
    while (!(r[1] & 6) && --t) {
    }
    if (!t || r[1] != 2 || r[11] != n || r[12] != prev + 1 || r[7] != 512)
      return 0;
    if (k)
      *p++ = ',';
    *p++ = '[';
    p = num(p, r[12]);
    for (int i = 2; i <= 8; i++) {
      *p++ = ',';
      p = num(p, r[i]);
    }
    for (U i = 0; i < 512; i++) {
      U x = r[512 + i], g = 0;
      for (U j = 0; j < 4; j++)
        g += (1 + 17 * (i / 128) + i % 128 + j) * (2 + i / 128 + j);
      if (x != g)
        return 0;
      *p++ = ',';
      p = num(p, x);
    }
    *p++ = ']';
  }
  *p++ = ']';
  *p = 0;
  return 1;
}
struct addr {
  unsigned short family, port;
  U ip, pad[2];
};
static struct addr local = {2, 0x8623, BOARD_ADDR, {0, 0}};
static char html[] =
#include "page.h"
    ;
static void request() {
  long sz = S(read, fd, buf, sizeof(buf) - 1);
  if (sz < 1)
    return;
  buf[sz] = 0;
  if (!has(buf, "\r\nHost: " HOST "\r\n"))
    return;
  char *ok = "HTTP/1.0 200 OK\r\nCache-Control: no-store\r\nX-Frame-Options: "
             "DENY\r\nContent-Type: ";
  if (starts(buf, "GET / HTTP/")) {
    sendstr(ok);
    sendstr("text/html; charset=utf-8\r\n\r\n");
    sendstr(html);
    return;
  }
  if (starts(buf, "GET /study HTTP/")) {
    int file = S(openat, -100, "ready.ipynb", 0);
    if (file < 0)
      return;
    sendstr(ok);
    sendstr("application/json\r\n\r\n");
    while ((sz = S(read, file, buf, sizeof buf)) > 0)
      sendbuf(buf, sz);
    S(close, file, 0, 0);
    return;
  }
  if ((starts(buf, "POST /optical HTTP/") || starts(buf, "POST /26 HTTP/") ||
       starts(buf, "POST /27 HTTP/")) &&
      has(buf, "\r\nOrigin: http://" HOST "\r\n") &&
      has(buf, "\r\nX-KD: live\r\n")) {
    if (buf[6] == 'o' ? optical() : run(buf[7] - '0' + 20)) {
      sendstr(ok);
      sendstr("application/json\r\n\r\n");
      sendstr(out);
      return;
    }
  }
  sendstr("HTTP/1.0 400 Bad Request\r\n\r\nCheck board");
}
void _start() {
  long file = S(openat, -100, "/dev/mem", 0x101002);
  if (file < 0)
    goto bad;
  for (int k = 0; k < 2; k++) {
    long a = call(__NR_mmap, 0, 4096, 3, 1, file, 0xa0000000UL + k * 4096);
    if (a < 0)
      goto bad;
    m[k] = (volatile U *)a;
    if (m[k][9] != 0x554d4102 || m[k][10] != k)
      goto bad;
  }
  S(close, file, 0, 0);
  reference();
  int s = S(socket, 2, 1, 0);
  int one = 1;
  call(__NR_setsockopt, s, 1, 2, (L)&one, 4, 0);
  if (s < 0 || S(bind, s, &local, 16) || S(listen, s, 4, 0))
    goto bad;
  S(write, 1, "KD240 ready\n", 12);
  for (;;) {
    struct addr peer;
    U size = 16;
    fd = S(accept, s, &peer, &size);
    if (fd < 0)
      break;
    long tv[2] = {3, 0};
    call(__NR_setsockopt, fd, 1, 20, (L)tv, 16, 0);
    call(__NR_setsockopt, fd, 1, 21, (L)tv, 16, 0);
    if (peer.ip == CLIENT_ADDR)
      request();
    S(close, fd, 0, 0);
  }
bad:
  S(write, 2, "Stopped\n", 8);
  S(exit, 1, 0, 0);
}
