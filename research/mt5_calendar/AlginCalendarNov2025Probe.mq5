// ALGIN Category 30: one-off read-only investigation of the November 2025
// calendar server-clock discrepancy. Never interpret raw timestamps as UTC.
#property description "ALGIN read-only five-date BLS November 2025 audit"

#define ANCHOR_COUNT 5

bool ExpectedDemo()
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
   const string csvName = "algin_mt5_nov2025_anchors.csv";
   const string candidateName = "algin_mt5_dec18_cpi_candidates.csv";
   const string markerName = "algin_mt5_nov2025_anchors.complete";
   if(FileIsExist(csvName, FILE_COMMON) || FileIsExist(candidateName, FILE_COMMON) ||
      FileIsExist(markerName, FILE_COMMON))
   {
      Print("MT5_NOV2025_STALE_OUTPUT_REFUSED");
      return;
   }
   for(int n = 0; n < 60 && !IsStopped(); n++)
   {
      if(ExpectedDemo()) break;
      Sleep(1500);
   }
   if(!ExpectedDemo())
   {
      Print("MT5_NOV2025_EXPECTED_DEMO_UNAVAILABLE");
      return;
   }

   // Exact dates confirmed against the BLS 2025 archived release calendar.
   // This bounded sample contrasts pre-shutdown, rescheduled and later news.
   datetime days[ANCHOR_COUNT] = {
      D'2025.10.24 00:00:00', D'2025.11.20 00:00:00',
      D'2025.11.25 00:00:00', D'2025.12.16 00:00:00',
      D'2025.12.18 00:00:00'
   };
   string codes[ANCHOR_COUNT] = {
      "consumer-price-index-mm", "nonfarm-payrolls",
      "producer-price-index-mm", "nonfarm-payrolls",
      "consumer-price-index-mm"
   };

   int csv = FileOpen(csvName, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(csv == INVALID_HANDLE)
   {
      Print("MT5_NOV2025_CSV_UNAVAILABLE");
      return;
   }
   int candidates = FileOpen(candidateName, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(candidates == INVALID_HANDLE)
   {
      FileClose(csv);
      FileDelete(csvName, FILE_COMMON);
      Print("MT5_NOV2025_CPI_CANDIDATE_FILE_UNAVAILABLE");
      return;
   }
   bool complete = FileWriteString(csv,
      "schema_version,window_server_date,source_currency,value_id,event_id,server_time,time_mode_code,event_code,event_name,anchor_status,source_day_event_codes\r\n") > 0;
   complete = (FileWriteString(candidates,
      "schema_version,window_server_date,source_currency,value_id,event_id,server_time,time_mode_code,event_code,event_name\r\n") > 0) && complete;
   int candidateCount = 0;
   for(int day = 0; day < ANCHOR_COUNT; day++)
   {
      if(day > 0) Sleep(1000);
      MqlCalendarValue values[];
      ResetLastError();
      int count = CalendarValueHistory(values, days[day], days[day] + 86400, NULL, "USD");
      if(count <= 0)
      {
         PrintFormat("MT5_NOV2025_DAY_UNAVAILABLE index=%d values=%d error=%d",
                     day, count, GetLastError());
         complete = false;
         continue;
      }
      int matches = 0;
      bool dayOk = true;
      string dayCodes = "";
      for(int i = 0; i < ArraySize(values); i++)
      {
         MqlCalendarEvent event;
         ResetLastError();
         if(!CalendarEventById(values[i].event_id, event))
         {
            PrintFormat("MT5_NOV2025_METADATA_UNAVAILABLE index=%d error=%d", day, GetLastError());
            dayOk = false;
            break;
         }
         if(day == 4)
         {
            if(StringFind(event.event_code, ";") >= 0 || StringLen(dayCodes) > 5500)
            {
               Print("MT5_NOV2025_EVENT_CODE_INVENTORY_INVALID");
               dayOk = false;
               break;
            }
            if(StringLen(dayCodes) > 0) dayCodes += ";";
            dayCodes += event.event_code;
            if(StringFind(event.event_code, "consumer-price") >= 0 ||
               StringFind(event.event_code, "cpi") >= 0)
            {
               string detail = "1," + CsvQuoted(TimeToString(days[day], TIME_DATE)) +
                               ",USD," + (string)values[i].id + "," +
                               (string)values[i].event_id + "," +
                               CsvQuoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                               (string)((int)event.time_mode) + "," +
                               CsvQuoted(event.event_code) + "," + CsvQuoted(event.name) + "\r\n";
               if(FileWriteString(candidates, detail) <= 0) dayOk = false;
               candidateCount++;
            }
         }
         if(event.event_code != codes[day]) continue;
         matches++;
         if((int)event.time_mode != 0)
         {
            PrintFormat("MT5_NOV2025_ANCHOR_NOT_TIMED index=%d", day);
            dayOk = false;
            break;
         }
         string line = "1," + CsvQuoted(TimeToString(days[day], TIME_DATE)) +
                       ",USD," + (string)values[i].id + "," + (string)values[i].event_id + "," +
                       CsvQuoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                       (string)((int)event.time_mode) + "," + CsvQuoted(event.event_code) + "," +
                       CsvQuoted(event.name) + ",FOUND,\r\n";
         if(FileWriteString(csv, line) <= 0) dayOk = false;
      }
      if(matches == 0 && dayOk)
      {
         // This is negative evidence about the *requested code* in a
         // nonempty, fully inspected day, NOT a fabricated zero-news event.
         string absent = "1," + CsvQuoted(TimeToString(days[day], TIME_DATE)) +
                         ",USD,,,,," + CsvQuoted(codes[day]) + ",,CODE_ABSENT," +
                         CsvQuoted(dayCodes) + "\r\n";
         if(FileWriteString(csv, absent) <= 0) dayOk = false;
         PrintFormat("MT5_NOV2025_EXPECTED_CODE_ABSENT index=%d code=%s", day, codes[day]);
      }
      PrintFormat("MT5_NOV2025_DAY index=%d values=%d anchor_matches=%d", day, count, matches);
      if(matches > 1 || !dayOk) complete = false;
   }
   FileFlush(csv);
   FileClose(csv);
   FileFlush(candidates);
   FileClose(candidates);
   if(candidateCount <= 0)
   {
      Print("MT5_NOV2025_CPI_CANDIDATE_INVENTORY_EMPTY");
      complete = false;
   }
   if(!complete)
   {
      Print("MT5_NOV2025_INCOMPLETE_PARTIAL_UNVERIFIED");
      return;
   }
   int marker = FileOpen(markerName, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(marker == INVALID_HANDLE)
   {
      FileDelete(csvName, FILE_COMMON);
      FileDelete(candidateName, FILE_COMMON);
      Print("MT5_NOV2025_MARKER_UNAVAILABLE");
      return;
   }
   uchar bytes[];
   int count = StringToCharArray("ALGIN_MT5_NOV2025_COMPLETE_V1\n", bytes, 0, -1, CP_UTF8);
   bool written = count > 1 && FileWriteArray(marker, bytes, 0, count-1) == count-1;
   FileFlush(marker);
   FileClose(marker);
   if(!written)
   {
      FileDelete(markerName, FILE_COMMON);
      FileDelete(csvName, FILE_COMMON);
      FileDelete(candidateName, FILE_COMMON);
      Print("MT5_NOV2025_MARKER_WRITE_FAILED");
      return;
   }
   PrintFormat("MT5_NOV2025_FIVE_DAY_QUERIES_COMPLETE CPI_CANDIDATES=%d SERVER_CLOCK_ONLY",
               candidateCount);
}
