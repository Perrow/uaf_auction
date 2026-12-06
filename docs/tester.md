# Regressionstester

Testsviten för #127 kördes först mot applikationskoden i `b4bea0a7332d32c16bd72f960b0587e2f841c3a4`. Både `run_dev.py` och `uaf.wsgi` körs med syntetisk konfiguration och en temporär SQLite-fil per test. Testerna använder Flask-testklienten och genererar PDF och PNG i minnet. SMTP, Swish och serverutskrift spärras eller ersätts med testdubblar. Ingen lokal `config.cfg` behövs.

## Kör lokalt

Python 3.12 används i CI. Kör från projektroten.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
```

På Windows PowerShell används samma projektrot.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Testberoendet är pytest 8.4. Applikationens vanliga beroenden installeras via `requirements.txt`. Pytests medföljande konfiguration stänger av Faker-pluginen eftersom projektets äldre `faker.py` annars skuggar tredjepartspaketet vid laddning.

## Omfattning

Sviten täcker inloggning, behörighetskontroller, säljarincheckning, postregistrering, redigering och radering, skillnader mellan öppen och stängd föranmälan, etiketter och utskriftsstatus, auktionsdisplay, försäljning, Swish-flödet och ekonomiska rapporter inklusive avgiftstak. Den kontrollerar även att de två startvägarna registrerar tilläggsrutter och att tilläggens schemauppgraderingar bevarar äldre poster.

GitHub Actions kör samma kommando för pull requests mot och pushar till `master` och `modernisering`. Lägg till regressionstester i samma svit när funktioner ändras. Kör den fullständiga sviten före merge.
