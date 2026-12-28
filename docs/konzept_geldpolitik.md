# Konzept & Spezifikation: Neue Rubrik „Geldpolitik“ (DE) / „Monetary Policy“ (EN)

- **Navigation / Ort:** Unterpunkt von *Internationale Wirtschaftsprobleme* (`content/geldpolitik/_index.md` & `_index.en.md`)
- **Seitentitel:**
  - DE: `Geldpolitik: Transmissionsprozess und Orientierungsgrößen in der EWU`
  - EN: `Monetary Policy: Transmission Process and Reference Values in the Euro Area`
- **Datenbasis:** Ausschließlich ECB Data Portal SDMX-REST-API (Host `data-api.ecb.europa.eu`, Pfad `/service/data/<DATAFLOW>/<KEY>?format=csvdata`) und ausschließlich **reine Ursprungswerte** (`N` = neither seasonally nor working day adjusted).
- **Literatur & Methodik:** Claus Köhler (*Orientierungshilfen für die Wirtschaftspolitik*, Berlin 2004, S. 88 ff.; *Wirtschaftspolitisches Umdenken in der globalen Welt*, Berlin 2019, S. 66 f.) sowie EZB (*Die Geldpolitik der EZB*, 2004 / 2011).

---

## 1. EZB-Datenreihen (alle unbereinigt `N`)

### A) Eurosystem-Liquiditätsanalyse (`ILM`, monatlich, Mio. EUR)
- `ILM.M.U2.C.AN00001.Z5.Z0Z`: Gold und Devisen (Netto-Auslandsaktiva)
- `ILM.M.U2.C.L010000.Z5.EUR`: Banknotenumlauf (liquiditätsabschöpfend)
- `ILM.M.U2.C.L050100.U2.EUR`: Einlagen von Zentralstaaten (liquiditätsabschöpfend)
- `ILM.M.U2.C.AN00002.Z5.Z0Z`: Sonstige autonome Faktoren netto (Vorzeichen gemäß EZB-Liquiditätsanalyse prüfen!)
- `ILM.M.U2.C.A050100.U2.EUR`: Hauptrefinanzierungsgeschäfte
- `ILM.M.U2.C.A050200.U2.EUR`: Längerfristige Refinanzierungsgeschäfte
- `ILM.M.U2.C.A050500.U2.EUR`: Spitzenrefinanzierungsfazilität
- `ILM.M.U2.C.A050A00.U2.EUR`: Kauf von Wertpapieren / sonstige liquiditätszuführende Operationen
- `ILM.M.U2.C.L020200.U2.EUR`: Einlagenfazilität (liquiditätsabschöpfend)
- `ILM.M.U2.C.L020100.U2.EUR`: Einlagen auf Girokonten (Covering the minimum reserve system)

### B) MFI-Bilanz, Mindestreserve & Geldmenge M3 (`BSI`, monatlich, Mio. EUR / %)
- `BSI.M.U2.N.R.LRR.X.1.A1.3000.Z01.E`: Zu deckender Liquiditätsbedarf (Mindestreserve-Soll)
- `BSI.M.U2.N.U.N00.A.1.Z5.0000.Z01.E`: Aktiva insgesamt der MFIs
- `BSI.M.U2.N.U.A60.X.1.Z5.0000.Z01.E`: Sachanlagen (Non-financial assets)
- `BSI.M.U2.N.U.A70.X.1.Z5.0000.Z01.E`: Sonstige Aktivpositionen (Remaining assets)
- `BSI.M.U2.N.V.M30.X.1.U2.2300.Z01.E` / `BSI.M.U2.N.V.M30.X.I.U2.2300.Z01.A`: Geldmenge M3 (Ursprungswerte / Vorjahreswachstumsrate)

### C) Leitzinsen & Geldmarktzins (`FM` / `EST`, monatlich, % p.a.)
- `FM.M.U2.EUR.4F.KR.MRR_FR.LEV` (bzw. `.B.`): Hauptrefinanzierungssatz (Leitzins)
- `FM.M.U2.EUR.4F.KR.MLFR.LEV`: Spitzenrefinanzierungsfazilität
- `FM.M.U2.EUR.4F.KR.DFR.LEV`: Einlagenfazilität
- `FM.M.U2.EUR.4F.MM.EONIA.HSTA`: Tagesgeld EONIA (bis Dez. 2021)
- `EST.B.EU000A2X2A25.WT` (Monatsmittel): Tagesgeld €STR (ab Jan. 2022; Zins-Wachstumsrate Q1 2022 ff. über €STR-Zeitreihe bzw. verkettete Tagesgeldreihe)

### D) VGR & Arbeitsmarkt EWU (`MNA` / `LFSI`, Quartals- & Jahreswerte, Ursprungswerte `N`, Euro area 20 `I9`)
- `MNA.Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N` (und `.A.`): Nominales BIP (Mio. EUR)
- `MNA.Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N` (und `.A.`): Reales BIP, verkettetes Volumen (Mio. EUR)
- `MNA.Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N` (und `.A.`): Erwerbstätige im Inland (Tsd.)
- `MNA.Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N` (und `.A.`): Arbeitsproduktivität je Erwerbstätigen (Index)
- `LFSI.Q.I9.N.UNEMPL.TOTAL0.15_74.T` (und `.M.`): Erwerbslose (Tsd., 15–74 Jahre)
- `LFSI.Q.I9.N.UNEHRT.TOTAL0.15_74.T` (und `.M.`): Erwerbslosenquote (%, 15–74 Jahre)

---

## 2. Berechnungsformeln

1. **Liquiditätsanalyse:**
   - $\text{Marktfaktoren insgesamt} = \text{Gold \& Devisen} - \text{Banknotenumlauf} - \text{Einlagen Zentralstaaten} - \text{Sonstige Faktoren (netto)}$
   - $\text{Liquiditätspolitik insgesamt} = \text{Hauptrefi} + \text{Längerfr. Refi} + \text{Spitzenrefi} + \text{Kauf von Wertpapieren} - \text{Einlagenfazilität}$
   - $\text{Liquiditätssaldo} = \text{Liquiditätspolitik insgesamt} + \text{Marktfaktoren insgesamt}$ (entspricht $\text{Girokonten} + \text{Einlagenfazilität} - \text{MindResSoll}$)
   - $\text{Liquiditätseffekt} = \text{Liquiditätspolitik insgesamt} - \text{Marktfaktoren insgesamt}$
   - $\text{Überschussreserve} = \text{Liquiditätssaldo} - \text{MindResSoll}$
2. **Kredite / Mittelbereitstellung (Köhler 2019, S. 66):**
   - $\text{Kredite} = \text{Aktiva insgesamt (N00)} - \text{Sachanlagen (A60)} - \text{Sonstige Aktivpositionen (A70)}$
3. **4 Transmissionsstufen (Veränderungsraten gg. Vorjahr in % + Elastizitäten):**
   - **Stufe 1:** Zuwachsrate Liquiditätssaldo (und Liquiditätseffekt), Zuwachsrate Tagesgeldzins, $\text{Zinselastizität} = \frac{\Delta\% \text{Tagesgeldzins}}{\Delta\% \text{Liquiditätssaldo}}$
   - **Stufe 2:** $\text{Kreditelastizität des Zinses} = \frac{\Delta\% \text{Kredite}}{\Delta\% \text{Tagesgeldzins}}$, Zuwachsrate Kredite
   - **Stufe 3:** $\text{Finanzierungsrelation} = \Delta\% \text{BIP}_{\text{nom}} - \Delta\% \text{Kredite}$, $\text{BIP-Elastizität der Kredite} = \frac{\Delta\% \text{BIP}_{\text{nom}}}{\Delta\% \text{Kredite}}$
   - **Stufe 4a (Preise & reales BIP):** $\text{BIP-Deflator} = \Delta\% \text{BIP}_{\text{nom}} - \Delta\% \text{BIP}_{\text{real}}$, $\text{Preiselastizität} = \frac{\Delta\% \text{Deflator}}{\Delta\% \text{Tagesgeldzins}}$, $\text{Real-BIP-Elastizität} = \frac{\Delta\% \text{BIP}_{\text{real}}}{\Delta\% \text{Tagesgeldzins}}$
   - **Stufe 4b (Geldmenge):** $\text{Umlaufgeschwindigkeit} = \Delta\% \text{BIP}_{\text{nom}} - \Delta\% \text{M3}$
4. **Orientierungsgrößen für die Geldpolitik (EWU):**
   - $\text{Produktionspotenzial } Y^* = (\text{Erwerbstätige} + \text{Erwerbslose}) \times \text{Arbeitsproduktivität}$
   - $\text{Angemessenes/nicht angemessenes Wachstum} = \Delta\% \text{BIP}_{\text{real}} - \Delta\% Y^*$
   - Vollbeschäftigungs-Referenz: **3,0 %** unvermeidbare Arbeitslosigkeit (2 % saisonal + 1 % friktionell).
   - Notwendiges reales BIP-Wachstum zur Senkung der Arbeitslosenquote um 1 %-Punkt p.a.: $w_{Y^r} = w_{Y^*} - w_{(1+\text{ALQ})}$
   - $+ 2{,}0\,\%$ Inflationsziel der EZB $= \text{angemessenes nominales BIP-Wachstum}$
   - $+ \text{Finanzierungsrelation (3-Jahres-Mittel)} = \text{Orientierungsgröße Kreditzuwachs}$

---

## 3. Geplante Tabellen, Charts & Standards

- **Tabelle 1:** *Der Transmissionsprozess in der Europäischen Währungsunion* (4 Stufen nach Claus Köhler, jüngste Quartale + Vorjahre)
- **Grafik 1:** *Liquiditätspolitik und Marktfaktoren der EZB* (Bestände & Veränderung gg. Vorjahr, Überschussreserve)
- **Grafik 2:** *Leitzinsen, Tagesgeld und Kredite (Mittelbereitstellung) in der EWU*
- **Grafik 3:** *Elastizitäten entlang des Transmissionsprozesses* (Zins-, Kredit-, Preis- und Real-BIP-Elastizität)
- **Grafik 4 & Tabelle 2:** *Angemessenes Wirtschaftswachstum und Orientierungsgrößen für die Geldpolitik in der EWU*
- **Verbindliche Layout-Standards:**
  - Keine doppelten `###`-Überschriften über Charts in Markdown
  - Waagerechte X-Achsen-Labels (`rotation=0`), einzeilige PNG-Quellenzeile
  - Kein Konjunkturschattierungs-Zusatz in Tabellen-PNGs oder Nicht-Schattierungs-Excel-Dokus
  - Saubere Zeilenumbrüche (`<br>`) in Smartphone-Hoverboxen
  - Excel-Dokumentation (DE + EN) mit echten Excel-Formeln (`data_type = 'f'`), Punkt-Zahlenformaten (`0.0` / `0.00`) und angepassten Spaltenbreiten
  - Workflow `.github/workflows/update-geldpolitik.yml` inklusive Eintrag `"Update Geldpolitik"` in `.github/workflows/hugo.yml`
