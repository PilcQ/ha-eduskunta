# Eduskunta API notes

Checked 16 December 2026.

## Which API

The integration uses the **new** API at `https://api.eduskunta.fi/api/v1` ([docs](https://api.eduskunta.fi/), spec at `/openapi.json`). It went live in late November 2026 and is near real time: votes appear within minutes.

The old `https://avoindata.eduskunta.fi/api/v1/tables/...` API no longer updates (its newest votes are from 23 October 2026 and speeches from September 2025). Don't use it.

Limits: 180 GET and 90 POST requests per minute per IP. POST search returns at most 10,000 results; larger exports use dataset jobs (NDJSON).

## Endpoints used

| Purpose | Request |
| --- | --- |
| Sitting MPs for the config flow | `GET reference-data/kansanedustajat` (rows with `aktiivinen: true`) |
| MP profile | `GET kansanedustajat/{henkilonro}` |
| Current electoral term | `GET reference-data/vaalikaudet` (row without `loppupvm`) |
| Newest votes and history | `POST search` with `category: aanestys`, `istuntovpvuosi` filter, sorted by `aanestysalkuaika` descending |
| MP ballot counts over the term | `POST search/count` with a nested filter, one call per ballot |

Nested filter used for the counts:

```json
{
  "category": "aanestys",
  "expression": {
    "and": [
      { "property": "aanestysalkuaika", "fromDate": "2023-04-05", "toDate": null },
      { "property": "aanestystapahtumat",
        "with": { "and": [
          { "property": "henkilonumero", "match": "1432" },
          { "property": "kayttaytyminen.fi", "match": "Poissa" } ] } }
    ]
  }
}
```

## Vote object

Each vote (~75 kB) contains `aanestystulos` (`jaa`, `ei`, `tyhjia`, `poissa`, `yhteensa`), `eduskuntaryhmaJakaumat`, `hallitusoppositioJakaumat`, `vaalipiiriJakaumat` and `aanestystapahtumat`: one row per MP with `henkilonumero`, `kayttaytyminen.fi` (`Jaa`, `Ei`, `Tyhjää`, `Poissa`), `edkryhmalyhenne.fi` and `eduskuntaryhma`. The integration reduces each vote to ~3 kB and keeps 12 months on disk.

## Quirks

- `fields` accepts only top-level names (`{"operation": "include", "list": [...]}`); nested paths give HTTP 500.
- `GET taysistunnot/uusimmat-aanestykset` returns ~10 votes as nested, unsorted arrays. The integration uses search instead.
- POST requests from a browser on another origin fail CORS. Not an issue for Home Assistant.
- MP profiles have no photo URL.

## For version 2

- Speeches: search category `puheenvuoro`.
- Bills, budget motions and written questions: category `valtiopaivaasia` (written questions: `asiakirjatyyppikoodi = KK`).
- Events: category `tapahtuma`.

## Plenary agendas (session status)

There is no session calendar endpoint. The integration searches the agendas of plenary sessions instead:

```json
POST /search
{"category": "asiakirja", "combinedSearch": false, "maxResults": 300,
 "expression": {"and": [
   {"property": "asiakirjatyyppinimi", "match": "Päiväjärjestys"},
   {"property": "laadintapvm", "fromDate": "2026-08-19", "toDate": null}]},
 "sort": [{"property": "laadintapvm", "ascending": true}]}
```

Only results whose `eduskuntatunnus` starts with `PJ ` are plenary agendas (the type also covers the Grand Committee's, `SuVE …`). `laadintapvm` is the session date and `nimeketeksti` reads like `Torstai 17.12.2026 klo 10.00`. An agenda is published the day before the session. The page is `https://www.eduskunta.fi/valtiopaivaasiakirjat/{edktunnus}`.

Gaps between sessions 2023–2026: Christmas break from about 20.12 to the first Tuesday of February, summer break from late June or July to the first Tuesday of September, an 11-day autumn break around week 44 and an 11-day Easter break. Normal weeks have sessions Tuesday to Friday.

## Roll calls (absence reasons)

Each plenary session starts with a roll call. Its report is a document of type `Nimenhuutoraportti` (search category `asiakirja`, sorted by `laadintapvm`), published the evening after the session. `GET /asiakirjat/edktunnus/{edktunnus}/html` returns it as HTML: a paragraph "Nimenhuudossa merkittiin täysistunnosta poissa oleviksi…" followed by the absent members, then "Nimenhuudon jälkeen ilmoittautui…" with the members who arrived later. Each member is a `span.Henkilo` with a link `/kansanedustajat/{henkilönumero}` and `span.LisatietoTeksti` items: the group, then `(e)` (task related to parliamentary work), `(h)` (personal reason), nothing (no reason recorded) or the arrival time such as `(10.15)`.

## Declarations of interest

`GET /kansanedustajat/{henkilonro}` has `sidonnaisuudet` with `fi`, `sv` and `en` lists of `{sidonta, ryhmaotsikko, vuosi, ilmoitusTyyppi, jarjestys}`. `ilmoitusTyyppi` is `sidonnaisuusilmoitus` (interests), `tuloilmoitus` (income) or `lahjailmoitus` (gifts, text in Finnish: "Ilmoitettu: … Antaja: … Kuvaus: …, 1 195,00 euroa. Käyttöaika: …"). Headings with nothing to declare have "Ei ilmoitettavia …" / "Inga … att anmäla".

## Campaign funding (vaalirahoitusvalvonta.fi)

Open CSV files per election under `https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/haetietoavaalirahoitusilmoituksista/tutkitietoaineistoja/eduskuntavaalit{year}/`: `E_VI_eduskuntavaalit{year}.csv` (one row per disclosure) and `RAHOITUSRIVIT_E_VI_eduskuntavaalit{year}.csv` (donors of at least €1,500, with the form section 2.1–2.8). Separator `;`, quote `'`, UTF-8, decimal comma. A missing election answers HTTP 404. 2023: 273 disclosures; 192 of the 200 current MPs match by last name and first name (the rest entered later as deputies).

## Lobbying contacts (avoimuusrekisteri.fi)

Open API at `https://public.api.avoimuusrekisteri.fi` (OpenAPI spec `/swagger-json`), no key, CC BY 4.0. Light use only, as the terms of use ask.

- `GET /open-data-term/all`: half-year terms `{id, reportingStartDate, reportingEndDate, status}`; future terms are `draft`. Term 5 = 1.1.–30.6.2026, reported 1.7.–31.8.2026.
- `GET /open-data-target/all/{termId}`: contact targets `{id, fi: {organization, title, name}, sv, en}`. MPs are `organization: "Eduskunta", title: "Kansanedustaja", name: "First Last"` (187 named MPs in term 5); assistants have the title `Kansanedustajan avustaja`.
- `GET /open-data-activity-notification/term/{termId}`: about 9 MB, 1,276 notifications in term 5. Each has `companyName`, `diaryNumber`, `activityNotificationDate` and `topics[]` with `contactTopicType` (`other` with free text in `contactTopicOther`, or `project` with `contactTopicProject {projectId, fi, sv}`) and `contactedTargets[] {contactedTargetId, contactMethods}`. Methods: `mail`, `meeting`, `online`, `phone`, `social_media`, `other`.
- Public page of a notification: `https://www.avoimuusrekisteri.fi/ilmoitukset/toimintailmoitukset/toimintailmoitus/{diaryNumber}`.

## Background links (Wikidata)

SPARQL at `https://query.wikidata.org/sparql` (GET `query`, `format=json`; Wikimedia asks for a descriptive User-Agent). MPs have `wdt:P2181` = Parliament person number as a string, so one query with `VALUES ?mp { "1432" ... }` covers all followed MPs. Birth date via `p:P569/psv:P569` with `wikibase:timePrecision` (11 = day). Website `P856`; accounts X `P2002`, Instagram `P2003`, Facebook `P2013`, Threads `P11892`, Bluesky `P12361`, TikTok `P7085`, YouTube channel `P2397`, LinkedIn `P6634`, Mastodon `P4033` (`user@host`). Wikipedia articles via `schema:about` + `schema:isPartOf <https://fi.wikipedia.org/>`. Rows multiply over multi-valued properties, so they are merged per MP. A burst of about 20 queries answers HTTP 429 for 120 s.

Parliament's own profile (`GET /kansanedustajat/{id}`) already has `syntymavuosi`, `syntymapaikka`, `kotikunta`, `ammatti`, `koulutukset[] {vuosi, nimi, oppilaitos}` and `tyoura {fi: [{tyopaikka, aikajakso}]}`.

## Speeches

`POST /search` with `category: "puheenvuoro"`, `expression: {and: [{property: "puhuja.henkilonro", match: "1432"}]}` (add `{property: "aloitushetki", fromDate}` to count a period with `/search/count`), sorted by `aloitushetki` descending. Results are `results[].puheenvuoro`: `id` (`PUH 135/2026/3.2/1/23`), `puheenvuorotyyppinimi`, `aloitushetki`, `lopetushetki`, `asia {fi, sv: {eduskuntatunnus, nimeketeksti}}`, `poytakirjanasiankohta`, and the full text in `puheenvuoro`. Published the same day.

## Initiatives and written questions

`POST /search` with `category: "valtiopaivaasia"`. Fields are `{fi, sv}` objects. The first signer is a nested list that can only be filtered with `{property: "ensimmainenAllekirjoittaja.fi", with: {and: [{property: "henkilonro", match: "1432"}]}}`; dotted paths such as `ensimmainenAllekirjoittaja.henkilonro` match nothing. `fields: {operation: "include", list: [...]}` keeps the answer small. Types (`asiakirjatyyppikoodi.fi`): `KK` written question, `LA` legislative, `TPA` action, `TAA` budget, `LTA` supplementary budget, `KAA` debate initiative. `tila` is Vireillä / Käsittelyssä / Käsitelty and `kokonaispaatosnimi` for example Vastattu or Hylätty.

## Plenary and committee agendas

`POST /search` with `category: "asiakirja"` and `{or: [{property: "asiakirjatyyppinimi", match: "Esityslista"}, {property: "asiakirjatyyppinimi", match: "Päiväjärjestys"}]}` plus a `laadintapvm` range. `toimijaLaatija.yhteiso` names the body (`Täysistunto` for plenary sessions, for example `perustuslakivaliokunta` for committees; the Grand Committee also uses Päiväjärjestys). `laadintapvm` is the meeting day and `nimeketeksti` has the time (`Tiistai 12.1.2027 klo 12.00`). Committee agendas are often published weeks ahead. Swedish copies are separate documents (`kielikoodi: "sv"`).

The HTML (`GET /asiakirjat/edktunnus/{id}/html`) lists items as `div.Asiakohta` (procedural ones such as the roll call are `div.MuuAsiakohta`): `.KohtaNumeroTeksti`, the first `.NimekeTeksti` as the title, `.KohtaAsia .EduskuntaTunnus a` as the matter, `.Toimenpide .ValiotsikkoTeksti` as the stage and `.Toimenpide .edk-KappaleKooste` as a note.

## Speakers

`POST /aggregations/unique-by` with `{category: "puheenvuoro", agg: {unique: {terms: ["puhuja.henkilonro", "puhuja.etunimi", "puhuja.sukunimi", "puhuja.eduskuntaryhma_tunnus"], filter: {and: [{property: "aloitushetki", fromDate: "2026-11-17"}]}}}}` returns `results[] {key: {puhujaHenkilonro, puhujaEtunimi, puhujaSukunimi, puhujaEduskuntaryhma_tunnus}, docCount}`. A top-level `expression` is ignored by aggregations, so the period must be in `unique.filter`. The group comes as `KOK01~KANSALLISEN KOKOOMUKSEN EDUSKUNTARYHMÄ`.

## Live broadcasts

verkkolahetys.eduskunta.fi (Videosync) has no public API. Its front page `GET https://verkkolahetys.eduskunta.fi/fi` (~300 kB, also `/sv`) is rendered on the server, and the event list is in the React Server Components payload: decode each `self.__next_f.push([1, "…"])` string (a JSON string literal), join them, and find the objects starting `{"id":"…","name":"Eduskunta-kanava"`. The one whose `children[].events` are lists has the channels (`slug`: `taysistunnot`, `valiokuntien-tilaisuudet`, `seminaarit`, `tiedotustilaisuudet`, `esittelyvideot`, `eduskuntaryhmat`) with their newest events: `{id, title: "fi | sv", state, publishingDate: "$D<UTC ISO>", urlName, previewImg}`. `state` 0 is live, 3 upcoming and 1 a recording. The watch page is `https://verkkolahetys.eduskunta.fi/{fi|sv}/{slug}/{urlName}` and images are under `https://cdn.videosync.fi`.

Each watch page carries the player's HLS address in the same payload as `"hlsUrl":"//eu-n-edk-streaming.videosync.fi/eduskunta_6/ngrp:stream1_all/playlist.m3u8"` for live broadcasts, or an `https://eduskunta-od-…videosync.fi/…/playlist.m3u8` address for recordings. It is empty for upcoming events. The playlists and segments allow cross-origin requests, so a dashboard card can play them with hls.js or natively.

The plenary watch page also has the session itself (an object with `plenum`, `sessionStarted`, `sessionEnded`, `speakers`, `speakerRequests`, `topics`), updated in near real time: `speakers[]` {firstName, lastName, party{fi,sv}, ministeriys{fi,sv}, personNumber, timeStamp, endTime, topicId, puheenvuorotyyppi}; the entry whose `endTime` is `$undefined` is the current speaker. `topics[]` {topicId, title{fi,sv}, content.kasittelyvaiheNimi{fi,sv}} are the agenda items; `speakerRequests[]` is the queue. The page is about 460 kB.
