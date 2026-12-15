"""Kompatibilitäts-Wrapper.

Der verbindliche Grafik- und Abstands-Standard liegt jetzt in
``chart_style.py``.  Dieses Modul re-exportiert ihn, damit bestehende
Importe (z. B. check_chart_standards.py) weiterhin funktionieren.
"""

from chart_style import *  # noqa: F401,F403
