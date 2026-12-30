import datetime as dt, os, shutil
from scripts.gp_data import load_all
from scripts.gp_table import build_trans_table, build_orient_table
from scripts.gp_excel import main as build_xlsx
def main():
    stand = dt.date.today().strftime("%d.%m.%Y")
    _, df = load_all()
    build_trans_table(df, "static/geldpolitik/transmission_tabelle_de.html", "static/geldpolitik/transmission_tabelle_de.png", stand, "de")
    build_trans_table(df, "static/geldpolitik/transmission_tabelle_en.html", "static/geldpolitik/transmission_tabelle_en.png", stand, "en")
    build_orient_table(df, "static/geldpolitik/orientierung_tabelle_de.html", "static/geldpolitik/orientierung_tabelle_de.png", stand, "de")
    build_orient_table(df, "static/geldpolitik/orientierung_tabelle_en.html", "static/geldpolitik/orientierung_tabelle_en.png", stand, "en")
    build_xlsx()
    _write_en_copy()
    os.makedirs("static/downloads", exist_ok=True)
    shutil.copyfile("docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx", "static/downloads/dokumentation_geldpolitik_de.xlsx")
    shutil.copyfile("docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx", "static/downloads/documentation_monetary_policy_en.xlsx")
if __name__ == "__main__": main()
