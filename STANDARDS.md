# Verbindlicher Standard fuer Rubriken & Grafiken (konjunktur.github.io)

1. **Eine Grafik-Engine (`scripts/chart_engine.py`):** Jede Grafik wird einmal in Plotly erzeugt und gleichzeitig als `.html`, `.png` (Retina 2x via Kaleido) und `.svg` exportiert.
2. **X-Achsen-Regel:**
   - Kurze Reihen (<= 15 Punkte): Immer **alle** Labels anzeigen (`0°` bei <= 8 Punkten, `-45°` bei 9–15 Punkten; niemals `90°`).
   - Lange Reihen (> 15 Punkte): 5-Jahres-Ticks (`1995, 2000, ...`) + aktuelle Quartale rechts neben gestrichelter Trennlinie.
   - Aktuelle Quartalsvergleiche: Immer **5 Quartale** (Vorjahresquartal bis aktuelles Quartal).
3. **Konjunkturschattierungen & Quellen:**
   - Graue Schattierung (`Rezession/Schwäche (SVR/BBK)`) und blaue Schattierung (`Reales BIP < 0 % gg. Vj.`, inkl. 1993, 2002/03, 2008/09, 2020, 2023) immer in Grafik **und** Legende.
   - Arbeitsmarkt-Quelle einheitlich: `Bundesagentur für Arbeit (BA)` / `Federal Employment Agency (BA)`.
4. **Markdown-Einbettung (`content/**/*.md`):** Nach `</iframe>` immer eine Leerzeile vor `- [In Vollbild anzeigen]` und `- [Tabelle als PNG]`.
5. **Methodik & Excel-Dokumentation:** Standardmäßig Ursprungswerte (unbereinigt) in Veränderung zum Vorjahreszeitraum (%) fuer Jahres- und Quartalswerte; jede Rubrik erzeugt eine zweisprachige `.xlsx`-Dokumentation.
