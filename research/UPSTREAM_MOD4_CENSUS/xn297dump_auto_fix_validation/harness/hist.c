#define main harness_main
#include "harness.c"
#undef main
int main(void){ FILE*f=fopen("hist_tables.txt","r"); int n;
  while(fscanf(f,"%d",&n)==1){ uint32_t tab[64]; for(int i=0;i<n;i++){unsigned long v; fscanf(f,"%lu",&v); tab[i]=(uint32_t)v;}
    summary_only(n,tab); for(int i=0;i<sum_n;i++) printf("%d ",sum_ch[i]); printf("| %d\n", omitted_at_free); }
  return 0;}
