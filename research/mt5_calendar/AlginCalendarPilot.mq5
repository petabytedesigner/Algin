// Category 30 MT5 calendar *research* exporter. No broker orders or trades.
// Time fields are RAW MT5 trade-server clocks, NOT UTC timestamps.
#property description "Read-only, bounded MT5 historical economic calendar pilot for ALGIN"

input datetime InpFromServer = D'2023.01.01 00:00:00';
input datetime InpToServer   = D'2023.02.01 00:00:00';

#define OUTPUT_CSV "algin_mt5_calendar_raw.csv"
#define COMPLETE_MARKER "algin_mt5_calendar.complete"

string CsvQuoted(string value)
{
   StringReplace(value, "\"", "\"\"");
   return "\"" + value + "\"";
}

bool WriteCurrency(const int handle, const string currency, MqlCalendarValue &values[])
{
   for(int i = 0; i < ArraySize(values); i++)
   {
      MqlCalendarEvent event;
      ResetLastError();
      if(!CalendarEventById(values[i].event_id, event))
      {
         PrintFormat("MT5_EVENT_METADATA_UNAVAILABLE currency=%s error=%d", currency, GetLastError());
         return false;
      }
      // Keep untimed/tentative events with their time_mode for downstream rejection.
      string line = "1," + currency + "," + (string)values[i].id + "," +
                    (string)values[i].event_id + "," +
                    CsvQuoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                    (string)((int)event.importance) + "," +
                    (string)((int)event.time_mode) + "," +
                    CsvQuoted(event.event_code) + "," + CsvQuoted(event.name) + "\r\n";
      if(FileWriteString(handle, line) <= 0)
      {
         Print("MT5_CALENDAR_CSV_WRITE_FAILED");
         return false;
      }
   }
   return true;
}

void OnStart()
{
   // Never overwrite an existing research export or accept an old marker.
   if(FileIsExist(OUTPUT_CSV, FILE_COMMON) || FileIsExist(COMPLETE_MARKER, FILE_COMMON))
   {
      Print("MT5_PILOT_OUTPUT_ALREADY_EXISTS");
      return;
   }
   // Pilot deliberately permits at most 32 days. Expand only after validation.
   if(InpToServer <= InpFromServer ||
      InpToServer - InpFromServer > 32 * 86400 ||
      InpFromServer < D'2023.01.01' || InpToServer > D'2026.12.01')
   {
      Print("MT5_PILOT_INVALID_BOUNDED_RANGE");
      return;
   }
   // MT5 can start its script before the asynchronous Demo login completes.
   // Bound the wait; never substitute another account or treat no connection
   // as no historical economic events.
   for(int attempt = 0; attempt < 60 && !IsStopped(); attempt++)
   {
      if(TerminalInfoInteger(TERMINAL_CONNECTED) &&
         AccountInfoInteger(ACCOUNT_LOGIN) == 5059642948 &&
         AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO)
         break;
      Sleep(1500);
   }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) ||
      AccountInfoInteger(ACCOUNT_LOGIN) != 5059642948 ||
      AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      PrintFormat("MT5_PILOT_EXPECTED_DEMO_ACCOUNT_NOT_CONNECTED connected=%d login_match=%d demo=%d",
                  (int)TerminalInfoInteger(TERMINAL_CONNECTED),
                  (int)(AccountInfoInteger(ACCOUNT_LOGIN) == 5059642948),
                  (int)(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO));
      return;
   }

   MqlCalendarValue usd[], eur[];
   ResetLastError();
   int usd_count = CalendarValueHistory(usd, InpFromServer, InpToServer, NULL, "USD");
   if(usd_count <= 0)
   {
      PrintFormat("MT5_PILOT_USD_CALENDAR_UNAVAILABLE error=%d", GetLastError());
      return;
   }
   ResetLastError();
   int eur_count = CalendarValueHistory(eur, InpFromServer, InpToServer, NULL, "EUR");
   if(eur_count <= 0)
   {
      PrintFormat("MT5_PILOT_EUR_CALENDAR_UNAVAILABLE error=%d", GetLastError());
      return;
   }

   // Only a complete run may emit the sentinel; stale output must not pass.
   int handle = FileOpen(OUTPUT_CSV, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
   {
      PrintFormat("MT5_PILOT_OUTPUT_UNAVAILABLE error=%d", GetLastError());
      return;
   }
   bool ok = FileWriteString(handle,
      "schema_version,source_currency,value_id,event_id,server_time,importance_code,time_mode_code,event_code,event_name\r\n") > 0;
   if(ok) ok = WriteCurrency(handle, "USD", usd);
   if(ok) ok = WriteCurrency(handle, "EUR", eur);
   FileFlush(handle);
   FileClose(handle);
   if(!ok)
   {
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_PILOT_PARTIAL_EXPORT_REJECTED");
      return;
   }

   // Binary output avoids a text-file BOM/newline conversion in the evidence
   // sentinel; the Python validator requires exact bytes.
   int marker = FileOpen(COMPLETE_MARKER, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(marker == INVALID_HANDLE)
   {
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_PILOT_COMPLETION_MARKER_UNAVAILABLE");
      return;
   }
   uchar markerBytes[];
   int markerLength = StringToCharArray("ALGIN_MT5_CALENDAR_EXPORT_COMPLETE_V1\n",
                                        markerBytes, 0, -1, CP_UTF8);
   bool markerWritten = markerLength > 1 &&
                        FileWriteArray(marker, markerBytes, 0, markerLength-1) == markerLength-1;
   FileFlush(marker);
   FileClose(marker);
   if(!markerWritten)
   {
      FileDelete(COMPLETE_MARKER, FILE_COMMON);
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_PILOT_COMPLETION_MARKER_WRITE_FAILED");
      return;
   }
   PrintFormat("MT5_PILOT_COMPLETE USD=%d EUR=%d SERVER_TIME_ONLY UTC_NOT_ATTESTED",
               usd_count, eur_count);
}
