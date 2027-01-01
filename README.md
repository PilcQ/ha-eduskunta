# Eduskunta for Home Assistant

[![Validate](https://github.com/PilcQ/ha-eduskunta/actions/workflows/validate.yml/badge.svg)](https://github.com/PilcQ/ha-eduskunta/actions/workflows/validate.yml)
[![Tests](https://github.com/PilcQ/ha-eduskunta/actions/workflows/tests.yml/badge.svg)](https://github.com/PilcQ/ha-eduskunta/actions/workflows/tests.yml)
[![Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=PilcQ&repository=ha-eduskunta&category=integration)
[![Release](https://img.shields.io/github/v/release/PilcQ/ha-eduskunta)](https://github.com/PilcQ/ha-eduskunta/releases)
[![License](https://img.shields.io/github/license/PilcQ/ha-eduskunta)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.3%2B-41BDF5?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Installations](https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=installations&query=%24.eduskunta.total&url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json)](https://analytics.home-assistant.io/)
[![Last commit](https://img.shields.io/github/last-commit/PilcQ/ha-eduskunta)](https://github.com/PilcQ/ha-eduskunta/commits/main)
[![Issues](https://img.shields.io/github/issues/PilcQ/ha-eduskunta)](https://github.com/PilcQ/ha-eduskunta/issues)
[![Stars](https://img.shields.io/github/stars/PilcQ/ha-eduskunta?style=flat)](https://github.com/PilcQ/ha-eduskunta/stargazers)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-pilcq-FFDD00?logo=buymeacoffee&logoColor=black)](https://www.buymeacoffee.com/pilcq)

Follow the members of the Parliament of Finland you care about, right in Home Assistant: how they voted in the latest plenary vote, whether they were there, how often they vote against their own parliamentary group, and the result of the latest vote in the whole chamber. Data comes from the Parliament's own [open data API](https://api.eduskunta.fi/), updated within minutes of each vote. No API key needed.

<p align="center"><img src="https://raw.githubusercontent.com/PilcQ/ha-eduskunta/main/images/cards.png" alt="Eduskunta member card and chamber card" width="820"></p>
<p align="center"><sub>Member card (left) and chamber card (right), with example data.</sub></p>

> 🇫🇮 **Suomeksi:** Seuraa valitsemiasi kansanedustajia Home Assistantissa: miten he äänestivät viimeksi, olivatko paikalla, kuinka usein he äänestävät oman eduskuntaryhmänsä enemmistöä vastaan ja mikä oli koko salin viimeisimmän äänestyksen tulos. Tiedot tulevat Eduskunnan avoimen datan rajapinnasta lähes reaaliajassa. Käyttöliittymä on suomeksi, ruotsiksi ja englanniksi.

> 🌐 **Suomeksi, kuvien kanssa:** [mitä integraatio tekee ja miten saat sen käyttöön](https://www.kulppalabs.fi/home-assistant/eduskunta/) · *Introduction in Finnish at Kulppa Labs*

## Features

- **Pick any sitting MPs** in the setup dialog. Each one gets a device of their own.
- **Latest vote per MP:** Yes / No / Blank / Absent, with the topic, the matter (for example *HE 280/2026 vp*), the result and the group's majority.
- **Party-line deviations:** the share of votes in the last 12 months where the MP voted differently from the majority of their own parliamentary group, and the most recent such vote.
- **Attendance:** for the last 12 months (compared with the chamber average) and for the whole electoral term, with the Yes / No / Blank / Absent distribution.
- **Profile:** official portrait (as the entity picture), parliamentary group, electoral district, current committees, ministry, profession, contact details.
- **Whole chamber:** latest vote result (for example `105–78`), its time, group majorities and the five votes before it, and the chamber's average attendance.
- **Close vote** binary sensor that turns on when the Yes–No margin is under a threshold you choose (default 10).
- **Absence reasons:** from each session's roll call (*nimenhuuto*): present, arrived late (with the time), or away on parliamentary duty, for a personal reason or with no reason recorded, plus how many of the last 20 sessions the MP missed.
- **Background:** age, birthplace, home municipality, profession, education and career from Parliament, plus the MP's website, social media accounts and Wikipedia article from Wikidata.
- **Declarations of interest:** positions of trust, paid positions, holdings, debts, income outside the mandate and reported gifts and trips, as the MP has declared them to Parliament.
- **Campaign funding:** the MP's disclosure for the latest parliamentary election from the National Audit Office (vaalirahoitusvalvonta.fi): total costs, how the campaign was funded and every donor of at least €1,500.
- **Lobbying contacts:** who has lobbied the MP according to the Transparency Register (avoimuusrekisteri.fi): how many reported contacts in the latest half-year period, the most active organisations, topics and how they made contact.
- **Session breaks:** a binary sensor tells when Parliament is on a break (Christmas, summer, autumn, Easter…), from when to when and how many days are left, and a sensor shows the date of the next plenary session.
- **Speeches:** how many plenary speeches the MP has given this term and in the last 12 months, and the newest five with time, type, topic and an excerpt. Updated within half an hour.
- **Initiatives and written questions:** everything the MP has filed as first signer this term (written questions, legislative, action, budget and debate initiatives), how many questions were answered, and the newest items with their status.
- **Whole chamber:** the agenda of the next plenary session, every committee meeting of the next two weeks (with your MPs' committees marked) and the most active speakers of the last 30 days.
- **Live broadcasts:** a binary sensor that is on while Parliament is live on [verkkolahetys.eduskunta.fi](https://verkkolahetys.eduskunta.fi) (plenary sessions, Thursday question time, public committee hearings, seminars, press conferences), with the title, the link to watch it and the next scheduled broadcast. The chamber card shows a pulsing **SUORA** badge with a **Katso** button.
- **Events for automations:** `eduskunta_new_vote` for every new plenary vote, `eduskunta_member_vote` for each followed MP, `eduskunta_member_speech` when a followed MP speaks, `eduskunta_member_initiative` when they file an initiative or a question, and `eduskunta_broadcast_started` when a live broadcast begins.
- **Dashboard cards included:** a member card, a chamber card and an **Eduskunta TV** card (watch Parliament live in the card, or see when the next broadcast starts) install and register themselves together with the integration.
- **Languages:** Finnish, Swedish and English. Vote titles follow your Home Assistant language (Swedish or Finnish).

## Installation

### Marketplace (recommended)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=PilcQ&repository=ha-eduskunta&category=integration)

1. Click the button above, or open **Settings → Marketplace** and search for **Eduskunta**.
2. Install it and restart Home Assistant.

### Manual

Copy `custom_components/eduskunta` into your Home Assistant `config/custom_components` folder and restart.

## Configuration

[![Add the integration to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=eduskunta)

1. Go to **Settings → Devices & services → Add integration → Eduskunta**.
2. Pick the members of parliament to follow (type to search). You can also pick none and use only the chamber sensors.
3. Set the close vote threshold.

Change the members later under **Configure**.

### Notifications without automations

Under **Configure** you can also pick one or more notify services (for example `mobile_app_phone`, the Home Assistant app on your phone) and what to be told about:

- every vote of a followed MP: who, how (*Jaa / Ei / Tyhjää / Poissa*), on what, the overall result and whether they followed the group line
- only votes against the group line
- close votes
- a followed MP is speaking right now in the live broadcast (with a watch link)
- speeches of followed MPs (after the session, with an excerpt)
- initiatives and written questions filed by followed MPs
- the start of a live broadcast (plenary session, question time, public committee hearing)

Messages are in Finnish, Swedish or English like your Home Assistant, and tapping one opens the matter or the broadcast. No automation needed. On the first start the integration downloads the last 12 months of votes in the background (a few minutes); the 12-month sensors show `history_complete: false` until it's done. The history is kept on disk, so this happens only once.

## Entities

### Chamber (device "Eduskunta")

| Entity | State | Main attributes |
| --- | --- | --- |
| Latest vote | `123–64` | `title`, `item`, `matter`, `matter_url`, `yes`, `no`, `blank`, `absent`, `margin`, `passed`, `groups`, `recent` |
| Latest vote time | timestamp | |
| Average attendance (12 months) | % | `votes` |
| Close vote | on / off | `margin`, `threshold` |
| Session break | on / off | `break_type` (christmas, summer, autumn, easter, winter, election, other), `break_start`, `break_end`, `days_left`, `election_day`, `last_session`, `next_session`, `next_session_estimated`, `sitting_today` |
| Next plenary session | date | `next_session_time`, `next_session_estimated`, `agenda`, `agenda_url` |
| Plenary agenda | number of items | `agenda`, `date`, `time`, `url`, `items` (number, title, matter, matter_url, stage, note) |
| Committee meetings | meetings in the next 2 weeks | `days_ahead`, `meetings` (body, id, date, time, url, item_count, items, followed_members) |
| Speeches in the last 30 days | count | `since`, `speakers` (top 10: member_id, name, group, count, followed) |
| Live broadcast | on / off | `title`, `channel` (plenary, committee, seminar, press, group, video), `start`, `url`, `image`, `stream_url` (HLS), `live` (all live broadcasts), `next` (the next scheduled broadcast), `latest_recording` (the newest plenary recording with its `stream_url`), `current_speaker` (member_id, name, party, minister, started, photo_url) and `current_item` (id, title, stage) during a live plenary session |

**How the session status works.** Every plenary session gets an agenda (*päiväjärjestys*, for example *PJ 135/2026 vp*), published the day before. The integration reads the agendas: the last one tells when Parliament last sat and a newer one when it sits next. More than a week without a session is a break. When the next agenda is not out yet, the end is estimated from Parliament's yearly rhythm and `next_session_estimated` is `true`: after the Christmas break the spring session opens on the first Tuesday of February, and after the summer break plenary sessions resume on the first Tuesday of September. The estimate is replaced by the real date as soon as the agenda is published.

**Plenary agenda, committee meetings and speakers.** The *Plenary agenda* sensor lists the items of today's or the next plenary session: the matter, its title and the stage, for example *Toinen käsittely*. *Committee meetings* lists every committee meeting of the next two weeks from the committees' own agendas (*esityslista*), which are often published weeks ahead, and marks the meetings of committees your followed MPs sit on. *Speeches in the last 30 days* counts all plenary speeches and lists the ten most active speakers; committee chairs presenting their reports (for example the budget) naturally rank high. Agendas are checked every 30 minutes and the speaker statistics every three hours.

**Live broadcasts.** Parliament streams every plenary session (including Thursday's question time) and the committee hearings it decides to make public on verkkolahetys.eduskunta.fi. The site has no public API, so the integration reads the broadcast list from the site's front page on every update (every 10 minutes) and turns *Live broadcast* on while one is on air. The link opens the broadcast in Finnish, or in Swedish when Home Assistant uses Swedish. While a plenary session is live, the integration also checks the session's watch page every 45 seconds for who is speaking now and which item is being handled, and fires `eduskunta_member_speaking` the moment one of your followed MPs takes the floor.

### Each followed member

| Entity | State | Main attributes |
| --- | --- | --- |
| Latest vote | yes / no / blank / absent | `item`, `matter`, `result`, `group_majority`, `deviated` |
| Present in latest vote | on / off | |
| Voted against own group | on / off | `ballot`, `group_majority` |
| Latest roll call | present / late / absent_duty / absent_personal / absent | `date`, `arrived`, `report_url`, `roll_calls`, `count_present`, `count_late`, `count_absent_duty`, `count_absent_personal`, `count_absent`, `away_share`, `last_absence` |
| Speeches this term | count | `term_start`, `last_12_months`, `last_speech`, `speeches` (id, start, end, type, matter, title, matter_url, minutes, excerpt) |
| Initiatives and questions this term | count | `term_start`, `written_questions`, `law_initiatives`, `action_initiatives`, `budget_initiatives`, `debate_initiatives`, `other`, `answered_questions`, `pending`, `latest` (id, type, type_name, title, date, status, decision, cosigners, url) |
| Background | age (years) | `birth_date`, `birth_year`, `birthplace`, `home_municipality`, `profession`, `education` (name, institution, year), `career` (position, period), `website`, `social` (platform, handle, url), `wikipedia_url`, `wikidata_url`, `profile_url` |
| Declared interests | number of declared items | `year`, `interests` (headings with items), `income`, `gifts` (giver, description, value, year), `gift_count`, `source_url` |
| Campaign costs | € | `election`, `declared`, `total_costs`, `total_funding`, `own_funds`, `loans`, `private_persons`, `companies`, `party`, `party_associations`, `other`, `mediated`, `donors` (name, amount, source), `donor_count`, `support_group`, `submitted`, `source_url` |
| Lobbying contacts | reported contacts in the latest period | `term_start`, `term_end`, `organisation_count`, `organisations` (name, count), `methods`, `contacts` (organisation, topic, project, methods, reported, url), `previous_terms`, `source_url` |
| Attendance (12 months) | % | `present`, `absent`, `chamber_average` |
| Attendance (electoral term) | % | `yes_share`, `no_share`, `blank_share`, `absent_share`, `term_start` |
| Party-line deviation (12 months) | % | `deviations`, `comparable_votes`, `last_deviation` |
| Parliamentary group | group name | `electoral_district`, `committees`, `minister`, `profession`, `email`, `phone`, `profile_url`, `photo_url` (also the entity picture) |

**Absence reasons.** Each plenary session starts with a roll call, and its report lists the members who were away with a reason code: *e* = a task related to parliamentary work (for example a committee trip), *h* = a personal reason (illness, family, holiday and so on), no code = no reason recorded (often ministers). Members who arrived after the roll call are listed with the time. The report is published the evening after the session. Parliament does not publish anything more detailed, such as holidays or travel plans.

**MP photo.** Each followed MP's *Parliamentary group* sensor uses the official portrait from eduskunta.fi as its entity picture, so it shows up wherever Home Assistant shows entity pictures (entity lists, the more-info dialog, picture cards). The address is `https://www.eduskunta.fi/api/memberImages/{member_id}/jpg`, the same image as on the MP's profile page, and is also in the `photo_url` attribute, for example for a picture-entity card or a template. The member card shows it next to the name (`show_photo: false` hides it). The image is loaded by your browser straight from eduskunta.fi, so no photos are stored in Home Assistant.

**Speeches, initiatives and questions.** Speeches are published in the open data the same day they are given, and the integration checks for new ones every 30 minutes. Initiatives and written questions are checked every three hours. They count only documents where the MP is the first signer, which is how Parliament lists authorship; documents they co-signed are not included.

**Background.** Education, career, birthplace and home municipality come from the MP's profile on eduskunta.fi, in your language where Parliament has a translation. The exact birth date, website, social media accounts (X, Instagram, Facebook, Threads, Bluesky, TikTok, YouTube, LinkedIn, Mastodon) and the Wikipedia article come from [Wikidata](https://www.wikidata.org/), where each MP is found by their Parliament id (property P2181). All followed MPs are looked up in one query once a week. Wikidata is edited by volunteers, so links can be missing or out of date; fix them on Wikidata and they show up within a week. Without an exact birth date the age is counted from the birth year.

**Declarations of interest.** Parliament publishes each MP's declarations of interest (*sidonnaisuudet*) and reported gifts in the MP's profile. The integration groups them by heading in your language (Finnish, Swedish or English) and leaves out headings with nothing to declare. Gifts are itemised in Finnish only. The long lists are not stored in the recorder database.

**Campaign funding.** Everyone elected to Parliament must disclose the funding of their election campaign to the National Audit Office, which publishes the disclosures as open data. The integration downloads the files of the latest parliamentary election once a week and matches each followed MP by name. After the 2027 election it switches to the new files automatically. An MP who entered Parliament later as a deputy may have no disclosure; then `declared` is `false`. Donors are named only from €1,500 upwards, as the law requires.

**Lobbying contacts.** Since 2024, lobbyists in Finland must report their contacts with decision-makers to the Transparency Register kept by the National Audit Office, every half year. MPs are named in the reports, so the integration counts the reported topics that named each followed MP in the latest published period and keeps the previous one for comparison. The data is downloaded once a week in the background (about 9 MB per period). The register has no meeting dates, only the period and the date the lobbyist filed the report, which is why the card says *reported*. A new period is published about two months after it ends (January–June in September, July–December in March). Data: National Audit Office of Finland, [Transparency Register open data](https://www.avoimuusrekisteri.fi/perustietoa/avoin-data), CC BY 4.0.

**How deviations are counted:** for each vote, the group majority is the most common of Yes / No / Blank among the group's members who voted. A vote counts when the MP voted and the group had a clear majority (no tie, at least two members voting). Votes where the MP was absent are left out.

Votes are checked every 10 minutes, profiles twice a day and the term statistics every 3 hours. Only the vote check is part of the update itself: everything else is fetched in the background, so a slow or unreachable service doesn't hold up the votes or the start of Home Assistant, and the old data stays until new data arrives. Right after a start some sensors can therefore be *unknown* for a moment.

## Dashboard cards

The example picture at the top of this page shows the member and chamber cards; the Eduskunta TV card is pictured below.

The [Eduskunta cards](https://github.com/PilcQ/eduskunta-card) **come bundled with the integration** and are registered in your dashboards automatically. No separate install and no resource to add. Search the card picker for **Eduskunta**, or use:

```yaml
type: custom:eduskunta-member-card
device_id: <the MP's device>   # optional, defaults to the first followed MP
```

```yaml
type: custom:eduskunta-chamber-card
```

```yaml
type: custom:eduskunta-tv-card   # Eduskunta TV: watch live in the card, or see when the next broadcast starts
```

<p align="center"><img src="https://raw.githubusercontent.com/PilcQ/ha-eduskunta/main/images/tv.png" alt="Eduskunta TV card" width="820"></p>
<p align="center"><sub>Eduskunta TV card, live (left) and off air (right), with example data.</sub></p>

The chamber and TV cards show Parliament House in a picture that follows the season, the session break and Finnish holidays (New Year, May Day, Midsummer and Independence Day). To use your own pictures, turn on **Use your own picture** in the card editor; see [Your own pictures](#your-own-pictures).

<p align="center"><img src="https://raw.githubusercontent.com/PilcQ/ha-eduskunta/main/images/pictures.png" alt="Eduskunta TV card with the pictures of the seasons, breaks and holidays" width="820"></p>

Topics link straight to the matter's page on eduskunta.fi and MP names to their profile. The member card shows the MP's official portrait from eduskunta.fi, a red **SUORA · Täysistunto** chip while the plenary session is on air, the latest roll call (for example *Poissa 16.12.2026 · eduskuntatehtävä* and *Poissa 3/20 istunnosta*), collapsible sections for the newest speeches, the initiatives and written questions, the background (education, career and links), the declarations of interest, the campaign funding and the lobbying contacts, the latest ballot as a coloured chip (green Yes, red No, yellow Blank, grey Absent), a warning when the MP voted against their group, attendance compared with the chamber average, the term's vote distribution, current committees and an **Ask by email** button: it opens your email app with the MP's address, the latest vote as the subject and the start of the message ready. The chamber card shows a red **SUORA** badge with the broadcast's title and a **Katso** button while Parliament is live (and otherwise the next scheduled broadcast in one quiet line), whether Parliament is in session or on a break (for example *Joulutauko 18.12.2026–1.2.2027 · vielä 46 pv*) and the next plenary session, the latest result, a Close vote badge, each group's majority and the previous votes. If your browser shows an old card after an update, reload the page.

### Your own pictures

Turn on **Use your own picture** (*Käytä omaa kuvaa*) in the editor of the chamber card or the TV card. The same picture works in both.

| | |
| --- | --- |
| Size | **1600 × 900 px**, landscape, 16:9 |
| Format | WebP (recommended), JPG or PNG, under 300 KB |
| Main subject | 260–450 px from the top; the chamber card shows only a 120 px high strip there, the TV card the whole picture |
| Below the subject | calm, because the cards write their text there |
| Where to save | `/config/www/eduskunta/my-picture.webp` |
| Address in the card | `/local/eduskunta/my-picture.webp`, or an `https://` address |

You can use one picture for everything or a different one for each season, session break and holiday.

**[Full instructions, template and YAML examples in the card's README](https://github.com/PilcQ/eduskunta-card#your-own-pictures)**

## Blueprints

Ready-made automations you can import with one click and then pick your MPs and your phone. They need the Home Assistant Companion app; for any other notify service use the built-in notifications above.

| Blueprint | Import |
| --- | --- |
| My MP voted: who, how, on what, the result and the group line (optionally only votes against the line) | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-eduskunta%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Feduskunta%2Fmp_vote.yaml) |
| My MP is speaking: topic and the start of the speech | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-eduskunta%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Feduskunta%2Fmp_speech.yaml) |
| My MP filed an initiative or a written question | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-eduskunta%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Feduskunta%2Fmp_initiative.yaml) |
| Live broadcast started, with a watch link (pick plenary sessions, committee hearings, seminars…) | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-eduskunta%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Feduskunta%2Flive_broadcast.yaml) |
| Close vote in the plenary session | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-eduskunta%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Feduskunta%2Fclose_vote.yaml) |

## Automation examples

Get a message every time your MP votes: who voted, how, on what, the overall result and whether they followed their group's line:

```yaml
alias: My MP voted
triggers:
  - trigger: event
    event_type: eduskunta_member_vote
    event_data:
      member_id: "1432"   # optional: leave out to get every followed MP
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.member }} voted {{ trigger.event.data.ballot_text }}"
      message: >
        {{ trigger.event.data.item }} ({{ trigger.event.data.matter }}).
        Result {{ trigger.event.data.result }},
        {{ 'passed' if trigger.event.data.passed else 'rejected' }}.
        {% if not trigger.event.data.present %}Absent from the vote.
        {% elif trigger.event.data.deviated %}Voted AGAINST the group line
        ({{ trigger.event.data.group }}: {{ trigger.event.data.group_majority_text }}).
        {% else %}Followed the group line ({{ trigger.event.data.group }}).{% endif %}
      data:
        url: "{{ trigger.event.data.matter_url }}"
```

Add `deviated: true` under `event_data` to hear only about votes against the group line.

Watchdog for your own MP: notify when they miss a vote.

```yaml
alias: My MP missed a vote
triggers:
  - trigger: event
    event_type: eduskunta_member_vote
    event_data:
      member_id: "1432"
      present: false
actions:
  - action: notify.mobile_app_phone
    data:
      message: "{{ trigger.event.data.member }} was absent: {{ trigger.event.data.item }}"
```

Colour a light by the latest ballot:

```yaml
alias: Latest ballot light
triggers:
  - trigger: state
    entity_id: sensor.marko_kilpi_latest_vote
actions:
  - action: light.turn_on
    target:
      entity_id: light.desk
    data:
      rgb_color: >
        {{ {'yes': [46,125,50], 'no': [198,40,40], 'blank': [249,168,37]}
           .get(trigger.to_state.state, [158,158,158]) }}
```

Notify about close votes:

```yaml
alias: Close vote in parliament
triggers:
  - trigger: event
    event_type: eduskunta_new_vote
    event_data:
      close: true
actions:
  - action: notify.mobile_app_phone
    data:
      message: "Close vote {{ trigger.event.data.result }}: {{ trigger.event.data.item }}"
```

Remind yourself the day before Parliament returns from a break:

```yaml
alias: Parliament returns tomorrow
triggers:
  - trigger: template
    value_template: "{{ state_attr('binary_sensor.eduskunta_session_break', 'days_left') == 1 }}"
actions:
  - action: notify.mobile_app_phone
    data:
      message: "Eduskunta returns from the break tomorrow."
```

Get a notification when your MP speaks in the plenary session:

```yaml
alias: My MP is speaking
triggers:
  - trigger: event
    event_type: eduskunta_member_speech
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.member }} · {{ trigger.event.data.type }}"
      message: "{{ trigger.event.data.title }}: {{ trigger.event.data.excerpt }}"
```

Get a notification with a link when the plenary session goes live:

```yaml
alias: Eduskunta is live
triggers:
  - trigger: event
    event_type: eduskunta_broadcast_started
    event_data:
      channel: plenary
actions:
  - action: notify.mobile_app_phone
    data:
      title: "Eduskunta live: {{ trigger.event.data.title }}"
      message: "Tap to watch."
      data:
        url: "{{ trigger.event.data.url }}"
```

Event data: `eduskunta_broadcast_started` has `title`, `channel`, `start`, `url`, `image`, `stream_url`. `eduskunta_member_speaking` has `member_id`, `member`, `name`, `party`, `minister`, `started`, `photo_url`, `topic`, `url`. `eduskunta_new_vote` has `vote_id`, `title`, `item`, `matter`, `start`, `result`, `yes`, `no`, `blank`, `absent`, `margin`, `close`, `passed`. `eduskunta_member_vote` has `vote_id`, `title`, `item`, `matter`, `matter_url`, `start`, `member_id`, `member`, `ballot`, `ballot_text` (Jaa / Ei / Tyhjää / Poissa in your Home Assistant language), `present`, `group`, `group_majority`, `group_majority_text`, `deviated`, `result` (for example `123–64`) and `passed`. `eduskunta_member_speech` has `member_id`, `member`, `id`, `start`, `end`, `type`, `matter`, `title`, `matter_url`, `minutes`, `excerpt`. `eduskunta_member_initiative` has `member_id`, `member`, `id`, `type`, `type_name`, `title`, `date`, `status`, `decision`, `cosigners`, `url`.

## Data sources and licences

| Source | Used for | Terms |
|---|---|---|
| [Eduskunta open data API](https://api.eduskunta.fi/) | Members, votes, speeches, initiatives, agendas, roll calls | Open data of the Parliament of Finland, see the API site |
| [verkkolahetys.eduskunta.fi](https://verkkolahetys.eduskunta.fi/) | Live broadcast status, stream, current speaker | Public web broadcast, played from the original stream |
| [Avoimuusrekisteri](https://www.avoimuusrekisteri.fi/) | Lobbying contacts | CC BY 4.0, National Audit Office of Finland |
| [Vaalirahoitusvalvonta](https://www.vaalirahoitusvalvonta.fi/) | Campaign funding disclosures | Public disclosures, National Audit Office of Finland |
| [Wikidata](https://www.wikidata.org/) | Birth date, websites, social media | CC0 |

The integration only reads public data and sends nothing about you anywhere. It is not affiliated with the Parliament of Finland.

## Troubleshooting

- **Entities are unavailable:** the API was unreachable on the last update. The integration retries every 10 minutes. Check *Settings > Devices & services > Eduskunta* for the error.
- **Numbers look old during a break:** Parliament does not vote during breaks (Christmas, summer, autumn and Easter). The *Session break* binary sensor shows the break and when it ends.
- **No live broadcast in the TV card:** the card only plays when verkkolahetys.eduskunta.fi lists a live event. Otherwise it shows the next broadcast.
- **Debug logging:** add this to `configuration.yaml`, restart and reproduce the issue:

  ```yaml
  logger:
    logs:
      custom_components.eduskunta: debug
  ```

- **Diagnostics:** *Settings > Devices & services > Eduskunta > ⋮ > Download diagnostics*. Notify service names are redacted, so the file is safe to attach to an issue.

## Removal

1. Go to *Settings > Devices & services > Eduskunta*, open the ⋮ menu and choose **Delete**.
2. Remove the cards from your dashboards.
3. If installed from the Marketplace, open *Settings > Marketplace > Eduskunta* and choose **Remove**. If installed manually, delete `custom_components/eduskunta`.
4. Restart Home Assistant. Blueprints you imported stay in *Settings > Automations & scenes > Blueprints* until you delete them.

## Roadmap

Version 2 is complete, and live broadcasts were added in 0.5.0. Ideas are welcome as issues. See [docs/API.md](docs/API.md) for how the data is fetched.

## Contributing

Issues and pull requests are welcome.

## Support

More integrations and phone apps for Finland: [Kulppa Labs](https://www.kulppalabs.fi/home-assistant/).

If this integration helps you keep an eye on Parliament, you can support its development:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-pilcq-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://www.buymeacoffee.com/pilcq)

- Questions and bugs: [GitHub issues](https://github.com/PilcQ/ha-eduskunta/issues)
- Data: [Eduskunta open data API](https://api.eduskunta.fi/). This integration is not affiliated with the Parliament of Finland.
