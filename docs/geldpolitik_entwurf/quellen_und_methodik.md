# Dokumentation, Quellen und EZB-Datenlinks: Geldpolitik in der EWU

## 1. Theoretische Grundlagen und Textauszüge nach Claus Köhler

- **Geldstromanalyse (1968):** Zerlegung des Bankenliquiditätssaldos in autonome **Marktfaktoren** (Netto-Auslandsaktiva, Banknotenumlauf, Einlagen der Zentralstaaten, sonstige Faktoren) und **kreditpolitische Liquiditätstransaktionen** (Refinanzierungsgeschäfte, geldpolitische Wertpapierkäufe, Spitzenrefinanzierungs- und Einlagenfazilität).
- **Potentialorientierte Kreditpolitik (Berlin 1971, S. 7–33):**
  - Verknüpfung von Potentialanalyse, Nachfrageanalyse und monetärer Analyse; Notwendigkeit der Kooperation von Geld-/Kreditpolitik und Finanzpolitik (S. 7–9).
  - Endogenität der Geldmenge M3: Nichtbanken passen ihre Kassenhaltung an Umsätze und Zahlungsgewohnheiten an; die Zentralbank steuert über den Liquiditätssaldo der Banken die **zusätzliche Kreditgewährung** (S. 11–12, 27–28).
  - **Kredite = Mittelbereitstellung insgesamt:** Gesamte Bilanzsumme der MFIs abzüglich Sachanlagen und sonstiger Aktivpositionen (S. 21, Fn. 5; sowie *Wirtschaftspolitisches Umdenken*, 2019, S. 66).
  - **Finanzierungsrelation:** Differenz aus Zuwachsrate des nominalen BIP und Zuwachsrate der Kredite (im Trend leicht negativ, da Kredite neben der Wertschöpfung auch Vorleistungen und Vermögenstransaktionen finanzieren; S. 8, 18, 33).
- **Orientierungshilfen für die Wirtschaftspolitik (Berlin 2004, S. 88–104):**
  - Fünfstufiges Transmissionsschema mit Elastizitäten und Vorzeichenwechseln bei Konjunktur- und Regimewechseln (Tabelle 8, S. 96).
  - Ableitung der **Orientierungsgrößen** (Übersicht 7, S. 101–104): Schrittweise Senkung der Erwerbslosenquote um 1,0 %-Punkt p. a. bis zur Vollbeschäftigungs-Referenz von **3,0 %** (2 % saisonale + 1 % friktionelle Arbeitslosigkeit): $w_{Y^r} = w_{Y^*} - w_{(1+	ext{ALQ})}$; Addition von **2,0 %** EZB-Inflationsziel ($w_{Y^n} = w_{Y^r} + 2{,}0\,\%$) und der Finanzierungsrelation (3-Jahres-Durchschnitt) zur **Orientierungsgröße für das Kreditwachstum**.

## 2. Referenz-Threads und Arbeitsgrundlagen

- X-Thread 1 (Transmissionsprozess in der EWU nach Claus Köhler): Siehe Archiv-Notizen & Excel-Vorlage `vorlage_geldpolitik.xlsx` in diesem Ordner.
- X-Thread 2 (Orientierungsgrößen für die Geldpolitik in der EWU): Siehe Archiv-Notizen & Excel-Vorlage `vorlage_geldpolitik.xlsx` in diesem Ordner.

## 3. Verifizierte EZB-Zeitreihen (ECB Data Portal, reine Ursprungswerte `N`, ab 1999)

| Bezeichnung (Excel-Vorlage) | ECB Series Key | Takt |
|---|---|---|
| Zu deckender Liquiditätsbedarf (MindResSoll) | `BSI.M.U2.N.R.MRR.X.1.A1.3000.Z01.E` | Monatlich |
| Gold und Devisen (Netto-Auslandsaktiva) | `ILM.W.U2.C.AN00001.Z5.Z01` | Wöchentlich -> Monat |
| Banknotenumlauf | `ILM.W.U2.C.L010000.Z5.EUR` | Wöchentlich -> Monat |
| Einlagen von Zentralstaaten | `ILM.W.U2.C.L050100.U2.EUR` | Wöchentlich -> Monat |
| Sonstige Faktoren (netto) | `ILM.W.U2.C.AN00002.Z5.Z01` | Wöchentlich -> Monat |
| HauptrefGeschäfte | `ILM.W.U2.C.A050100.U2.EUR` | Wöchentlich -> Monat |
| Längerfr. Refinanzierung | `ILM.W.U2.C.A050200.U2.EUR` | Wöchentlich -> Monat |
| Kauf von Wertpapieren (geldpolitisch) | `ILM.W.U2.C.A070100.U2.EUR` | Wöchentlich -> Monat |
| SpitzenrefFazilität | `ILM.W.U2.C.A050500.U2.EUR` | Wöchentlich -> Monat |
| Einlagenfazilität | `ILM.W.U2.C.L020200.U2.EUR` | Wöchentlich -> Monat |
| Girokonten der Kreditinstitute | `ILM.W.U2.C.L020100.U2.EUR` | Wöchentlich -> Monat |
| MFI Aktiva insgesamt | `BSI.M.U2.N.U.N00.A.1.Z5.0000.Z01.E` | Monatlich |
| Sachanlagen (Non-financial assets) | `BSI.M.U2.N.U.A60.X.1.Z5.0000.Z01.E` | Monatlich |
| Sonstige Aktivpositionen (Remaining assets) | `BSI.M.U2.N.U.A70.X.1.Z5.0000.Z01.E` | Monatlich |
| Geldmenge M3 (Zuwachsrate gg. Vj.) | `BSI.M.U2.N.V.M30.X.I.U2.2300.Z01.A` | Monatlich |
| Leitzins (Hauptrefinanzierungssatz) | `FM.B.U2.EUR.4F.KR.MRR_FR.LEV` | Täglich -> Monat |
| Spitzenrefinanzierungsfazilität (Zins) | `FM.B.U2.EUR.4F.KR.MLFR.LEV` | Täglich -> Monat |
| Einlagenfazilität (Zins) | `FM.B.U2.EUR.4F.KR.DFR.LEV` | Täglich -> Monat |
| Tagesgeld (EONIA bis Dez. 2021) | `FM.M.U2.EUR.4F.MM.EONIA.HSTA` | Monatlich |
| Tagesgeld (€STR ab Jan. 2022) | `EST.B.EU000A2X2A25.WT` | Täglich -> Monat |
| BIP nominal (EWU, Quartale) | `MNA.Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N` | Quartal |
| BIP real (EWU, Quartale) | `MNA.Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N` | Quartal |
| Erwerbstätige (EWU, Quartale) | `MNA.Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N` | Quartal |
| Arbeitsproduktivität (EWU, Quartale) | `MNA.Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N` | Quartal |
| Erwerbslose (EWU, Quartale) | `LFSI.Q.I9.N.UNEMPL.TOTAL0.15_74.T` | Quartal |
| Erwerbslosenquote (EWU, Quartale) | `LFSI.Q.I9.N.UNEHRT.TOTAL0.15_74.T` | Quartal |
