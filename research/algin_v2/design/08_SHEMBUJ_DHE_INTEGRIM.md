# Shembull i një vendimi nga fillimi deri në fund

Ky shembull është material projektimi me shifra ilustruese. Përdoret për të zbuluar mosmarrëveshje mes moduleve para ndryshimit të kodeve.

| Çasti UTC | Ngjarja | Vendimi dhe evidenca |
|---|---|---|
| 08:45 | U mbyll qiriu i dytë në të djathtë të një pivot-i | Pivoti tani është i njohur. Regjistro kohën e qiriut dhe kur u bë i disponueshëm |
| 09:15 | Mbyllja konfirmon thyerjen LONG sipas versionit të zgjedhur | Krijo setup S1 me pivot, ATR referencë, nivel invalidimi dhe skadim |
| 09:30 | Mbyllet retesti i parë i vlefshëm | Ruaj sinjalin e S1, grade, arsyet dhe afatin. Ankorohet te mbyllja UTC |
| 09:30 | Politika kontrollon lajmet | Nëse ka lajm në 09:37, me ±10 blloko hyrjen dhe ruaj event_id. Për degën pa lajm vazhdo me riskun |
| 09:30:01 | Lexohet kuota 1.10000/1.10010 | Spread-i është 1 pip për EUR/USD. LONG merr ask si bazë. Ruaj kohën reale të kuotës dhe snapshot-in e llogarisë |
| 09:30:02 | Plani dhe kontrollet finale kalojnë | Rezervo riskun, ruaj intent për llogarinë, mjedisin dhe S1, pastaj dërgo një kërkesë |
| 09:30:03 | Përgjigjja humbet | Rezervimi mbetet. Pas restart, leximi i transaksioneve zbulon fill-in ose e lë rastin UNKNOWN |
| Më vonë | Konfirmohet fill dhe SL/TP, pastaj partial | Përdor çmimin real të fill-it, njësitë reale, transaksionin e reduktimit dhe verifiko njësitë që mbeten |
| Në mbyllje | Brokeri raporton transaksion terminal | Ledger poston ndryshimin neto një herë. Liro riskun kur llogaria dhe journal përputhen. Raporti lidh të gjitha ID-të me S1 |

## Formatet e daljes së synuar
- Manifesti i dataset-it përmban identitetin e feed-it, instrumentin, skemën, UTC/offset sipas intervalit, rendin burimor, hash për secilin skedar, rreshtat e lexuar/pranuar/karantinuar dhe shpjegimin e hendekëve. Raw ruhet i paprekur.
- Manifesti i ekzekutimit ruan run_id, git_sha, konfigurimin efektiv, dataset_id, calendar_id, skemën e ledger-it, intervalin e kërkuar dhe atë të përdorur, modelin e kostove, profilin e sesioneve dhe mënyrën e trajtimit të gap-it.
- Vendimi ditor lidhet me candle_id, setup_id, signal_id, snapshot_id, reason_code dhe policy_version. Ekzekutimet shtojnë intent_id, attempt_id, transaction_id, trade_id dhe kohët vendim/dërgim/fill. Renditja përdor kohën e disponueshmërisë dhe rregullin e barazisë të deklaruar për atë burim.
- Tabela e rezultateve jep rezultat për secilin kandidat, edhe kur ka refuzim, skadim ose gjendje të pasigurt. Bashkëngjit listën e arsyeve, ndarjen mujore dhe matjet bruto/neto.
- Për volum të madh, lexo tick-et muaj pas muaji. Në kufirin mujor ruaj EMA/ATR sipas kontratës, qiriun e papërfunduar, buffer-in e quote-ve, setup-et, pozicionet, rezervimet, kalendarin aktiv dhe cursor-in e leximit. Krahaso përpunimin e vazhdueshëm me rezultatet pas rifillimit në atë kufi.

## Dorëzimi nga zhvilluesi te operatori
Për instalimin regjistro versionin e Python, lock të varësive, hash të paketës, vendndodhjen e state dhe mënyrën e sigurimit të sekreteve. Dokumento komandat ekzistuese të lejuara për profilin, konfigurimin e mbikëqyrësit dhe logun e nisjes. Komandat e reja për research/live përshkruhen me hyrje, dalje, exit codes dhe autorizim gjatë H/G/N. Mos ngatërro komandën ekzistuese të vëzhgimit me një komandë të ardhshme live.

Për çdo kërkesë historike që rezulton e implementuar krahaso tri gjëra: kontratën e shkruar, rrugën që e thërret në versionin kandidat dhe artefaktin që demonstron rezultatin në mjedisin përkatës. Nëse moduli ekziston por nuk thirret, statusi i integrimit mbetet i hapur. Nëse prova i përket një llogarie, instrumenti ose versioni tjetër, ruaje për referencë dhe shëno dallimin.
