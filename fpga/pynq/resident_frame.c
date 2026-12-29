// A single ARM call owns an entire frame. Keep unchanged input words in PL SRAM.
// This is AXI4-Lite MMIO, not a DMA engine. Only use with the optical overlay.
#include <stdint.h>
#include <limits.h>

int run_frame(volatile uint32_t *ip, int bank, const int64_t *x,
              const int64_t *h, int64_t *y, uint32_t *writes, int grouped) {
    uint16_t resident[540];
    uint32_t seq = ip[12];
    *writes = 0;
    if ((ip[1] & 1) || ip[9] != 0x554d4103 || (bank != 26 && bank != 27))
        return -1;
    for (int i=0; i<1024; ++i) y[i]=0;
    // The input window depends only on block+tap. Group equal windows
    // together, changing just the coefficients between output blocks.
    for (int row=0; row<(grouped ? 896 : 512); row+=grouped ? 4 : 128) {
        for (int col=0; col<512; col+=grouped ? 128 : 4) {
            int block=grouped ? col : row;
            int tap=grouped ? row-col : col;
            if (tap<0 || tap>=512) continue;
            for (int job=0; job<4; ++job) {
                const int64_t *v = x + (job&1)*1023 + block + tap;
                const int64_t *g = h + ((job==1 || job==2) ? 512 : 0);
                for (int i=0; i<135; ++i) {
                    int idx=job*135+i;
                    uint16_t word = i<131 ? v[i] : g[511-tap-(i-131)];
                    if ((!block && !tap) || resident[idx]!=word) {
                        ip[256+idx]=word;
                        resident[idx]=word;
                        ++*writes;
                    }
                }
            }
            ip[0]=bank;
            uint32_t status=1;
            for (int poll=0; poll<1000000 && !(status & 6); ++poll)
                status=ip[1];
            if (status!=2 || ip[12]!=++seq || ip[11]!=(uint32_t)bank || ip[7]!=512)
                return -2;
            for (int i=0; i<512; ++i) {
                uint32_t word=ip[512+i];
                if (word>UINT16_MAX) return -3;
                int32_t value=(int16_t)word;
                y[block+i%128+(i>=256 ? 512 : 0)] += (i>=128 && i<256) ? -value : value;
            }
        }
    }
    return 0;
}
