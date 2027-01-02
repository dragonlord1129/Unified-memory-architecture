#include "Vstream_top.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>
using U = uint32_t;
using Vec = std::vector<U>;

static U load(U reg, U off) {return (off<<20) | (1<<15) | (2<<12) | (reg<<7) | 3;}
static U store(U reg, U off) {return (reg<<20) | (1<<15) | (2<<12) | (off<<7) | 0x23;}
static U initial(U i) {return (i*i*13 + 97*i + 241) % 65521;}
static void check(bool x) {if(!x) throw std::runtime_error("PicoRV32 fixture check failed");}

static void run(U n, U b, U p, U poll, U split, U spacing, U r) {
    // Unrolled RV32I program. Both implementations do identical scalar work.
    Vec rom={0x000100b7,0x00000113,store(0,16)}; // x1=0x10000, x2=0, marker
    auto sync=[&](){
        rom.push_back(load(4,4)); // lw x4,4(x1)
        if(poll) rom.push_back(0xfe021ee3); // bne x4,x0,-4
    };
    if(split) {rom.push_back(store(0,0)); sync();}
    U sum=0;
    Vec signal;
    for(U i=0;i<n;i++) signal.push_back(initial(i));
    const Vec weights=(p==4 ? Vec{1,3,2,4} : Vec{2,1,4,3,5});
    for(U k=0;k<r;k++) {
        rom.push_back(store(0,8)); // launch
        for(U j=0;j<b*weights.at(k%p);j++){
            rom.push_back(load(3,512+4*j));
            rom.push_back(0x00310133); // add x2,x2,x3
            sum+=initial(128+j);
        }
        sync();
        Vec next(n);
        for(U i=0;i<n;i++)
            next[i]=(signal[i]+(i?2*signal[i-1]:0)+(i>1?signal[i-2]:0)+2)/4;
        signal.swap(next);
    }
    if(split) {rom.push_back(store(0,12)); sync();}
    rom.push_back(store(2,20)); // marker and checksum
    rom.push_back(0x0000006f); // spin
    Vstream_top d;
    d.n=n; d.spacing=spacing; d.poll=poll; d.split=split;
    d.resetn=0;
    for(U i=0;i<512;i++) {
        d.index=i; d.preload=(i<256 ? initial(i) : 0xdeadbeef);
        d.clk=0; d.eval(); d.clk=1; d.eval();
    }
    d.resetn=1;
    U start=0,elapsed=0;
    for(U t=1;t<200000;t++){
        d.clk=0; d.eval();
        d.insn=d.pc/4<rom.size()?rom[d.pc/4]:0; d.eval();
        check(!d.trap);
        if(d.begin_job) {check(!start);start=t;}
        if(d.end_job) {
            check(start && !d.busy && d.check_sum==sum);
            elapsed=t-start;break;
        }
        d.clk=1;d.eval();
    }
    check(elapsed && d.launches==r && d.copied==split*2*n);
    for(U i=0;i<n;i++){
        d.index=i+(!split && (r&1) ? 256:0); d.eval();
        check(d.debug_word==signal[i]);
    }
    d.final();
    std::cout<<n<<','<<b<<','<<p<<','<<poll<<','<<split<<','<<spacing<<','<<r<<','
             <<elapsed<<','<<d.conflicts<<','<<d.copied<<','<<sum<<'\n';
}
int main(int argc,char**argv){
    Verilated::commandArgs(argc,argv);
    std::cout<<"words,base,period,poll,split,spacing,R,cycles,conflicts,copied,checksum\n";
    for(U n : {32,64,96}) for(U b : {2,4,8}) for(U p : {4,5}) for(U poll : {0,1})
        for(U spacing : {0,1,3}){
            for(U r=2;r<=(p==4?7:13);r++)run(n,b,p,poll,spacing!=0,spacing,r);
            for(U r : {14,17,21,26,32,41,53,68,81})run(n,b,p,poll,spacing!=0,spacing,r);
        }
}
