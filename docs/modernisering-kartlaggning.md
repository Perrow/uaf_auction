# Kartläggning av Auktionsprogrammet inför moderniseringen

GitHub-ärende [#126](https://github.com/Perrow/uaf_auction/issues/126). Kartläggningen utgår från `master` vid `b4bea0a7332d32c16bd72f960b0587e2f841c3a4`. Underlaget är källkod och versionshistorik. De beteenden nedan som bedöms utifrån koden behöver verifieras i testsviten.

## Ansvar och beroenden i nuläget

| Område | Befintlig struktur | Vad som bör säkras vid ändringar |
| --- | --- | --- |
| Start, inloggning och behörigheter | `uaf.py` skapar Flask-appen, läser `config.cfg`, binder `DATABASE` som modulglobal och initierar Flask-Login. `user_model.py` innehåller användarmodellen. E-postbekräftelse och lösenordsåterställning har egna moduler. | Behåll URL:er, endpointnamn och behörighetskontroller för både grundvyer och tillägg. Isolera konfiguration och databassökväg per appinstans. |
| Säljare, poster och evenemang | `uaf.py` är 2 255 rader och innehåller även säljaradministration, registrering, postredigering, tryckstatus, eventåterställning och delar av rapporteringen. Vanlig och administrativ massregistrering bygger egna val och skriver poster var för sig. | Återanvänd samma regel för postägare och föranmälan där villkoren sammanfaller. Behåll skillnaden mellan administrativa och vanliga säljaråtgärder. |
| Auktion och displayer | `/auktion` registrerar auktionsförsäljning direkt i `posts`. `display_state.py` sparar projektorns aktuella post. `latest_sale.py` hämtar senaste auktionstransaktionen. Displayvyerna har egna JavaScript-filer. | Bevara postnummer, JSON-kontrakt och displayernas uppdateringar under en pågående auktion. |
| Fastpris och kassa | `/loppis` visar kassan. `payment_records.py` omsluter rutten och hanterar Swish-bekräftelsen. `swish_qr.py` anropar QR-tjänsten och kopplar betalningen till kassans session. | Behåll streckkodsflödet, kravet på en väntande betalning och den atomära bekräftelsen av betalning och poster. |
| Etiketter och rapporter | `uaf.py` hämtar underlag och anropar PDF- och utskriftsfunktioner. `extra_labels.py` (412 rader) kopplar formulär och avgifter till utskriftsflödet. `zlabels.py` (548 rader) kombinerar layout, streckkod och delar av databasåtkomsten. `label_preview.py` har en egen datainläsning och renderar etiketter för webbvisning. | Samordna den dubbla etikettfrågan i `uaf.py` och `extra_labels.py`, den överlappande inläsningen för förhandsvisning och utskrift samt avgiftsunderlaget för kvitton och rapporter. Bevara avgränsningen mellan PDF-hämtning, utskriftsstatus och fysisk utskrift. |

Auktion och fastpris använder samma säljarregister, `posts`, kategorier, etikett-ID:n, grundläggande postuppslag och ekonomirapport. Kategorin använder `all_types.sale_type` som exempelvis `auction` och `fixed_price`. Försäljningssättet lagras separat som exempelvis `auktion` och `fasta bordet` i `posts.sold_on`. Behåll den skillnaden i databasfrågor och tester. Fastprisbetalningen använder dessutom `payments` och `posts.payment_id`. Auktionen har egna display- och säljåtgärder.

De flesta serverfunktioner kan nås via rutter i `uaf.py` och tilläggens registreringsfunktioner. Jinja-mallarna förutsätter deras endpointnamn och, i vissa fall, hjälpfunktioner från tilläggen. JavaScript anropar bland annat postuppslag, displaystatus, senaste försäljning och Swish-QR. Det finns därför skäl att spara en jämförelse av Flask-appens URL-karta och endpointnamn när rutter flyttas.

## Applikationsstart, wrappers och importberoenden

- `run_dev.py` och `uaf.wsgi` registrerar samma tolv tillägg i samma ordning med två separata listor. `uaf.wsgi` lägger dessutom till en hårdkodad sökväg i `sys.path`. Direktstart av `uaf.py` och README:s exempel med bara `from uaf import app as application` registrerar enbart grundappen. Vissa mallar och rutter förutsätter att tilläggen har registrerats.
- Tillägg som `display_state`, `email_confirmation`, `extra_labels`, `latest_sale` och `result_email` importerar tillbaka `uaf`. Ingen direkt cirkulär import behövs för nuvarande startkedja eftersom `uaf.py` saknar import av dessa tillägg. Om registreringen flyttas in i `uaf.py` behöver de omvända beroendena hanteras uttryckligen.
- Flera tillägg ersätter funktioner i `app.view_functions`. `create_event` omsluts av flera moduler för att nollställa tillstånd, uppdatera schema eller fylla i standardvärden. Både postgränser och extraetiketter omsluter massregistreringen. `extra_labels.register_routes` modifierar dessutom `uaf.get_labels_pdf` globalt. Registreringsordningen är därmed en del av beteendet, även för kod som anropar den utbytta funktionen direkt.
- SMTP finns både som ett äldre notifieringsflöde i `uaf.send_email` och i `smtp_email.py` för tillägg. Flask-testklienten kan testa behörigheter och formulär med syntetisk konfiguration och spärrade SMTP-, Swish- och utskriftsanrop.

## Databas och transaktioner

| Nuläge | Föreslagen inriktning |
| --- | --- |
| Direktanslutningar via `sqlite3.connect` använder antingen `uaf.DATABASE`, appens konfiguration eller fristående verktygsparametrar. Många anslutningar förlitar sig på att objektet städas upp efter användning. `with conn` hanterar en transaktion men stänger inte anslutningen. | En gemensam upplösning av databassökvägen, deterministisk stängning och tydliga transaktionsgränser. Behåll uttrycklig skrivlåsning där operationen kräver det. |
| `payment_records.py` använder `BEGIN IMMEDIATE` samt explicit commit och rollback för att skydda referenser och undvika delvis bekräftade köp. Tokenflödena använder motsvarande låsning vid förbrukning av engångstoken. | Lägg tester runt rollbacks, omläsning eller omkörning och transaktioner där flera rader uppdateras innan databasåtkomsten flyttas. |
| `make_database.py` skapar grundtabeller med exempeldata. `create_event` skapar om delar av samma schema och flera wrappers rensar sina tabeller efter grundrutten i egna transaktioner. `generate_fake_data.py` lägger till data i en befintlig databas. | Definiera en versionshanterad väg för ny och befintlig databas. Behandla det avsiktligt destruktiva verksamhetsflödet för nytt evenemang som en separat operation, med samordnade transaktioner. |
| Tillägg kör `CREATE TABLE IF NOT EXISTS`, `PRAGMA table_info`, villkorlig `ALTER TABLE` och ibland uppdatering av data vid start eller under anrop. Utökningarna omfattar extraetiketter och historiska avgifter, betalningar, postgräns och trigger, displaystatus samt säkerhetstoken. | Testa nya databaser, äldre och delmigrerade scheman, upprepad körning och rollback. Flytta schemaändringarna bort från läs- och skrivvägarna efter att båda databasgenerationerna täcks av tester. |

## Risker att kontrollera med regressionstester

- Grundvyn för vanlig massregistrering hämtar status för föranmälan till mallen efter att POST-data har behandlats. En separat kontroll av muterande anrop behövs inför [#116](https://github.com/Perrow/uaf_auction/issues/116).
- Extraetikettens edit-wrapper gör en egen skrivning efter att grundvyn svarat, utan ett uttryckligt besked om att redigeringen tilläts. Massregistreringens wrapper härleder vilka ID:n den skapade genom två separata läsningar med grundvyn emellan. Testa nekade ändringar och bevara kopplingen mellan en post, dess etikett och avgift även vid samtidig registrering.
- Grundrutten för auktion kan markera en tidigare såld post som osåld utan att nollställa `sold_price`. Den ekonomiska rapporten väljer sålda rader efter positivt pris och hämtar kategorisammanställningar per försäljningssätt. Kontrollera avsedd hantering av sådana rader tillsammans med [#118](https://github.com/Perrow/uaf_auction/issues/118).
- I den kartlagda committen finns ingen versionshanterad pytest-/unittest-svit eller GitHub Actions-konfiguration. `latest_sale.py` är applikationskod och `generate_fake_data.py` är ett utvecklingsverktyg. Underlaget för [#127](https://github.com/Perrow/uaf_auction/issues/127) bör omfatta båda startvägarna, temporära SQLite-filer och scenarier med äldre schema.

## Tidigare branch med modernisering i namnet

`modernisering-issue-42-lock-printed-posts` vid `29c63ef5a3780df52fdb7de1c50ea97468b8f444` har fem egna commits efter det gemensamma ursprunget `12dfbaf4810e60437e140548b23aff274cd8f3a3`. Branchens ändringar lägger till en wrapper runt `edit_post`, registrerar den vid båda startvägarna och anpassar postlistorna. Se [pull request #66](https://github.com/Perrow/uaf_auction/pull/66).

Arbetet är relevant när [#42](https://github.com/Perrow/uaf_auction/issues/42) genomförs. Kontrollera villkoren på aktuell kod först. Wrappern spärrar även administratörer och använder endast flaggan `label_printed`, medan uppdraget kräver att administratörer får ändra utskrivna poster och att informationen om en befintlig fysisk etikett bevaras. Branchens diff innehåller inga ändringar för gemensam applikationsstart, databasstruktur eller automatiserade tester.

## Rekommenderad utvecklingsordning

1. **[#127](https://github.com/Perrow/uaf_auction/issues/127)**. Kör den fullständiga, isolerade regressionstestsviten mot den nuvarande applikationen före omstruktureringen. Spara bascommit och resultat.
2. **[#128](https://github.com/Perrow/uaf_auction/issues/128)**. Samla Flask-konfiguration, inloggning, route-registrering och startordning på en plats. Låt lokal start och WSGI använda samma ingång. Testa URL-kartan och att mallenamn och endpointnamn fortsätter fungera.
3. **[#129](https://github.com/Perrow/uaf_auction/issues/129)** och **[#132](https://github.com/Perrow/uaf_auction/issues/132)**. Inför delad SQLite-åtkomst och gemensam migreringskörning. Testa delmigrerade databaser och att radering eller återställning begränsas till avsedd operation.
4. **[#130](https://github.com/Perrow/uaf_auction/issues/130)** och **[#131](https://github.com/Perrow/uaf_auction/issues/131)**. Flytta rutter i små grupper för inloggning, säljare, poster, auktion/displayer, fastpris, etiketter, rapporter och administration. Låt route-lagret översätta HTTP- och formulärdata till explicit verksamhetslogik. Börja med välavgränsade funktioner och flytta därefter de sammanlänkade skrivflödena för registrering, etiketter, försäljning och evenemang.
5. Kör hela regressionstestsviten och dokumentera kontroller på testsiten. Gå sedan vidare med behörigheter och föranmälan före separata nummerserier och posternas livscykel. Planera kassa, kvitton och försäljningshistorik tillsammans så att ändringarna delar transaktionsmodell.

Kontrollera vid varje flytt att HTML-mallar och JavaScript når samma rutter som tidigare, att behörighetsbeslut fattas före skrivningar och att utskriftsstatus, etikettavgifter och rapportunderlag fortsätter avse samma post.
