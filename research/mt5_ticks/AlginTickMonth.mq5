#property strict
#define EXPORT_START D'2023.01.01 00:00:00'
#define EXPORT_END D'2023.02.01 00:00:00'
void OnStart()
{
   for(int i=0;i<60 && !TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(1000);
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO || !TerminalInfoInteger(TERMINAL_CONNECTED)) return;
   if(!SymbolSelect("EURUSD",true)) return;
   int f=FileOpen("algin_tick_month.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   int w=FileOpen("algin_tick_days.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(f==INVALID_HANDLE || w==INVALID_HANDLE) return;
   FileWrite(f,"time_msc_raw","bid","ask","flags");
   FileWrite(w,"start_msc","end_msc","rows");
   long total=0;
   for(datetime d=EXPORT_START;d<EXPORT_END;d+=86400)
   {
      ulong lo=(ulong)d*1000, hi=(ulong)(d+86400)*1000;
      MqlTick ticks[];
      ResetLastError();
      int count=CopyTicksRange("EURUSD",ticks,COPY_TICKS_INFO,lo,hi-1);
      int err=GetLastError();
      if(count<0 || err!=0) { Print("TICK_MONTH_COPY_FAILED ",d," ",count," ",err); FileClose(f); FileClose(w); return; }
      for(int i=0;i<count;i++)
      {
         if(ticks[i].time_msc<(long)lo || ticks[i].time_msc>=(long)hi ||
            FileWrite(f,ticks[i].time_msc,DoubleToString(ticks[i].bid,8),DoubleToString(ticks[i].ask,8),ticks[i].flags)==0)
         { FileClose(f); FileClose(w); return; }
      }
      FileWrite(w,lo,hi,count); total+=count;
      FileFlush(f); FileFlush(w);
   }
   FileClose(f); FileClose(w);
   if(total<=0) return;
   int m=FileOpen("algin_tick_month.complete",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(m!=INVALID_HANDLE) { FileWriteString(m,IntegerToString(total)); FileClose(m); }
}
