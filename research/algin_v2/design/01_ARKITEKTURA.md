# Skica dhe kontratat e propozuara

Për lexim në telefon hap Skica.svg ose manualin PDF.

```mermaid
flowchart TD
 MT[Tick MT5] --> Q[Kuota UTC]
 OA[OANDA] --> O[Adapter operativ]
 Q --> M[Qirinj M15]
 O --> M
 M --> S[Indikatorë dhe setup]
 S --> V[Sinjal i konfirmuar]
 V --> P[Politikat e hyrjes]
 N[Kalendar dhe sesion] --> P
 P --> R[Plani i riskut]
 L[Llogari e rakorduar] --> R
 R --> J[Regjistër i qëllimit të urdhrit]
 J --> H[Ekzekutim historik]
 J --> B[Adapter brokeri]
 Q --> H
 H --> K[Regjistër financiar]
 B --> K
 K --> L
```

Në telefon kur skica nuk renderohet: ticks dhe qirinj furnizojnë strategjinë. Strategjia jep kandidat. Politikat dhe risku vendosin nëse lejohet hyrja. Ekzekutimi prodhon transaksione. Vetëm pasi transaksionet rakordohen përditësohet kapitali i disponueshëm për vendimin tjetër.

| Kontrata / pronari | Fushat minimale | Kontrolli në kufi |
|---|---|---|
| Manifest / data | version, burim/server, instrument, skedar, SHA-256 i bajteve, rreshta, kufij, orë origjinale | Hash i përllogaritur në lexim, karantinë për mospërputhje |
| Kuotë / data | UTC, time_raw, ordinal origjinal, bid, ask, flags, burim | Ruaj rendin e kuotave të së njëjtës milisekondë. Mos shpik mikrosekonda. Çmimet pozitive, ask >= bid, politika e zero spread eksplicite |
| Qiri / data | instrument, timeframe, open_at, close_at, OHLC, price_basis, complete, feed_id | Interval gjysmë i hapur. Propozim: midpoint për çdo tick, pastaj OHLC. Gap në treg të hapur etiketohet, nuk mbushet verbërisht |
| Ngjarje / calendar | source_event_id, currency, impact, scheduled_utc, precision, status, source_ref, known_at nëse dihet | Orë e pasigurt ruhet bosh. Timestamp real i zbuluar më vonë dhe orari i njohur para lajmit ruhen veçmas |
| Setup / strategy | setup_id, version, pivot, breakout_at, ATR i ngrirë, zone_low/high, invalidation, expires_at, state | Një identitet për një instrument/drejtim/pivot/breakout dhe version. Historiku i tranzicioneve shtohet pa mbishkruar |
| Sinjal / strategy | setup_id, candle_close, decision_at, valid_until, direction, grade, score, ATR aktual dhe referencë te setup | candle_close <= decision_at <= koha e planit <= valid_until. Madhësitë e riskut marrin strukturën nga i njëjti setup |
| Plan / risk | signal_id, policy_id, account_snapshot, quote_id, side, units, stop, target, max_loss, margin | Llogaritje në monedhën e llogarisë, rrumbullakim sipas instrumentit dhe kontroll pas rrumbullakimit. Rezervo edhe ekspozim me rezultat të panjohur |
| Qëllim / execution | account, signal_id, intent_id, attempt_id, state, broker_tx_id, reserved_risk | Rezervim i qëndrueshëm para dërgimit. Timeout pas dërgimit → UNKNOWN → rakordim. Ndalo ridërgimin automatik |
| Ledger / storage | event_id, sequence, event_time, cash_delta, fees, units_delta, realized, unrealized, NAV, margin | Një transaksion aplikohet një herë. Ruaj dallimin mes mbylljes së pjesshme të pozicionit dhe ekzekutimit të pjesshëm të urdhrit |

## Sjellja e strategjisë
Pivoti bëhet i njohur vetëm pasi mbyllen dy qirinjtë në të djathtë. Në breakout ruhen niveli dhe ATR i disponueshëm atëherë. Konfirmimi mund të vijë në qiri të mëvonshëm. Gjendjet janë DETECTED → WAIT_RETEST → CONFIRMED, INVALIDATED ose EXPIRED. Setup i konfirmuar mund të marrë refuzim të hyrjes nga lajmet, spread-i ose risku. Ky refuzim ka kodin dhe kohën e vet. Politika e konsumimit pas refuzimit vendoset në grupin D. Për strategjinë ekzistuese ruhen versioni dhe parametrat në manifest para krahasimit.

## Shembull kohor ilustrues
Qiriu 09:45–10:00 UTC mund të prodhojë vendim në 10:00. Për një lajm të planifikuar në 10:05, politika e propozuar [09:55,10:15) bllokon hyrjen në 10:00. Në 10:15 lajmi e lejon rivlerësimin, por sinjali mund të ketë skaduar. Kuota e parë pas skadimit i mbetet në dispozicion eventit pasues. Secila arsye ruhet edhe nëse s’hapet pozicion.

## Migrimi
Mbaj adapterë mbi data/, strategy/, risk/, execution/, broker/, storage/ dhe analytics/. Lëvizja e dosjeve bëhet vetëm pasi regjistrohen importet dhe thirrësit. main.py lidh komponentët. Politika e përbashkët lexohet nga skaneri dhe replay. I vetmi dallim i qëllimshëm për ekzekutimin është adapteri i brokerit ose ai i simulimit. Versiono veçmas strategjinë, skemën e të dhënave dhe politikën. Rikthimi zgjedh versionin e mëparshëm dhe ruan të dy regjistrat.
