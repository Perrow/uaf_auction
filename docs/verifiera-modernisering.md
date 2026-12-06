# Verifiering på testsiten

Använd en kopia med syntetiska data eller en särskild testdatabas. Kör `python -m pytest -q` från den commit som ska driftsättas och spara testresultatet.

- Starta genom serverns WSGI-ingång. Öppna startsidan, logga in som säljare och administratör och kontrollera vilka sidor respektive konto når.
- Registrera och redigera en auktionspost och en fastprispost. Kontrollera säljarlistan, incheckningen och vyn Alla poster.
- Stäng föranmälan. Kontrollera vad säljaren kan göra och att administratören fortfarande kan redigera poster och använda inlämning, kassa, displayer och rapporter.
- Förhandsvisa en vanlig etikett och en extraetikett. Jämför med etikett-PDF. Skriv ut ett provark på testskrivaren och verifiera arkets placering, text och streckkod.
- Bekräfta att nya fastprisposter normalt börjar vid 100000 och att auktionsserien fortsätter på nästa lediga nummer. Prova att skanna en äldre etikett och en ny fastprisetikett med sex siffror. Hämta etikett-PDF, registrera en ny post och markera PDF:ens etiketter som utskrivna. Den nya posten ska fortfarande vara omarkerad.
- Öppna auktionsvyn och både huvud- och nästa-displayen. Testa postuppslag och registrera en syntetisk auktionsförsäljning. Kontrollera senaste försäljningen på displayen.
- Testa kassans streckkodsläsare och tangentkommandon. Kontrollera den genererade Swish-QR-koden med ett testnummer och avbryt innan en betalning görs.
- Kontrollera inlämningskvitto, ekonomirapport och betalningsrapport med syntetiska belopp och etikettavgifter.
- Verifiera att kopian av en äldre databas behåller poster och säljare vid uppgraderingen. Starta sedan om appen en gång till och kontrollera att data är oförändrade.

# Kontrollista före framtida produktionsdriftsättning

- Fastställ commit och testresultat för releasekandidaten. Utför den manuella verifieringen först på testsiten.
- Säkerhetskopiera produktionsdatabasen och konfigurationen och verifiera att kopian kan återläsas. Förbered återställning av kod, konfiguration och databas tillsammans.
- Kontrollera att WSGI-filen laddar `application.get_application()` och att kodkatalogen är tillgänglig vid import. Vid serverlokal WSGI behövs en engångsändring. Repositoryts `uaf.wsgi` innehåller den nya startvägen.
- Kontrollera den konfigurerade SQLite-sökvägen, rättighet att skriva till filen och dess katalog, samt att webbservern använder rätt Pythonmiljö och applikationsberoenden.
- Planera övergången till en tid utan försäljning eller registrering. Stoppa den gamla appen före första uppstart med den nya koden så att skrivningar inte pågår under bytet.
- Spara båda nummerserierna tillsammans med databasen. Ett nytt tillfälle i samma databas återanvänder inga nummer som registrerats sedan nummerserierna infördes. Vid eventuell återläsning av en tidigare säkerhetskopia behöver även postnummer som tilldelats efter kopian beaktas innan fler etiketter skapas.
- Efter uppstart, verifiera loggar, schemaversion, inloggning och ett läsprov av befintliga poster. Vid återställning behöver försäljningar som registrerats efter säkerhetskopian hanteras innan databasen ersätts.

# Framtida integration i master

Öppna en PR från `modernisering` till `master` när releasekandidaten är godkänd. Kontrollera aktuellt grenläge och kör Actions på PR:ens sammanförda kod. Länka de färdigimplementerade ärendena med `Closes #NNN` i den PR:en så att GitHub kan stänga dem vid merge till standardbranchen. Produktionsdriftsättning beslutas separat.

## Digitalt kvitto vid fastpris

- Generera Swish-QR med fler än en testpost. Kontrollera att meddelandet innehåller både betalningsreferens och kvittokod.
- Upprepa QR för samma korg och kontrollera att koden är densamma. Avbryt med kassans knapp eller ESC och kontrollera att en ny QR ger en ny kod.
- Bekräfta ett köp med kassans testflöde. Öppna Hämta kvitto i en separat webbläsarsession utan inloggning och kontrollera postnummer, priser och summa.
- Verifiera med testkassa och en verklig mobil före produktionsdrift. Automatiserade tester ersätter Swish med en lokal testdubbel.
