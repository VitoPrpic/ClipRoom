# Cliproom u Angularu

Cliproom pretvara snimke s YouTubea u MP4 ili MP3. Angular prikazuje obrazac, a Python obrađuje snimku na računalu na kojem radi poslužitelj.

## Pokretanje na Windowsu

1. U mapi u kojoj su `app.py` i `package.json` otvori terminal u VS Codeu ili PowerShell. Ako si preuzeo kod s GitHuba, instaliraj Node.js 24 i pokreni `npm ci` pa `npm run build` da nastane mapa `dist/browser`.
2. Trebaju ti Python 3.11 ili noviji, FFmpeg i ffprobe. Provjeri ih naredbama `py --version`, `ffmpeg -version` i `ffprobe -version`. Ako ti nedostaje FFmpeg, možeš ga instalirati naredbom `winget install --id Gyan.FFmpeg -e`, a zatim ponovno otvori terminal.
3. Za dohvat snimki instaliraj PyTubeFix prema [uputama za povezivanje s YouTubeom](#povezivanje-s-youtubeom) i pokreni aplikaciju.

Otvori [Cliproom na ovom računalu](http://127.0.0.1:8765). Zalijepi poveznicu u **YouTube link**, odaberi format i kvalitetu pa klikni **Convert to MP4** ili **Convert to MP3**. Zaustavi poslužitelj tipkama Ctrl+C.

Python poslužuje gotovu verziju iz mape `dist/browser`. Kad je ta mapa već izgrađena, za pokretanje ti ne treba Node.js. Na Linuxu i macOS-u pokreni `python3 app.py` uz instaliran FFmpeg i ffprobe.

## Privatni pristup

U pregledniku se otvara standardni prozor za prijavu. Korisničko ime je `cliproom`. Koristi zasebnu nasumičnu lozinku od barem 20 znakova i čuvaj je u upravitelju lozinki. Tko ima tu lozinku može koristiti aplikaciju. Ova prijava ne pristupa Google računu i ne koristi YouTube kolačiće.

1. Na Railwayu odaberi servis ClipRoom i otvori **Variables → New Variable**. Za naziv upiši `CLIPROOM_PASSWORD`, a vrijednost unesi samo tamo. Nemoj spremati vrijednost u izvorni kod, Git ili URL.
2. U izborniku uz varijablu odaberi **Seal** i primijeni promjene. [Upute za Railway varijable](https://docs.railway.com/variables#sealed-variables)
3. Objavi verziju s provjerom lozinke. Sama varijabla ne štiti staru verziju. Za provjeru spremnosti servisa koristi putanju `/healthz`.
4. U privatnom prozoru otvori svoju HTTPS adresu i provjeri da preglednik traži prijavu. Nakon prijave otvori i `/api/status`. Za pristup putem interneta koristi isključivo HTTPS.

Prijava štiti sučelje, njegove datoteke i API. Jedino je `/healthz` dostupan bez prijave i vraća samo podatak o spremnosti. Ako postaviš `PORT` ili `RAILWAY_PUBLIC_DOMAIN` bez lozinke, aplikacija vraća HTTP 503. Nakon pet pogrešnih prijava s iste adrese unutar minute pričekaj do minute prije novog pokušaja.

Preglednik može pamtiti prijavu. Na dijeljenom uređaju koristi privatni prozor, odbij spremanje lozinke i nakon upotrebe zatvori sve privatne prozore. Za promjenu lozinke promijeni varijablu na Railwayu i ponovno objavi servis.

Pri izravnom lokalnom pokretanju na `127.0.0.1:8765` prijava je opcionalna. Ako je želiš isprobati, prije pokretanja Pythona postavi `CLIPROOM_PASSWORD` u tom terminalu. U PowerShellu 7 možeš upotrijebiti `$env:CLIPROOM_PASSWORD = Read-Host -MaskInput "Lozinka za ClipRoom"`. Nakon zaustavljanja obriši vrijednost iz terminala naredbom `Remove-Item Env:CLIPROOM_PASSWORD`.

## Mrežne postavke i Docker

Bez varijable `PORT` poslužitelj sluša na `127.0.0.1:8765`. Ako je `PORT` postavljen, sluša na `0.0.0.0` na tom portu. U tom načinu rada dostupna je samo pretvorba preko poveznice. Priloženi Dockerfile gradi Angular iz mape `src/` i u istom spremniku pokreće Python s alatima za obradu.

Za lokalnu provjeru spremnika u PowerShellu 7 upotrijebi privremenu testnu lozinku.

```powershell
docker build -t cliproom .
$env:CLIPROOM_PASSWORD = Read-Host -MaskInput "Testna lozinka"
docker run --rm -e PORT=8080 -e CLIPROOM_PASSWORD -p 127.0.0.1:8080:8080 cliproom
Remove-Item Env:CLIPROOM_PASSWORD
```

Otvori [lokalnu stranicu](http://127.0.0.1:8080) i [provjeru spremnosti](http://127.0.0.1:8080/healthz). Putanja `/healthz` provjerava postavke prijave, izgrađene datoteke i potrebne alate. Ne kontaktira YouTube.

Railway prosljeđuje javnu domenu preko [varijable RAILWAY_PUBLIC_DOMAIN](https://docs.railway.com/variables/reference). Vrijednost je ime domene bez protokola i putanje. Ako si domenu dodao nakon pokretanja spremnika, ponovi deploy kako bi je aplikacija učitala. Aplikacija prihvaća POST zahtjeve iz preglednika samo s odgovarajućeg HTTPS izvora. Provjera izvora ne ograničava pristup pojedinim korisnicima.

Prije javne objave provjeri [pravila Railwaya](https://railway.com/legal/acceptable-use) i [odgovor podrške o preuzimanju s YouTubea](https://station.railway.com/questions/you-tube-downloader-allowed-628b3f9a). Potvrdi s podrškom dopuštaju li takvu uslugu i ograniči pristup prije javnog korištenja.

## Razvoj u VS Codeu

Ostavi prvi terminal s Pythonom otvoren. Za razvoj je korišten Node.js 24 s npm-om. U drugom terminalu, u istoj mapi, pokreni sljedeće naredbe.

```powershell
npm ci
npm start
```

Otvori [Angular na portu 4200](http://127.0.0.1:4200). Kad spremiš promjenu u `src`, razvojni poslužitelj osvježava prikaz. Naredba `npm ci` instalira verzije iz datoteke `package-lock.json`. Potrebna je pri prvom pokretanju ili nakon promjena ovisnosti. Angular CLI je uključen u projekt.

| Želim | Postupak |
| --- | --- |
| Isprobati priloženu verziju | Pokreni `.\.venv\Scripts\python.exe app.py` i otvori port 8765. |
| Mijenjati Angular | Uz Python pokreni `npm start` i otvori port 4200. |
| Prikazati promjene i na portu 8765 | Pokreni `npm run build` i osvježi stranicu na portu 8765. |
| Provjeriti backend | Pokreni `py -m unittest -v` u mapi s datotekom `test_cliproom.py`. |

Uređuj datoteke iz mape `src`. Angular pri svakom buildu ponovo stvara `dist`. Ako mijenjaš Python kod, zaustavi pa ponovno pokreni `py app.py`.

## Kako je tvoj JavaScript postao Angular

| Izvorni projekt | Angular verzija | Što se događa |
| --- | --- | --- |
| `web/index.html` | `src/index.html` i `src/app/app.component.html` | Osnovna stranica učitava komponentu koja prikazuje obrazac. |
| `web/style.css` | `src/styles.css` | Zajednički stilovi za obje komponente. |
| `byId('url').value` | `[(ngModel)]="url"` | Unos se čuva u svojstvu komponente. |
| `setFormat()` | `format`, `qualities` i `quality` | Signali povezuju format s dostupnim kvalitetama. |
| `form.onsubmit` | `(ngSubmit)="convert()"` | Klik ili Enter pokreće provjeru unosa i slanje zahtjeva. |
| `fetch()` | `src/app/cliproom.service.ts` | Servis dohvaća status i šalje POST preko HttpClienta. |
| `document.createElement()` | `src/app/result.component.html` | Angular prikazuje odgovarajući player i poveznicu za spremanje. |

Neki `id` atributi su još tu. Primjerice, `id="url"` povezuje unos s oznakom `<label for="url">`. Klik na oznaku postavlja fokus u polje.

## Prati jedan klik od gumba do preuzimanja

Za početak u VS Codeu otvori `src/app/app.component.html` i `src/app/app.component.ts` jedan pokraj drugoga.

1. **Zalijepi poveznicu.** Polje **YouTube link** preko `[(ngModel)]="url"` sprema unos u svojstvo `url`.
2. **Pogledaj kvalitetu.** Za MP4 petlja `@for` prikazuje 720p i 360p.
3. **Promijeni format u MP3.** `[(ngModel)]="format"` povezuje izbor s komponentom. `computed` izračuna opcije 192 i 128. `linkedSignal` vrati odabir na prvu opciju, a zatim možeš ručno izabrati 128.
4. **Klikni Convert to MP3.** `(ngSubmit)` pokreće metodu `convert()`. Signal `busy` preko `[disabled]="busy()"` privremeno zaključava obrazac. Blok `finally` omogućuje novi pokušaj i nakon greške.
5. **Pronađi zahtjev.** U `src/main.ts` je registriran `provideHttpClient()`. U `cliproom.service.ts` se taj klijent koristi za slanje POST zahtjeva. Komponenta s `firstValueFrom` čeka jedan odgovor pomoću `await`. Za dohvat statusa u `ngOnInit` vidiš primjer korištenja `.subscribe()`.
6. **Prati rezultat.** Poziv `result.set(...)` sprema datoteku, format i opis obrade. Blok `@if (result(); as clip)` prikazuje `<app-result [clip]="clip" />`. Lijevi `[clip]` je ulaz djeteta, a desni `clip` podatak roditelja.
7. **Spremi datoteku.** U `result.component.ts` se za datoteku stvara privremeni URL. U `result.component.html` isti URL koriste player i poveznica za preuzimanje. Kad promijeniš odabir, komponenta se uklanja i `URL.revokeObjectURL` oslobađa URL. Zato rezultat spremi prije promjene.

## Što putuje mrežom

Pritisni F12 i otvori karticu **Network**. Pošalji obrazac i klikni zahtjev **convert**. Za MP3 od 192 kbps vidjet ćeš `POST /api/convert?source=youtube&format=mp3&quality=192`. U zaglavlju zahtjeva je `X-Cliproom: 1`.

Sučelje šalje `source=youtube` i URL kao tekst u tijelu zahtjeva. Samo lokalni Python API bez varijable `PORT` podržava `file` i `demo` za izravne zahtjeve.

`responseType: 'blob'` omogućuje primanje datoteke. `observe: 'response'` omogućuje čitanje zaglavlja `X-Processing`, koje opisuje obradu. Ako Python pošalje JSON s greškom, `errorMessage()` prvo pročita tekst iz Bloba.

Na portu 8765 sučelje i API dijele adresu. Pri razvoju `proxy.conf.mjs` prosljeđuje zahtjeve za `/api` s porta 4200 Pythonu. Za POST provjerava lokalno podrijetlo zahtjeva prije prilagodbe zaglavlja. Nema potrebe uključivati javni CORS.

## Tri kratke vježbe

- U predlošku promijeni tekst `'Convert to '` u `'Pretvori u '`. Nakon spremanja promijeni format i prati tekst gumba.
- Odaberi MP4 pa promijeni kvalitetu sa 720p na 360p.
- Odaberi MP3 i provjeri kako se mijenjaju ponuđene brzine prijenosa.

## Povezivanje s YouTubeom

Koristi samo javne snimke koje smiješ preuzeti i pretvarati. Pokreni ove naredbe u PowerShellu u mapi projekta. PyTubeFix instalira vlastiti Node.js kao Python ovisnost.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -U -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Za sljedeća pokretanja koristi posljednju naredbu. Python pokreće `youtube_fetch.py` s vremenskim ograničenjem od 150 sekundi. Za MP3 prednost ima zaseban zvučni zapis. Za MP4 FFmpeg može spojiti zasebnu sliku i zvuk tijekom pretvorbe.

## Ako nešto zapne

- **Server unavailable** znači da trebaš provjeriti radi li Python na portu 8765. U pregledniku možeš otvoriti [status alata](http://127.0.0.1:8765/api/status).
- Ako je `downloader` postavljen na `false`, provjeri postoji li `youtube_fetch.py` i je li PyTubeFix instaliran u istom virtualnom okruženju u kojem pokrećeš aplikaciju.
- Ako YouTube zatraži prijavu ili potvrdu, dohvat se prekida prije pretvorbe. Lozinka za Cliproom služi samo za pristup aplikaciji.
- Ako je `ffmpeg` postavljen na `false`, provjeri vidi li terminal obje naredbe, `ffmpeg` i `ffprobe`, pa ponovno pokreni poslužitelj. Za sve opcije obrade trebaš podršku za libx264, AAC i libmp3lame.
- Ako PowerShell blokira `npm.ps1`, iste naredbe na Windowsu možeš pokrenuti kao `npm.cmd ci` i `npm.cmd start`.
- Snimke smiju trajati do 10 minuta, a ograničenje za ulaznu i izlaznu datoteku je 100 MiB. Aplikacija obrađuje jednu snimku odjednom. Razvojni poslužitelj na portu 4200 koristi samo lokalno.
