#property strict
void OnStart()
{
   for(int i=0;i<60 && !TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(1000);
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO || !TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("TICK_PILOT_NOT_CONNECTED_DEMO"); return;
   }
   string symbol="EURUSD";
   if(!SymbolSelect(symbol,true)) { Print("TICK_PILOT_SYMBOL"); return; }
   ulong start=(ulong)D'2023.01.03 00:00:00'*1000;
   ulong end=(ulong)D'2023.01.04 00:00:00'*1000;
   MqlTick ticks[];
   ResetLastError();
   int count=CopyTicksRange(symbol,ticks,COPY_TICKS_INFO,start,end-1);
   int err=GetLastError();
   if(count<=0 || err!=0) { Print("TICK_PILOT_COPY_FAILED ",count," ",err); return; }
   int f=FileOpen("algin_tick_pilot.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(f==INVALID_HANDLE) return;
   FileWrite(f,"time_msc_raw","bid","ask","flags");
   for(int i=0;i<count;i++)
   {
      if(FileWrite(f,ticks[i].time_msc,DoubleToString(ticks[i].bid,8),DoubleToString(ticks[i].ask,8),ticks[i].flags)==0)
      { FileClose(f); return; }
   }
   FileFlush(f); FileClose(f);
   int marker=FileOpen("algin_tick_pilot.complete",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(marker==INVALID_HANDLE) return;
   FileWriteString(marker,IntegerToString(count)); FileClose(marker);
}
