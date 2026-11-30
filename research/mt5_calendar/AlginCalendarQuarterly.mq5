// Category 30: quarterly, read-only historical MT5 calendar collection.
// IMPORTANT: All exported clocks are MT5 trade-server times, NOT UTC.
// The GitHub runner compiles separate verified year/quarter constants.
#property description "ALGIN historical USD/EUR economic-calendar raw collection (no trading)"

#define EXPORT_YEAR 2023
#define EXPORT_QUARTER 1
#define RAW_CSV "algin_mt5_quarter_raw.csv"
#define WINDOWS_CSV "algin_mt5_quarter_windows.csv"
#define COMPLETE_MARKER "algin_mt5_quarter.complete"

string Quoted(string value)
{
   StringReplace(value, "\"", "\"\"");
   return "\"" + value + "\"";
}

bool ConnectedToResearchDemo()
{
   return TerminalInfoInteger(TERMINAL_CONNECTED) &&
          AccountInfoInteger(ACCOUNT_LOGIN) == 5059642948 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO;
}

datetime MonthStart(const int year, const int month)
{
   return StringToTime(StringFormat("%04d.%02d.01 00:00:00", year, month));
}

bool ExportCurrency(const int raw, const int windows, const int month,
                    const string currency)
{
   const datetime start = MonthStart(EXPORT_YEAR, month);
   const datetime finish = (month == 12) ? MonthStart(EXPORT_YEAR + 1, 1)
                                           : MonthStart(EXPORT_YEAR, month + 1);
   if(start <= 0 || finish <= start || finish - start > 32 * 86400)
   {
      Print("MT5_QUARTER_MONTH_BOUNDS_INVALID");
      return false;
   }

   MqlCalendarValue values[];
   ResetLastError();
   const int count = CalendarValueHistory(values, start, finish, NULL, currency);
   const int error = GetLastError();
   string status = (string)EXPORT_YEAR + "," + (string)EXPORT_QUARTER + "," +
                   (string)month + "," + currency + "," +
                   Quoted(TimeToString(start, TIME_DATE|TIME_SECONDS)) + "," +
                   Quoted(TimeToString(finish, TIME_DATE|TIME_SECONDS)) + "," +
                   (string)count + "," + (string)error + "\r\n";
   if(FileWriteString(windows, status) <= 0)
   {
      Print("MT5_QUARTER_QUERY_STATUS_WRITE_FAILED");
      return false;
   }
   // In this USD/EUR research scope a zero-result month is UNKNOWN, not
   // evidence of zero events. This also catches the observed silent MT5
   // exhaustion (count=0/error=0) after multiple distinct query windows.
   if(count <= 0 || error != 0 || ArraySize(values) != count)
   {
      PrintFormat("MT5_QUARTER_QUERY_UNVERIFIED year=%d quarter=%d month=%d currency=%s count=%d error=%d",
                  EXPORT_YEAR, EXPORT_QUARTER, month, currency, count, error);
      return false;
   }
   for(int i = 0; i < count; i++)
   {
      MqlCalendarEvent event;
      ResetLastError();
      if(!CalendarEventById(values[i].event_id, event))
      {
         PrintFormat("MT5_QUARTER_METADATA_UNAVAILABLE month=%d currency=%s error=%d",
                     month, currency, GetLastError());
         return false;
      }
      string line = "1," + (string)EXPORT_YEAR + "," +
                    (string)EXPORT_QUARTER + "," + (string)month + "," +
                    currency + "," + (string)values[i].id + "," +
                    (string)values[i].event_id + "," +
                    Quoted(TimeToString(values[i].time, TIME_DATE|TIME_SECONDS)) + "," +
                    (string)((int)event.importance) + "," +
                    (string)((int)event.time_mode) + "," +
                    Quoted(event.event_code) + "," + Quoted(event.name) + "\r\n";
      if(FileWriteString(raw, line) <= 0)
      {
         Print("MT5_QUARTER_RAW_WRITE_FAILED");
         return false;
      }
   }
   PrintFormat("MT5_QUARTER_WINDOW_COMPLETE year=%d quarter=%d month=%d currency=%s rows=%d",
               EXPORT_YEAR, EXPORT_QUARTER, month, currency, count);
   return true;
}

void OnStart()
{
   if(EXPORT_YEAR < 2023 || EXPORT_YEAR > 2026 ||
      EXPORT_QUARTER < 1 || EXPORT_QUARTER > 4)
   {
      Print("MT5_QUARTER_SCOPE_INVALID");
      return;
   }
   if(FileIsExist(RAW_CSV, FILE_COMMON) ||
      FileIsExist(WINDOWS_CSV, FILE_COMMON) ||
      FileIsExist(COMPLETE_MARKER, FILE_COMMON))
   {
      Print("MT5_QUARTER_STALE_OUTPUT_REFUSED");
      return;
   }
   for(int attempt = 0; attempt < 60 && !IsStopped(); attempt++)
   {
      if(ConnectedToResearchDemo()) break;
      Sleep(1500);
   }
   if(!ConnectedToResearchDemo())
   {
      Print("MT5_QUARTER_EXPECTED_DEMO_NOT_CONNECTED");
      return;
   }

   int raw = FileOpen(RAW_CSV, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(raw == INVALID_HANDLE)
   {
      Print("MT5_QUARTER_RAW_OPEN_FAILED");
      return;
   }
   int windows = FileOpen(WINDOWS_CSV, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(windows == INVALID_HANDLE)
   {
      FileClose(raw);
      Print("MT5_QUARTER_WINDOWS_OPEN_FAILED");
      return;
   }
   bool ok = FileWriteString(raw,
       "schema_version,year,quarter,month,source_currency,value_id,event_id,server_time,importance_code,time_mode_code,event_code,event_name\r\n") > 0;
   if(ok) ok = FileWriteString(windows,
       "year,quarter,month,source_currency,range_start_server,range_end_server,returned_count,error_code\r\n") > 0;
   int startMonth = 1 + 3 * (EXPORT_QUARTER - 1);
   int endMonth = startMonth + 2;
   if(EXPORT_YEAR == 2026 && EXPORT_QUARTER == 4) endMonth = 10;
   for(int month = startMonth; month <= endMonth && ok; month++)
   {
      if(month > startMonth) Sleep(1000);
      ok = ExportCurrency(raw, windows, month, "USD");
      if(ok) ok = ExportCurrency(raw, windows, month, "EUR");
   }
   FileFlush(raw);
   FileFlush(windows);
   FileClose(raw);
   FileClose(windows);
   if(!ok)
   {
      // Retain unmarked partial CSVs for forensic diagnosis only.
      Print("MT5_QUARTER_INCOMPLETE_NO_MARKER");
      return;
   }
   int marker = FileOpen(COMPLETE_MARKER, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(marker == INVALID_HANDLE)
   {
      Print("MT5_QUARTER_MARKER_OPEN_FAILED");
      return;
   }
   uchar bytes[];
   int length = StringToCharArray("ALGIN_MT5_QUARTER_COMPLETE_V1\n",
                                  bytes, 0, -1, CP_UTF8);
   bool written = length > 1 &&
                  FileWriteArray(marker, bytes, 0, length-1) == length-1;
   FileFlush(marker);
   FileClose(marker);
   if(!written)
   {
      FileDelete(COMPLETE_MARKER, FILE_COMMON);
      Print("MT5_QUARTER_MARKER_WRITE_FAILED");
      return;
   }
   PrintFormat("MT5_QUARTER_COMPLETE year=%d quarter=%d months=%d SERVER_TIME_ONLY NO_BACKTEST",
               EXPORT_YEAR, EXPORT_QUARTER, endMonth-startMonth+1);
}
