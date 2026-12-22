#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define NRF24L01_INSTALLED
enum {XN297_NRF,XN297_CC2500};
static uint16_t crc,crc16_polynomial=0x1021; static uint32_t xn297_lfsr; static bool xn297_scramble_enabled=true,xn297_crc=true; static uint8_t xn297_rf=XN297_NRF,xn297_addr_len=5,xn297_tx_addr[5],xn297_rx_addr[5];
static uint8_t air[64]; static int air_len;
static void NRF24L01_ReadPayload(uint8_t*d,uint8_t n){for(int i=0;i<n;i++)d[i]=air[i];}
static void XN297_SendPayload(uint8_t*m,uint8_t n){air_len=n-5;memset(air,0,64);memcpy(air,m+5,air_len);}
#include "util.inc"
#include INC
static void addr(){static const uint8_t a[5]={0xC7,0x95,0x3C,0xBB,0xA5};memcpy(xn297_tx_addr,a,5);XN297_scramble_init();for(int i=5;i--;)xn297_rx_addr[i]=a[i]^XN297_scramble_byte();}
static void forcepcf(int p){ // set decoded PCF length, keep everything else
  crc=0xffff;XN297_scramble_init();for(int i=0;i<5;i++)XN297_scramble_byte();air[0]=(uint8_t)(p<<1)^XN297_scramble_byte();}
int main(int c,char**v){addr();uint8_t m[64],p[32];const char*t=v[1];
 for(int i=0;i<32;i++)p[i]=0x31+i*17;
 if(!strcmp(t,"frame")){int n=atoi(v[2]),l=atoi(v[3]);XN297_WriteEnhancedPayload(p,n,0);memset(m,0xEE,64);int r=XN297_ReadEnhancedPayload(m,l);printf("ret %d msg[len] %s\n",r,m[l]==0xEE?"untouched":"WRITTEN");}
 if(!strcmp(t,"pcf")){XN297_WriteEnhancedPayload(p,8,0);forcepcf(atoi(v[2]));printf("ret %d\n",XN297_ReadEnhancedPayload(m,atoi(v[3])));}
 if(!strcmp(t,"omp")){uint8_t good[16]={1,0,0x98,0x2C,3,0x19,0x19,0xF0,0x49,2};XN297_WriteEnhancedPayload(good,16,0);forcepcf(17);memset(m,0,64);m[0]=1;m[2]=0x11;m[3]=0x22;int r=XN297_ReadEnhancedPayload(m,16);printf("ret %d packet_in %02X %02X %02X %02X (sent 01 00 98 2C, previous 01 00 11 22)\n",r,m[0],m[1],m[2],m[3]);}
 if(!strcmp(t,"fit")){srand(7);unsigned long h=5381;long k=0,ok=0;for(int l=0;l<=26;l++)for(int n=0;n<=l;n++)for(int q=0;q<200;q++){int w=n>22?22:n;for(int i=0;i<w;i++)p[i]=rand();XN297_WriteEnhancedPayload(p,w,0);if(q&1)air[1+rand()%(w+3)]^=1<<(rand()%8);memset(m,0xEE,64);int r=XN297_ReadEnhancedPayload(m,l);if(!(q&1)&&(r!=w||memcmp(m,p,w)))puts("BAD roundtrip");ok+=r!=255;h=h*33+r;for(int i=0;i<64;i++)h=h*33+m[i];k++;}printf("cases %ld accepted %ld hash %lx\n",k,ok,h);}
 if(!strcmp(t,"over")){long k=0,acc=0,wr=0;for(int l=0;l<=26;l++)for(int s=l+1;s<=127;s++){XN297_WriteEnhancedPayload(p,20,0);forcepcf(s);memset(m,0xEE,64);int r=XN297_ReadEnhancedPayload(m,l);k++;acc+=r!=255;for(int i=l;i<64;i++)if(m[i]!=0xEE){wr++;break;}}printf("oversize cases %ld accepted %ld wrote-past-len %ld\n",k,acc,wr);}
}
