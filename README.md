# ? PC Google Assistant Automation (Windows)

Univerz?lny Python skript pre Windows (v1.34), ktor? automaticky ovl?da **[Google Assistant Unofficial Desktop Client](https://github.com/Melvin-Abraham/Google-Assistant-Unofficial-Desktop-Client)** a sp???a vami zvolen? pr?kazy alebo cel? scen?re (Routines) vtedy, ke? **od?dete od po??ta?a (ne?innos?)** a ke? sa k nemu **op?? vr?tite**.

V predvolenom nastaven? sl??i na automatick? vyp?nanie zariaden? v izbe alebo pracovni (smart svetl?, LED p?sy, reproduktory, smart z?suvky) po 15 min?tach ne?innosti a ich op?tovn? zapnutie pri pohnut? my?ou ? s inteligentn?m vyhodnoten?m, ?i je vonku tma alebo svetlo. **Do skriptu si v?ak m??ete zada? ak?ko?vek vlastn? pr?kazy, ?asova?e, mesto ?i sie?ov? podmienky.**

---

## ?? Ako to funguje v praxi (pr?klad pou?itia)

1. **Pracujete pri PC alebo pozer?te film:** Skript be?? ticho v syst?movej li?te (System Tray) pri hodin?ch (ikona ?). Ak sa h?be my?, stl??a kl?vesnica alebo na PC hr? ak?ko?vek zvuk (hudba, YouTube, hovor), skript ni? nevyp?na.
2. **Od?dete od PC:** Po 14 min?tach ne?innosti a ticha skript jemne zap?pa (upozornenie 1 min?tu vopred, aby ste mohli pohn?? my?ou, ak ste st?le v miestnosti).
3. **Automatick? vypnutie (15. min?ta):** Ak na upozornenie nereagujete, skript prebud? okno Google Asistenta, odo?le s?riu pr?kazov (napr. vypnutie smart z?suvky monitorov, LED p?sov, stolov?ch l?mp a reproduktora), okno Asistenta zatvor? a uvo?n? syst?m pre be?n? sp?nok obrazovky.
4. **N?vrat k PC:** Akon?hle sa vr?tite a pohnete my?ou, skript okam?ite odo?le pr?kazy na zapnutie. Z?rove? skontroluje astronomick? kalend?r ? ak je vonku de?, zapne len hlavn? zariadenia; ak je u? po z?pade slnka, automaticky rozsvieti aj smart osvetlenie a LED p?sy.
5. **Re?im mimo domova (Notebooky):** Ak si notebook vezmete do kancel?rie alebo na in? Wi-Fi/k?blov? sie?, skript to rozpozn?, prepne sa do sp?nku (ikona ??) a neodosiela ?iadne pr?kazy, k?m sa op?? nepripoj?te na dom?cu sie?.

---

## ? Hlavn? funkcie

* **?ubovo?n? pr?kazy a scen?re:** M??ete zada? jeden pr?kaz alebo cel? sekvenciu pr?kazov pre Google Home (ovl?danie svetiel, z?suviek, klimatiz?cie, k?renia, ?al?zi? alebo vlastn?ch Google Routines).
* **Detekcia prehr?vania zvuku (`pycaw`):** Pr?kazy pri ne?innosti sa nespustia, ak na PC pr?ve be?? video, hudba alebo online hovor. Pauznut?/tich? audio session (napr. pozastaven? Spotify) odpo?et neblokuje.
* **Zvukov? varovanie pred spusten?m:** P?pnutie min?tu pred aktiv?ciou ne?innosti zabr?ni nechcen?mu zhasnutiu izby, ke? napr?klad len ??tate dokument bez dotyku my?i.
* **Inteligentn? kalend?r De? / Noc:** Rozdelenie zap?nac?ch pr?kazov na tie, ktor? sa maj? vykona? v?dy, a tie, ktor? sa pridaj? len po zotmen? (pod?a nastavite?n?ch ?asov v?chodu a z?padu slnka pre va?e mesto).
* **Detekcia dom?cej siete (bez ru?iv?ho pingu v slu?ke):** Sie? sa over? po ?tarte a po prebuden? zo sp?nku (IP rozsah + ping na dom?ce zariadenie). Doma sa potom u? opakovane nekontroluje a? do ?al?ieho uspania, tak?e na paneli neblik? ikona polohy sp?soben? volan?m `netsh`.
* **Podpora Modern Standby (S0), viacmonitorov?ch zost?v a zamknutej obrazovky:** Plne kompatibiln? s nov??mi notebookmi aj zostavami s viacer?mi monitormi nad sebou alebo ved?a seba. ?as str?ven? v sp?nku alebo na prihlasovacej obrazovke Windowsu sa nezapo??tava do ne?innosti.
* **System Tray menu:** R?chle pozastavenie sledovania (Manu?lna pauza), re?tartovanie skriptu, inform?cia o verzii (v1.34) a ukon?enie prav?m kliknut?m na ikonu v li?te.

---

## ??? Po?iadavky

1. **Opera?n? syst?m:** Windows 10 / Windows 11
2. **Python:** verzia 3.9 alebo nov?ia
3. **Google Assistant pre PC:** Nain?talovan? a prihl?sen? **[Google Assistant Unofficial Desktop Client](https://github.com/Melvin-Abraham/Google-Assistant-Unofficial-Desktop-Client)**
   * Stiahnu? si ho m??ete priamo zo sekcie [Releases](https://github.com/Melvin-Abraham/Google-Assistant-Unofficial-Desktop-Client/releases).
   * Predvolen? cesta po in?tal?cii, ktor? skript automaticky h?ad?: `%LOCALAPPDATA%\Programs\Google Assistant\Google Assistant.exe`.

---

## ?? In?tal?cia a prisp?sobenie

1. **Stiahnite si tento repozit?r:**
   ```bash
   git clone https://github.com/kozmali/pc-google-assistant-automation.git
   cd pc-google-assistant-automation
   ```

2. **Nain?talujte potrebn? Python kni?nice:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Upravte si premenn? pod?a seba:**
   Otvorte s?bor `pc_google_assistant_automation.pyw` v ?ubovo?nom textovom editore a na samom za?iatku v sekcii **`POU??VATE?SK? KONFIGUR?CIA`** si nastavte:
   * `HOME_IP_PREFIX` a `DOMACE_ZARIADENIE_IP`: IP prefix va?ej siete a IP adresa dom?ceho routera / smart zariadenia (sl??i na overenie, ?e ste doma; kontrola prebehne po ?tarte a po prebuden? zo sp?nku).
   * `LIMIT_NECINNOSTI`: Po ko?k?ch sekund?ch ne?innosti sa m? aktivova? Google Assistant (predvolen? `900` = 15 min?t).
   * `ZOZNAM_VYPNUTIE`: Zoznam pr?kazov, ktor? sa nap??u do Google Asistenta pri odchode od PC.
   * `ZOZNAM_ZAPNUTIE_ZAKLAD`: Pr?kazy, ktor? sa odo?l? pri n?vrate k PC bez oh?adu na denn? dobu.
   * `ZOZNAM_ZAPNUTIE_TMA`: Pr?kazy, ktor? sa pri n?vrate k PC pridaj? iba vtedy, ke? je vonku tma (napr. zapnutie svetiel a LED p?sov).
   * `SLNKO_KALENDAR`: ?asy v?chodu a z?padu slnka pre jednotliv? mesiace (1?12), ktor? si m??ete upravi? pod?a v??ho mesta.

4. **Spustenie:**
   Spustite s?bor dvojklikom na `pc_google_assistant_automation.pyw` (pr?pona `.pyw` zabezpe?? tich? beh na pozad? bez okna pr?kazov?ho riadka).

### Automatick? spustenie pri ?tarte Windows
Stla?te `Win + R`, nap??te `shell:startup`, potvr?te kl?vesom Enter a do otvoren?ho prie?inka vlo?te **odkaz (z?stupcu)** na s?bor `pc_google_assistant_automation.pyw`.

---

## ?? Autor

**Dominik Kozm?li**
* Web: [kozmali.sk](https://kozmali.sk)
* GitHub: [@kozmali](https://github.com/kozmali)
