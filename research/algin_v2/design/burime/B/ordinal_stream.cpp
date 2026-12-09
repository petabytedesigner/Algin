// Input must be the previously validated raw CSV, never an executable UTC feed.
// Fast lossless ordinal stream; preserve quote/flags text byte-for-byte.
#include <cstdio>
#include <cstdlib>
#include <cstring>
int main(){
 char line[512];long long prev=-1,t;unsigned long long ordinal=0;
 if(!fgets(line,sizeof line,stdin)||strncmp(line,"time_msc_raw,bid,ask,flags",25)!=0)return 2;
 puts("time_msc_raw,ordinal,bid,ask,flags");
 while(fgets(line,sizeof line,stdin)){
  char* e;t=strtoll(line,&e,10);if(*e!=','||t<0||t<prev)return 3;
  ordinal=t==prev?ordinal+1:0;prev=t;
  e[strcspn(e,"\r\n")]=0;
  printf("%lld,%llu%s\n",t,ordinal,e);
 }
 return ferror(stdin)||ferror(stdout)?4:0;
}
