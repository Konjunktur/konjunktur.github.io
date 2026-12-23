---
title: "Konjunktur und Arbeitsmarkt in Deutschland nach dem „Automated Business Cycle Dashboard“ von Pascal Michaillat, Emmanuel Saez"
---

Echtzeit-Indikatoren zur Arbeitsmarktanspannung, Vollbeschäftigungsquote (FERU), Beveridge-Kurve und Rezessionswahrscheinlichkeit für Deutschland nach der Methodik von Pascal Michaillat und Emmanuel Saez (*Automated Business Cycle Dashboard*, [pascalmichaillat.org/dashboard](https://pascalmichaillat.org/dashboard)). Grau hinterlegt sind deutsche Rezessions- und Schwächephasen in Anlehnung an die Konjunkturdatierung von Sachverständigenrat und Bundesbank (Finanzkrise 2008/09, Eurokrise 2012/13, Corona-Pandemie 2020 sowie die dreijährige Stagnations- und Schwächephase von Ende 2022 bis Ende 2025). Blau hinterlegt sind deutsche Rezessionsphasen auf Basis negativer jährlicher Veränderungsraten des realen BIP.

**Methodik-Prüfung:** Alle acht Indikatoren entsprechen der Methodik von Michaillat und Saez (2024/2025): <i>u</i> = Arbeitslose/Erwerbspersonen, <i>v</i> = offene Stellen/Erwerbspersonen, <i>θ</i> = <i>v</i>/<i>u</i>, Beveridge-Anpassung <i>v</i> = <i>a</i> + <i>b</i>/<i>u</i> mit <i>R</i>², FERU <i>u</i>* = √(<i>u</i> × <i>v</i>), Lücke <i>u</i> − <i>u</i>* sowie der Rezessionsindikator als Minimum aus Sahm- und Vakanzkomponente (3-Monats-Mittel, 12-Monats-Fenster jeweils inklusive aktuellem Monat). Die Rezessionswahrscheinlichkeit skaliert den Indikator linear zwischen den für Deutschland kalibrierten Schwellen (statt der für die USA kalibrierten 0,29/0,81 Prozentpunkte).

### Inhaltsverzeichnis


- [Arbeitslosenquote (u)](#arbeitslosenquote)
- [Vakanzrate (v)](#vakanzrate)


- [Arbeitsmarktanspannung (v / u)](#arbeitsmarktanspannung)
- [Beveridge-Kurve](#beveridge-curve)


- [Arbeitslosenquote und Vollbeschäftigungsquote (FERU u*)](#vollbeschaeftigungsquote)
- [Arbeitslosigkeitslücke (u − u*)](#arbeitslosigkeitsluecke)


- [Rezessionsindikator (Michaillat-Regel)](#rezessionsindikator)
- [Rezessionswahrscheinlichkeit](#rezessionswahrscheinlichkeit)

---

### Arbeitslosenquote {#arbeitslosenquote}

<iframe src="/konjunktur-arbeitsmarkt/u.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/u.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/u_tabelle.png)



- **Konstruktion:** Die Arbeitslosenquote (<i>u</i>) ist die Zahl der registrierten Arbeitslosen geteilt durch alle zivilen Erwerbspersonen (in %).
- **Erläuterung:** Die Arbeitslosenquote zeigt die relative Unterauslastung des Arbeitskräfteangebots an, indem sie die (registrierten) Arbeitslosen zu den Erwerbspersonen (Erwerbstätige + Arbeitslose) in Beziehung setzt.

### Vakanzrate {#vakanzrate}

<iframe src="/konjunktur-arbeitsmarkt/v.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/v.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/v_tabelle.png)



- **Konstruktion:** Die Vakanzrate (<i>v</i>) ist die Zahl der bei der Bundesagentur für Arbeit gemeldeten Arbeitsstellen geteilt durch alle zivilen Erwerbspersonen (in %). Durch den identischen Nenner sind <i>u</i> und <i>v</i> konsistent zueinander.
- **Erläuterung:** Die Vakanzrate zeigt die relative Arbeitskräftenachfrage, indem sie die (gemeldeten) Stellen zu den Erwerbspersonen (Erwerbstätige + Arbeitslose) in Beziehung setzt.

### Arbeitsmarktanspannung {#arbeitsmarktanspannung}

<iframe src="/konjunktur-arbeitsmarkt/theta.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/theta.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/theta_tabelle.png)



- **Konstruktion:** Die Arbeitsmarktanspannung (<i>θ</i> = <i>v</i> / <i>u</i>) ist das Verhältnis der Vakanzrate zur Arbeitslosenquote.
- **Erläuterung:** Sie gibt die Zahl der gemeldeten offenen Stellen je Arbeitslosen an. Liegt <i>θ</i> unter 1, herrscht Unterauslastung am Arbeitsmarkt; über 1 liegt eine Anspannung vor. Berechnet nach der Methodik von Michaillat und Saez (2024).

### Beveridge-Kurve {#beveridge-curve}

<iframe src="/konjunktur-arbeitsmarkt/bev.html" style="width:100%; height:465px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/bev.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/bev_tabelle.png)



- **Konstruktion:** Streudiagramm der Vakanzrate (<i>v</i>) gegen die Arbeitslosenquote (<i>u</i>) inklusive der 45°-Linie (<i>v</i> = <i>u</i>) sowie hyperbolischer Anpassungskurven (<i>v</i> = <i>a</i> + <i>b</i>/<i>u</i>) mit Bestimmtheitsmaß (<i>R</i>²). Kräftig rot hervorgehoben ist der aktuellste Monat, hellrot bis rosafarben die Vorjahresmonate desselben Kalendermonats zurück bis 2022 (insgesamt fünf Jahre inklusive aktuellem Monat).
- **Erläuterung:** Die Beveridge-Kurve ist einer der stabilsten Zusammenhänge der Makroökonomie. Im Konjunkturzyklus bewegt sich die Wirtschaft entlang der Kurve: In Rezessionen steigt die Arbeitslosenquote, während die Vakanzrate sinkt; im Aufschwung sinkt die Arbeitslosenquote, während die Vakanzrate steigt. Berechnet nach der Methodik von Michaillat und Saez (2024).

### Arbeitslosenquote und Vollbeschäftigungsquote (FERU) {#vollbeschaeftigungsquote}

<iframe src="/konjunktur-arbeitsmarkt/feru.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/feru.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/feru_tabelle.png)



- **Konstruktion:** Die Vollbeschäftigungsquote (<i>u</i>*) berechnet sich als geometrisches Mittel aus Arbeitslosenquote und Vakanzrate: <i>u</i>* = √(<i>u</i> × <i>v</i>).
- **Erläuterung:** Nach Michaillat und Saez markiert <i>u</i>* die sozial effiziente Arbeitslosenquote, bei der unproduktive Such- und Rekrutierungskosten minimiert werden. Auf der Beveridge-Kurve entspricht <i>u</i>* dem Schnittpunkt mit der 45°-Linie.

### Arbeitslosigkeitslücke {#arbeitslosigkeitsluecke}

<iframe src="/konjunktur-arbeitsmarkt/gap.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/gap.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/gap_tabelle.png)



- **Konstruktion:** Die Arbeitslosigkeitslücke (<i>u</i> − <i>u</i>*) ist die Differenz zwischen der tatsächlichen Arbeitslosenquote und der Vollbeschäftigungsquote (FERU) in Prozentpunkten.
- **Erläuterung:** Ein positiver Wert zeigt Unterauslastung (Rezessions- oder Schwächephase) an; ein negativer Wert signalisiert einen angespannten Arbeitsmarkt über Vollbeschäftigung.

### Rezessionsindikator {#rezessionsindikator}

<iframe src="/konjunktur-arbeitsmarkt/rec_ind.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/rec_ind.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/rec_ind_tabelle.png)



- **Konstruktion:** Minimum zweier Teilindikatoren: dem Anstieg des 3-Monats-Durchschnitts der Arbeitslosenquote über sein 12-Monats-Tief (Sahm-Komponente) und dem Rückgang des 3-Monats-Durchschnitts der Vakanzrate unter sein 12-Monats-Hoch (in Prozentpunkten).
- **Erläuterung:** Der kombinierte Indikator schlägt nur dann an, wenn gleichzeitig die Arbeitslosigkeit steigt und die offenen Stellen sinken. Die beiden gestrichelten Schwellenwerte sind empirisch an den historischen deutschen Rezessionsphasen kalibriert.

### Rezessionswahrscheinlichkeit {#rezessionswahrscheinlichkeit}

<iframe src="/konjunktur-arbeitsmarkt/rec_prob.html" style="width:100%; height:455px; border:none; overflow:hidden;" scrolling="no"></iframe>

- [In Vollbild anzeigen](/konjunktur-arbeitsmarkt/rec_prob.png)
- [Tabelle als PNG](/konjunktur-arbeitsmarkt/rec_prob_tabelle.png)



- **Konstruktion:** Die Rezessionswahrscheinlichkeit übersetzt den Wert des Rezessionsindikators in eine Prozentzahl zwischen 0 % und 100 %. Dabei markiert die untere Schwelle den Bereich ohne Rezessionssignal (0 %) und die obere Schwelle den Wert, ab dem historische Rezessionen eindeutig erreicht wurden (100 %).
- **Erläuterung:** Liegt der Indikator unter der unteren Schwelle, beträgt die Wahrscheinlichkeit 0 %. Steigt er über die untere Schwelle an, wächst die Wahrscheinlichkeit schrittweise bis auf 100 % bei Erreichen der oberen Schwelle und zeigt so laufend das aktuelle Rezessionsrisiko für Deutschland an.

---

📥 [Methodik- und Daten-Dokumentation herunterladen (Excel, .xlsx)](/downloads/dokumentation_konjunktur_arbeitsmarkt_de.xlsx)

[← Zurück zur Übersicht](/)
