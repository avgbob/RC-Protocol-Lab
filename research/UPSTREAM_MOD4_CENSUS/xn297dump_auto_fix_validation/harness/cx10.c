#define main harness_main
#include "harness.c"
#undef main
/* CX-10 4C D7 (#542): hop order 55-71-60-66, slot ~12,788 us, reference 55.
   Loop pass time swept so the Phase 3 window is ~7..11 hop cycles, start phase swept. */
int main(void){ int seq[]={55,71,60,66}; int runs=0, wrong=0, odd=0, cont=0; char ex[64]="";
  for(int a=0;a<20;a++) for(int b=0;b<21;b++){ scen_t s; scen_basic(&s,4,seq,12788,55);
    s.L_us = 3.5 + a*0.1; s.off_us = b*2435.7; loss_seed = 1234567ull*(a*31+b+1);
    res_t r=run(&s,0); runs++; odd+=r.timeouts_odd>0; cont+=r.contaminated>0;
    int ok = r.nprint>=4 && r.print_ch[1]==71 && r.print_ch[2]==60 && r.print_ch[3]==66;
    if(!ok){ wrong++; if(!ex[0]){ char*q=ex; for(int i=0;i<r.nprint;i++) q+=sprintf(q,"%s%d",i?"-":"",r.print_ch[i]); } } }
  printf("%-6s CX-10 sweep: %d runs, odd-count timeouts %d, contaminated %d, wrong summary %d%s%s\n", STR(VARIANT), runs, odd, cont, wrong, ex[0]?", e.g. ":"", ex);
  return 0; }
