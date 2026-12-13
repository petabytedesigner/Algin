// Category 30: bounded, read-only historical DST anchor probe for ALGIN.
// Times in this raw file are MT5 trade-server clocks, NOT UTC.
#property description "Read-only MT5 2023 cross-DST official-anchor research"

#define OUTPUT_CSV "algin_mt5_dst_anchors_2023.csv"
#define COMPLETE_MARKER "algin_mt5_dst_anchors_2023.complete"
#define ANCHOR_COUNT 8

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
   if(FileIsExist(OUTPUT_CSV, FILE_COMMON) || FileIsExist(COMPLETE_MARKER, FILE_COMMON))
   {
      Print("MT5_DST_PILOT_OUTPUT_ALREADY_EXISTS");
      return;
   }
   for(int attempt = 0; attempt < 60 && !IsStopped(); attempt++)
   {
      if(ConnectedToExpectedDemo()) break;
      Sleep(1500);
   }
   if(!ConnectedToExpectedDemo())
   {
      Print("MT5_DST_PILOT_DEMO_NOT_CONNECTED");
      return;
   }

   // Before US DST, US/EU mismatch, after EU DST, then autumn transitions.
   // Each read is for ONE bounded trade-server day, not a bulk history query.
   datetime dates[ANCHOR_COUNT] = {
      D'2023.03.10 00:00:00', D'2023.03.14 00:00:00',
      D'2023.03.15 00:00:00', D'2023.04.07 00:00:00',
      D'2023.10.06 00:00:00', D'2023.10.12 00:00:00',
      D'2023.11.03 00:00:00', D'2023.11.14 00:00:00'
   };
   string codes[ANCHOR_COUNT] = {
      "nonfarm-payrolls", "consumer-price-index-mm",
      "producer-price-index-mm", "nonfarm-payrolls",
      "nonfarm-payrolls", "consumer-price-index-mm",
      "nonfarm-payrolls", "consumer-price-index-mm"
   };

   int output = FileOpen(OUTPUT_CSV, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(output == INVALID_HANDLE)
   {
      Print("MT5_DST_PILOT_CSV_UNAVAILABLE");
      return;
   }
   bool ok = FileWriteString(output,
      "schema_version,window_server_date,source_currency,value_id,event_id,server_time,time_mode_code,event_code,event_name\r\n") > 0;
   for(int window = 0; window < ANCHOR_COUNT && ok; window++)
   {
      MqlCalendarValue values[];
      ResetLastError();
      int count = CalendarValueHistory(values, dates[window], dates[window] + 86400, NULL, "USD");
      if(count <= 0)
      {
         PrintFormat("MT5_DST_PILOT_WINDOW_UNAVAILABLE window=%d error=%d", window, GetLastError());
         ok = false;
         break;
      }
      int matches = 0;
      for(int i = 0; i < ArraySize(values) && ok; i++)
      {
         MqlCalendarEvent event;
         ResetLastError();
         if(!CalendarEventById(values[i].event_id, event))
         {
            PrintFormat("MT5_DST_PILOT_METADATA_UNAVAILABLE window=%d error=%d", window, GetLastError());
            ok = false;
            break;
         }
         if(event.event_code != codes[window]) continue;
         matches++;
         if((int)event.time_mode != 0)
         {
            PrintFormat("MT5_DST_PILOT_ANCHOR_TIME_NOT_EXACT window=%d", window);
            ok = false;
            break;
         }
         string line = "1," + CsvQuoted(TimeToString(dates[window], TIME_DATE)) +
                       ",USD," + (string)values[i].id + "," + (string)values[i].event_id + "," +
                       CsvQuoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                       (string)((int)event.time_mode) + "," + CsvQuoted(event.event_code) + "," +
                       CsvQuoted(event.name) + "\r\n";
         if(FileWriteString(output, line) <= 0)
         {
            PrintFormat("MT5_DST_PILOT_WRITE_FAILED window=%d", window);
            ok = false;
         }
      }
      if(matches != 1)
      {
         PrintFormat("MT5_DST_PILOT_AMBIGUOUS_ANCHOR window=%d matches=%d", window, matches);
         ok = false;
      }
   }
   FileFlush(output);
   FileClose(output);
   if(!ok)
   {
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_DST_PILOT_INCOMPLETE_NO_MARKER");
      return;
   }

   int marker = FileOpen(COMPLETE_MARKER, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(marker == INVALID_HANDLE)
   {
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_DST_PILOT_MARKER_UNAVAILABLE");
      return;
   }
   uchar bytes[];
   int length = StringToCharArray("ALGIN_MT5_DST_ANCHORS_COMPLETE_V1\n", bytes, 0, -1, CP_UTF8);
   bool written = length > 1 && FileWriteArray(marker, bytes, 0, length-1) == length-1;
   FileFlush(marker);
   FileClose(marker);
   if(!written)
   {
      FileDelete(COMPLETE_MARKER, FILE_COMMON);
      FileDelete(OUTPUT_CSV, FILE_COMMON);
      Print("MT5_DST_PILOT_MARKER_WRITE_FAILED");
      return;
   }
   PrintFormat("MT5_DST_PILOT_COMPLETE windows=%d SERVER_TIME_ONLY UTC_NOT_ATTESTED", ANCHOR_COUNT);
}
