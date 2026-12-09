#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <map>
#include <limits>
using LL=long long;
struct F {LL total=0,zero=0,zero_enter=0,zero_exit=0,bid_changed=0,ask_changed=0,bid_flag_missing=0,ask_flag_missing=0;};
struct B {LL count=0,positive=0,zero=0; double close=0;};
int main(){
 char line[512];if(!fgets(line,sizeof line,stdin)||strncmp(line,"time_msc_raw,bid,ask,flags",26))return 2;
 LL p=-1,t,n=0,z=0,run=0,maxrun=0,nruns=0,run_start=0,maxrun_ms=0,first=-1,zero_first=-1,zero_last=-1;
 LL ties=0,diff=0,maxgap=0,ngap=0; bool prev_zero=false;double pb=0,pa=0;std::map<int,F> flags; std::map<LL,B> bars;std::map<LL,LL> days;
 while(fgets(line,sizeof line,stdin)){
  char* e; t=strtoll(line,&e,10);if(*e!=',')return 3;
  double b=strtod(e+1,&e);if(*e!=',')return 3;
  double a=strtod(e+1,&e);if(*e!=',')return 3;
  long f=strtol(e+1,&e,10);if((*e!='\r'&&*e!='\n'&&*e!=0)||t<p||!std::isfinite(b)||!std::isfinite(a)||b<=0||a<b||f<0||f>65535)return 4;
  bool zero=a==b; auto& ff=flags[(int)f];ff.total++;ff.zero+=zero;
  if(n){if(t==p){ties++;diff+=(b!=pb||a!=pa);} if(t-p>maxgap)maxgap=t-p;if(t-p>=900000){ngap++;printf("G,%lld,%lld\n",p,t);}
    if(b!=pb){ff.bid_changed++;ff.bid_flag_missing+=!(f&2);} if(a!=pa){ff.ask_changed++;ff.ask_flag_missing+=!(f&4);}
    ff.zero_enter+=(!prev_zero&&zero);ff.zero_exit+=(prev_zero&&!zero);
  }
  if(zero){z++;if(zero_first<0)zero_first=t;zero_last=t;if(!run){run_start=t;nruns++;}run++;if(run>maxrun)maxrun=run;if(t-run_start>maxrun_ms)maxrun_ms=t-run_start;}
  else run=0;
  auto& bb=bars[t/900000*900000];bb.count++;bb.zero+=zero;bb.positive+=!zero;bb.close=(a+b)/2;days[t/86400000*86400000]++;
  if(n==0)first=t;n++;p=t;pb=b;pa=a;prev_zero=zero;
 }
 for(auto& [k,v]:flags)printf("F,%d,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",k,v.total,v.zero,v.zero_enter,v.zero_exit,v.bid_changed,v.ask_changed,v.bid_flag_missing,v.ask_flag_missing);
 for(auto& [k,v]:bars)printf("B,%lld,%lld,%lld,%lld,%.8f\n",k,v.count,v.positive,v.zero,v.close);
 for(auto& [k,v]:days)printf("D,%lld,%lld\n",k,v);
 printf("S,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",n,z,nruns,maxrun,maxrun_ms,zero_first,zero_last,first,p,ties,diff,maxgap);
 return 0;
}
