# EuroBonus-bevakning från Stockholm

Söker varje dag efter bonusresor (EuroBonus-poäng) från Stockholm Arlanda, både enkelresor
och tur och retur, i ekonomi och business. Programmet sparar historik och jämför dagens pris
med det normala, till exempel *"Idag kostar en resa till Rom 42 % mindre än vanligt"*.
Varje morgon skickas ett mejl med de extra billiga resorna. Aruba följs alltid och
finns med i varje mejl.

Allt körs gratis på GitHub: **GitHub Actions** gör sökningen och **GitHub Pages** visar
statistiken.

## Kom igång (ca 15 min)

1. **Skapa ett repo.** Logga in på github.com, skapa ett nytt **publikt** repo (t.ex.
   `eurobonus-bevakning`) och ladda upp alla filer i den här mappen, även `.github`. GitHub Pages är gratis
   för publika repon. Mejladresser och lösenord läggs som krypterade hemligheter och syns
   aldrig publikt.
2. **Lägg in mejlserver.** Gå till *Settings → Secrets and variables → Actions → New repository
   secret* och lägg in:

   | Hemlighet | Exempel (Gmail) |
   |---|---|
   | `SMTP_HOST` | `smtp.gmail.com` |
   | `SMTP_PORT` | `587` |
   | `SMTP_USER` | `dittkonto@gmail.com` |
   | `SMTP_PASSWORD` | ett **app-lösenord** (Google-konto → Säkerhet → Applösenord, kräver tvåstegsverifiering) |
   | `MAIL_TO` | `du@exempel.se` (kan också ändras på webbsidan) |

3. **Slå på webbsidan.** Gå till *Settings → Pages → Build and deployment*, välj *Deploy from a
   branch*, gren `main` och mapp `/docs`. Sidan hamnar på
   `https://<användarnamn>.github.io/eurobonus-bevakning/`.
4. **Kör första sökningen.** Öppna fliken *Actions → Daglig EuroBonus-bevakning → Run workflow*.
   Sedan körs den automatiskt varje morgon kl. 06:17 svensk vintertid (07:17 sommartid).

## Webbsidan

* **Idag** visar extra billiga resor och Aruba-läget.
* **Alla resor** är en tabell som går att filtrera och sortera. Klicka på en rad för att se
  prishistoriken mot normalpriset.
* **Inställningar** är där du skriver in mejladress(er) och tröskel. Första gången behöver du en
  GitHub-token: *Settings (ditt konto) → Developer settings → Fine-grained tokens*. Välj bara
  detta repo och ge *Secrets*, *Variables* och *Actions* behörigheten *Read and write*. Sätt ett
  utgångsdatum. Tokenen sparas inte, så ha den i en lösenordshanterare och klistra in den när du
  ändrar något. Mejladresserna krypteras innan de skickas till GitHub. Lämnar du mejlfältet tomt
  behålls nuvarande mottagare. Där finns också knappen **Kör sökning nu**.

## Säkerhet

Gör detta på dina konton:

* Slå på tvåstegsverifiering på GitHub.
* Använd ett separat mejlkonto för utskicken, med app-lösenord.
* Skriv lösenord bara i GitHubs formulär för hemligheter, aldrig i en fil i repot.

Det här ingår i koden:

* Webbsidan har en säkerhetspolicy (CSP): bara sidans egna skript körs, och skripten kan bara
  anropa sidan själv och GitHubs API. All data escapas innan den visas.
* Jobbet som besöker SAS kan bara läsa repot. Ett separat jobb sparar de två datafilerna.
* GitHub Actions och Python-paket är låsta till exakta versioner (`requirements-lock.txt` med
  kontrollsummor). Dependabot föreslår uppdateringar; läs igenom dem innan du godkänner.
* Misslyckade mejlutskick loggar bara feltypen, inte adresser.

Kvar att känna till: repot är publikt, så kod, prishistorik och körloggar syns för alla.

## Så räknas "billigare än vanligt"

* För varje kombination av destination, resetyp och klass sparas dagens **billigaste** hittade
  erbjudande i `data/history.json`.
* **Effektiv kostnad** är poäng × `sek_per_point` (standard 0,08 kr) plus skatter och avgifter.
  Det gör att en resa med låga poäng men höga avgifter jämförs rättvist.
* **Normalpris** är medianen av de senaste 60 dagarna. Jämförelser börjar efter 5 dagars
  historik, så statistiken blir bra först efter ungefär en vecka.
* En resa räknas som **extra billig** när den ligger minst X % under normalt (standard 30 %,
  ändras på webbsidan). Den markeras också när bonusplatser dyker upp igen efter flera dagar
  utan.

Bra att veta: SAS poängpriser följer en fast tabell. Stora prisfall kommer därför oftast från
**poängkampanjer**, **lägre avgifter** eller att **platser plötsligt släpps**.

## Anpassa

Allt finns i `config.yaml`: destinationer, `always_include` (Aruba), datum som provas,
antal nätter för tur och retur, klasser, om partnerflyg ska med, tröskel och mejlinställningar.
Sätt `send_when_no_deals: false` om du bara vill ha mejl de dagar det finns fynd.

Sökningen öppnar tur och retur-sökningar hos SAS (destinationer × datum × antal nätter). Med
standardinställningarna blir det ungefär 400 sökningar och 60–90 minuters körtid per dag.
Enkelresan ARN→destination tas från utresan i samma sökning.

**Aruba:** SAS flyger inte dit själva, så resan bokas med partner (KLM via Amsterdam, SkyTeam).
Därför måste `include_partners: true` vara påslaget. Om SAS webbplats inte visar partnerresan
för en sökning står det "Inga bonusplatser" för Aruba den dagen.

## Om SAS ändrar sin sida

SAS har ingen öppen API för bonusresor. Programmet öppnar därför bonussöket på flysas.com i en
riktig (dold) webbläsare och läser priserna som sidan själv hämtar. Tolkningen är byggd för att
tåla mindre ändringar, men om SAS byter format eller börjar blockera händer något av detta:

* Loggen i Actions skriver `VARNING: inga priser kunde tolkas` eller `SAS verkar blockera`.
* Råsvaren sparas som artefakten **sas-raw** på körningen i 7 dagar. Ladda ned dem och justera
  `bevakning/sources/sas.py` (nyckelnamnen överst i filen), eller be Claude göra det utifrån
  en sådan fil.

Det finns också ett stabilare alternativ: Seats.aero (betaltjänst med API som stödjer EuroBonus).
Lägg i så fall till en ny källa i `bevakning/sources/` med samma `fetch()`-gränssnitt.

Tänk på att automatiska sökningar kan strida mot SAS användarvillkor. Håll nere antalet
sökningar och pausen (`request_delay_seconds`) på en rimlig nivå.

## Testa lokalt

```bash
pip install -r requirements.txt
python -m playwright install chromium
python tests/test_bevakning.py                                      # enhetstester
python -m bevakning.main --source demo --seed-demo 45 --no-mail --preview mejl.html
python -m http.server -d docs                                       # öppna http://localhost:8000
```

`--source demo` använder påhittad data. **Ta bort `data/history.json` och `docs/data.json`
efteråt** så att demodata inte blandas med riktiga priser.
