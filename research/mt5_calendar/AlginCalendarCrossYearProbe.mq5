// ALGIN Category 30: bounded 2024-2026 cross-year UTC anchors, read-only.
// Every exported time is a RAW MT5 trade-server clock, not UTC.
#property description "Read-only MetaQuotes-Demo historical cross-year anchor probe"

#define ANCHOR_COUNT 20
#define BATCH_START 0
#define BATCH_END 5

bool ConnectedToExpectedDemo()
{
   return TerminalInfoInteger(TERMINAL_CONNECTED) &&
          AccountInfoInteger(ACCOUNT_LOGIN) == 5059642948 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO;
}

string CsvQuoted(string value)
{
   StringReplace(value, "\"", "\"\"");
   return "\"" + value + "\"";
}

void OnStart()
{
   // Each independently launched script requests five days at most. The
   // MetaQuotes calendar can return empty results after many calls in one run.
   if(BATCH_START < 0 || BATCH_START % 5 != 0 ||
      BATCH_END != BATCH_START + 5 || BATCH_END > ANCHOR_COUNT)
   {
      Print("MT5_CROSSYEAR_INVALID_BOUNDED_BATCH");
      return;
   }
   string outputCsv = StringFormat("algin_mt5_crossyear_batch_%d.csv", BATCH_START/5);
   string markerFile = StringFormat("algin_mt5_crossyear_batch_%d.complete", BATCH_START/5);
   if(FileIsExist(outputCsv, FILE_COMMON) || FileIsExist(markerFile, FILE_COMMON))
   {
      Print("MT5_CROSSYEAR_OUTPUT_ALREADY_EXISTS");
      return;
   }
   for(int attempt = 0; attempt < 60 && !IsStopped(); attempt++)
   {
      if(ConnectedToExpectedDemo()) break;
      Sleep(1500);
   }
   if(!ConnectedToExpectedDemo())
   {
      Print("MT5_CROSSYEAR_DEMO_NOT_CONNECTED");
      return;
   }

   // Official BLS 2024-2026: winter, before/after US spring DST, after
   // European spring DST, autumn, and post-autumn transition dates.
   // 2025 BLS releases include exceptional rescheduling; never invent dates.
   datetime dates[ANCHOR_COUNT] = {
      D'2024.01.05 00:00:00', D'2024.03.08 00:00:00',
      D'2024.03.12 00:00:00', D'2024.04.05 00:00:00',
      D'2024.10.04 00:00:00', D'2024.11.01 00:00:00',
      D'2024.11.13 00:00:00',
      D'2025.01.10 00:00:00', D'2025.03.07 00:00:00',
      D'2025.03.12 00:00:00', D'2025.04.04 00:00:00',
      D'2025.10.24 00:00:00', D'2025.11.20 00:00:00',
      D'2026.01.09 00:00:00', D'2026.03.06 00:00:00',
      D'2026.03.11 00:00:00', D'2026.04.03 00:00:00',
      D'2026.10.02 00:00:00', D'2026.11.06 00:00:00',
      D'2026.11.10 00:00:00'
   };
   string codes[ANCHOR_COUNT] = {
      "nonfarm-payrolls", "nonfarm-payrolls",
      "consumer-price-index-mm", "nonfarm-payrolls",
      "nonfarm-payrolls", "nonfarm-payrolls",
      "consumer-price-index-mm",
      "nonfarm-payrolls", "nonfarm-payrolls",
      "consumer-price-index-mm", "nonfarm-payrolls",
      "consumer-price-index-mm", "nonfarm-payrolls",
      "nonfarm-payrolls", "nonfarm-payrolls",
      "consumer-price-index-mm", "nonfarm-payrolls",
      "nonfarm-payrolls", "nonfarm-payrolls",
      "consumer-price-index-mm"
   };

   int output = FileOpen(outputCsv, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(output == INVALID_HANDLE)
   {
      Print("MT5_CROSSYEAR_OUTPUT_UNAVAILABLE");
      return;
   }
   bool ok = FileWriteString(output,
      "schema_version,window_server_date,source_currency,value_id,event_id,server_time,time_mode_code,event_code,event_name\r\n") > 0;
   for(int window = BATCH_START; window < BATCH_END; window++)
   {
      if(window > BATCH_START) Sleep(1000);
      MqlCalendarValue values[];
      ResetLastError();
      int count = CalendarValueHistory(values, dates[window], dates[window] + 86400, NULL, "USD");
      if(count <= 0)
      {
         PrintFormat("MT5_CROSSYEAR_QUERY_UNAVAILABLE index=%d day=%s count=%d error=%d",
                     window, TimeToString(dates[window], TIME_DATE), count, GetLastError());
         ok = false;
         continue;
      }
      int matches = 0;
      bool windowOk = true;
      for(int i = 0; i < ArraySize(values) && windowOk; i++)
      {
         MqlCalendarEvent event;
         ResetLastError();
         if(!CalendarEventById(values[i].event_id, event))
         {
            PrintFormat("MT5_CROSSYEAR_METADATA_UNAVAILABLE index=%d error=%d", window, GetLastError());
            windowOk = false;
            break;
         }
         if(event.event_code != codes[window]) continue;
         matches++;
         if((int)event.time_mode != 0)
         {
            PrintFormat("MT5_CROSSYEAR_ANCHOR_NOT_TIMED index=%d", window);
            windowOk = false;
            break;
         }
         string line = "1," + CsvQuoted(TimeToString(dates[window], TIME_DATE)) +
                       ",USD," + (string)values[i].id + "," + (string)values[i].event_id + "," +
                       CsvQuoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                       (string)((int)event.time_mode) + "," + CsvQuoted(event.event_code) + "," +
                       CsvQuoted(event.name) + "\r\n";
         if(FileWriteString(output, line) <= 0)
         {
            PrintFormat("MT5_CROSSYEAR_CSV_WRITE_FAILED index=%d", window);
            windowOk = false;
         }
      }
      PrintFormat("MT5_CROSSYEAR_WINDOW index=%d day=%s values=%d anchor_matches=%d",
                  window, TimeToString(dates[window], TIME_DATE), count, matches);
      if(matches != 1)
      {
         PrintFormat("MT5_CROSSYEAR_AMBIGUOUS_ANCHOR index=%d count=%d", window, matches);
         windowOk = false;
      }
      if(!windowOk) ok = false;
   }
   FileFlush(output);
   FileClose(output);
   if(!ok)
   {
      // Retain partial records for diagnosis, without a completion marker.
      Print("MT5_CROSSYEAR_INCOMPLETE_NO_MARKER_PARTIAL_DIAGNOSTIC_ONLY");
      return;
   }

   int marker = FileOpen(markerFile, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(marker == INVALID_HANDLE)
   {
      FileDelete(outputCsv, FILE_COMMON);
      Print("MT5_CROSSYEAR_MARKER_UNAVAILABLE");
      return;
   }
   uchar bytes[];
   int length = StringToCharArray("ALGIN_MT5_CROSSYEAR_BATCH_COMPLETE_V1\n", bytes, 0, -1, CP_UTF8);
   bool written = length > 1 && FileWriteArray(marker, bytes, 0, length-1) == length-1;
   FileFlush(marker);
   FileClose(marker);
   if(!written)
   {
      FileDelete(markerFile, FILE_COMMON);
      FileDelete(outputCsv, FILE_COMMON);
      Print("MT5_CROSSYEAR_MARKER_WRITE_FAILED");
      return;
   }
   PrintFormat("MT5_CROSSYEAR_BATCH_COMPLETE batch=%d windows=%d SERVER_TIME_ONLY",
               BATCH_START/5, BATCH_END-BATCH_START);
}
