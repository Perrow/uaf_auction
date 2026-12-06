# Verifiering på testsiten

Använd en kopia med syntetiska data eller en särskild testdatabas. Kör `python -m pytest -q` från den commit som ska driftsättas och spara testresultatet.

- Starta genom serverns WSGI-ingång. Öppna startsidan, logga in som säljare och administratör och kontrollera vilka sidor respektive konto når.
- Registrera och redigera en auktionspost och en fastprispost. Kontrollera säljarlistan, incheckningen och vyn Alla poster.
- Stäng föranmälan. Kontrollera vad säljaren kan göra och att administratören fortfarande kan redigera poster och använda inlämning, kassa, displayer och rapporter.
- Förhandsvisa en vanlig etikett och en extraetikett. Jämför med etikett-PDF. Skriv ut ett provark på testskrivaren och verifiera arkets placering, text och streckkod.
- Registrera en post med för lång etiketttext. Kontrollera båda förhandsvisningarna och priset. Prova att avbryta, fortsätta utan extraetikett och välja extraetikett. Kontrollera också att dialogen uteblir när texten ryms eller extraetikett redan är vald.
- Bekräfta att nya tillfällen börjar med auktionspost 1 och fastprispost 1000. Kontrollera att serierna återställs vid nytt tillfälle. Prova att skanna en fyrsiffrig fastprisetikett. Hämta etikett-PDF, registrera en ny post och markera PDF:ens etiketter som utskrivna. Den nya posten ska fortfarande vara omarkerad.
- Öppna auktionsvyn och både huvud- och nästa-displayen. Testa postuppslag och registrera en syntetisk auktionsförsäljning. Kontrollera senaste försäljningen på displayen.
- Testa kassans streckkodsläsare och tangentkommandon. Kontrollera den genererade Swish-QR-koden med ett testnummer och avbryt innan en betalning görs.
- Tilldela rollen Kassa från säljarhanteringen. Logga in i en separat session och kontrollera startsidan, menyerna samt blockering vid direktnavigering till rapporter, databas och Mina poster.
- Öppna säljardialogen med mus, pekskärm och tangentbord. Kontrollera stängning med Escape och fortsättning från samma säljarad. Filtrera Alla poster på fastpris och sortera samtidigt på vetenskapligt namn.
- Sätt en tillfällig stopptid i svensk tid. Kontrollera att nyregistrering avvisas vid stopptiden och att redan registrerade poster går att redigera så länge föranmälan är manuellt öppen.
- Hämta etiketter för en enskild säljare, välj Avstå och kontrollera att statusen är kvar. Hämta igen och bekräfta. Kontrollera att en annan säljares etiketter har kvar sin status. Jämför provarket med förhandsvisningen och kontrollera säljarens namn och nummer vid sid- och radbrytningar.
- Kontrollera att en säljare spärras från att redigera en utskriven post. Redigera samma post som administratör och kontrollera flaggan igen. Ta bort posten som säljare och kontrollera att den försvinner från säljarlistan och nya etikett-PDF:er, samtidigt som postnumret kan läsas i kassan eller på displayen.
- Registrera en syntetisk auktionstransaktion och korrigera den som administratör. Kontrollera rapportbelopp, senaste försäljningen och att en korrigering av en post med registrerad betalning spärras.
- Registrera flera syntetiska fastprisförsäljningar. Kontrollera att historiken visar rätt ordning och att automatisk uppdatering lämnar pågående inmatning och fokus kvar.
- Kontrollera inlämningskvitto, ekonomirapport och betalningsrapport med syntetiska belopp och etikettavgifter.
- Konfigurera SMTP till en testbrevlåda. Förhandsgranska ett meddelande om flera poster, kontrollera mottagaren och verifiera att ett skickat testmeddelande visas i utskickshistoriken.
- Byt e-postadress för ett testkonto. Kontrollera att den gamla adressen fungerar fram till bekräftelse och att tidigare återställningslänkar upphör att gälla efter bytet.
- Verifiera att kopian av en äldre databas behåller poster och säljare vid uppgraderingen. Starta sedan om appen en gång till och kontrollera att data är oförändrade.

# Kontrollista före framtida produktionsdriftsättning

- Fastställ commit och testresultat för releasekandidaten. Utför den manuella verifieringen först på testsiten.
- Säkerhetskopiera produktionsdatabasen och konfigurationen och verifiera att kopian kan återläsas. Förbered återställning av kod, konfiguration och databas tillsammans.
- Kontrollera att WSGI-filen laddar `application.get_application()` och att kodkatalogen är tillgänglig vid import. Vid serverlokal WSGI behövs en engångsändring. Repositoryts `uaf.wsgi` innehåller den nya startvägen.
- Kontrollera den konfigurerade SQLite-sökvägen, rättighet att skriva till filen och dess katalog, samt att webbservern använder rätt Pythonmiljö och applikationsberoenden.
- Planera övergången till en tid utan försäljning eller registrering. Stoppa den gamla appen före första uppstart med den nya koden så att skrivningar inte pågår under bytet.
- Spara båda nummerserierna tillsammans med databasen. Ett nytt tillfälle återställer nummerserierna till 1–999 respektive 1000–9999. Gamla etiketter får inte användas vid nästa tillfälle. Vid eventuell återläsning av en tidigare säkerhetskopia behöver även postnummer som tilldelats efter kopian beaktas innan fler etiketter skapas.
- Efter uppstart, verifiera loggar, schemaversion, inloggning och ett läsprov av befintliga poster. Vid återställning behöver försäljningar som registrerats efter säkerhetskopian hanteras innan databasen ersätts.

# Framtida integration i master

Öppna en PR från `modernisering` till `master` när releasekandidaten är godkänd. Kontrollera aktuellt grenläge och kör Actions på PR:ens sammanförda kod. Länka de färdigimplementerade ärendena med `Closes #NNN` i den PR:en så att GitHub kan stänga dem vid merge till standardbranchen. Produktionsdriftsättning beslutas separat.

## Digitalt kvitto vid fastpris

- Generera Swish-QR med fler än en testpost. Kontrollera att meddelandet innehåller både betalningsreferens och kvittokod.
- Upprepa QR för samma korg och kontrollera att koden är densamma. Avbryt med kassans knapp eller ESC och kontrollera att en ny QR ger en ny kod.
- Bekräfta ett köp med kassans testflöde. Öppna Hämta kvitto i en separat webbläsarsession utan inloggning och kontrollera postnummer, priser och summa.
- Verifiera med testkassa och en verklig mobil före produktionsdrift. Automatiserade tester ersätter Swish med en lokal testdubbel.
