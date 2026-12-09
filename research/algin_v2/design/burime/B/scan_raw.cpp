#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <map>
int main(){char line[512]; if(!fgets(line,sizeof line,stdin)) return 2; long long p=-1,t,n=0,ties=0,diff=0,zeros=0,first=0,maxgap=0,gaps=0,bar=-1; double b,a,pb=0,pa=0,close=0; int f; std::map<long long,long long> days;
while(fgets(line,sizeof line,stdin)){char *s=line,*e; t=strtoll(s,&e,10); if(*e!=',')return 3; b=strtod(e+1,&e); if(*e!=',')return 3; a=strtod(e+1,&e); if(*e!=',')return 3; f=strtol(e+1,&e,10); if((*e!='\r'&&*e!='\n'&&*e!=0)||t<p||!std::isfinite(b)||!std::isfinite(a)||b<=0||a<b)return 4;
if(!n)first=t; n++; days[t/86400000*86400000]++; if(a==b)zeros++; if(t==p){ties++; if(b!=pb||a!=pa){diff++; if(diff==1)printf("T,%lld,%.8f,%.8f,%.8f,%.8f\n",t,pb,pa,b,a);}} if(p>=0&&t-p>maxgap)maxgap=t-p; if(p>=0&&t-p>=900000){gaps++; printf("G,%lld,%lld\n",p,t);} long long k=t/900000*900000; if(k!=bar){if(bar>=0)printf("B,%lld,%.8f\n",bar,close);bar=k;} close=(b+a)/2;p=t;pb=b;pa=a;}
if(n)printf("B,%lld,%.8f\n",bar,close);for(auto x:days)printf("D,%lld,%lld\n",x.first,x.second);printf("S,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",n,ties,diff,zeros,first,p,maxgap,gaps);
}
