#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <climits>
using L=long long;
L price(char*&p){L v=0;int f=0;while(*p>='0'&&*p<='9')v=v*10+*p++-'0';if(*p++!='.')exit(3);while(*p>='0'&&*p<='9'){v=v*10+*p++-'0';f++;}if(f>8||*p++!=',')exit(4);while(f++<8)v*=10;return v;}
int main(){char s[512];if(!fgets(s,sizeof s,stdin)||strncmp(s,"time_msc_raw,bid,ask,flags",26))return 2;L key=-1,n=0,z=0,o=0,h=0,l=0,c=0,first=0,last=0,prev=-1,maxgap=0;auto emit=[&](){if(n)printf("%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",key,o,h,l,c,n,z,first,last,maxgap);};while(fgets(s,sizeof s,stdin)){char*p;L t=strtoll(s,&p,10);if(*p++!=','||t<prev)return 5;L b=price(p),a=price(p);if(b<=0||a<b)return 6;L m=a+b,k=t/900000*900000;if(k!=key){emit();key=k;n=z=maxgap=0;o=h=l=m;first=t;}else maxgap=std::max(maxgap,t-last);h=std::max(h,m);l=std::min(l,m);c=m;n++;z+=a==b;last=prev=t;}emit();}
