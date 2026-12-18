# TAOindex i App Store

Appen ligger i denne mappen. GitHub bygger den automatisk ved hver endring og lager Xcode-prosjektet `TAOindex.xcodeproj`, så du trenger bare Xcode på Macen.

- Bundle ID: `app.taoindex.TAOindex` (widget: `app.taoindex.TAOindex.widget`)
- Krever iOS 17 eller nyere, kun iPhone, stående format
- Versjon 1.0 (build 1). Øk `CURRENT_PROJECT_VERSION` i `project.yml` for hver ny opplasting.

## 1. E-postadressen support@taoindex.app (gratis, 3 minutter)

Appen og App Store-siden bruker support@taoindex.app. Cloudflare kan sende den videre til din vanlige e-post:

1. Cloudflare: velg **taoindex.app**, deretter **Email** og **Email Routing**, og klikk **Get started**.
2. Custom address: `support`. Destination: din vanlige e-postadresse.
3. Bekreft e-posten Cloudflare sender deg, og la Cloudflare legge til DNS-postene (Add records and enable).

## 2. Bygg og last opp fra Xcode

1. På GitHub: **Code**, så **Download ZIP**. Pakk ut, og åpne `ios/TAOindex.xcodeproj` i nyeste Xcode.
2. Klikk prosjektet øverst til venstre. Velg målet **TAOindex**, fanen **Signing & Capabilities**, og velg teamet ditt under **Team**. Gjør det samme for målet **TAOindexWidget**.
3. Test gjerne på din egen iPhone: koble den til, velg den øverst i Xcode og trykk ▶.
4. Velg **Any iOS Device (arm64)** øverst, og så **Product**, **Archive**.
5. Når arkivet er ferdig: **Distribute App**, **App Store Connect**, **Upload**. Xcode registrerer bundle ID-ene for deg.

## 3. App Store Connect

**My Apps**, **+**, **New App**: plattform iOS, navn `TAOindex`, språk English (U.S.), bundle ID `app.taoindex.TAOindex`, SKU `taoindex-ios`, full tilgang.

Lim inn tekstene under, last opp skjermbildene fra `ios/screenshots` (6.9-tommers iPhone), velg bygget og trykk **Add for Review**.

### App Information

| Felt | Verdi |
|---|---|
| Name | TAOindex |
| Subtitle | Bittensor fear & greed index |
| Primary category | Finance |
| Secondary category | News |
| Privacy Policy URL | https://taoindex.app/privacy.html |

### Version 1.0

| Felt | Verdi |
|---|---|
| Support URL | https://taoindex.app/support.html |
| Marketing URL | https://taoindex.app |
| Keywords | bittensor,tao,fear,greed,crypto,sentiment,subnet,dtao,index,ai,decentralized,revenue,widget,news |
| Copyright | 2026 og navnet ditt (eller firmanavnet) |

**Promotional Text**

Today's TAOindex, the latest Bittensor news, the most-viewed posts on X and subnet revenue, in one free app. Add the widget to see the index on your Home Screen.

**Description**

TAOindex is the fear and greed index for Bittensor (TAO). Once a day it combines ten public inputs into one number from 0 to 100, from Extreme fear to Extreme greed, so you can read the mood of the network at a glance.

The index
See today's value on a gauge, how it moved since yesterday and a week ago, and the last 90 days. Every input is explained: the crypto market as a whole, TAO's own market, the Bittensor network and social signals, so you can tell whether a move comes from the market tide or from Bittensor itself.

News
The latest stories about Bittensor and its subnets from crypto media, research desks and code releases, checked every two hours, with a link to each full story.

On X
The four most-viewed Bittensor posts of the last 24 hours. Hide an account or report a post from the menu on each post.

TAOrevenues
What customers pay Bittensor subnets, shown as an annual run rate, with a 12-month forecast and figures for each subnet.

Widgets
Put TAOindex on your Home Screen in two sizes, or on your Lock Screen.

Free, with no account, no ads and no tracking.

TAOindex is independent and not affiliated with the Opentensor Foundation. It is a sentiment gauge, not a buy or sell signal. Nothing in the app is investment advice.

**What's New** (ikke nødvendig for første versjon)

### App Review Information

- Sign-in required: nei
- Notes:

  The app needs no account. It shows public data that taoindex.app publishes as static files: a daily sentiment index for the Bittensor network, news headlines with links to the publishers, the most-viewed public posts on X with links to X, and subnet revenue figures. On the On X tab, the menu on each post lets the reader hide the account or report the post by email to support@taoindex.app. The app does not trade, hold or transfer any crypto.

- Contact: ditt navn, telefon og e-post (bare Apple ser dette)

### App Privacy

Svar **No, we do not collect data from this app**. Det gir merket «Data Not Collected». Appen har ingen sporing, annonser eller analyse, og skjulte kontoer lagres bare på telefonen.

### Age Rating

Svar **None** eller **No** på alt. Appen viser offentlige nyhetsoverskrifter og innlegg fra X med lenker, men lar ikke brukerne skrive eller dele noe selv.

### Pricing and Availability

Gratis. Velg alle land. Hvis Apple sier fra om at kryptoapper ikke er tillatt i et land (for eksempel Kina), fjerner du det landet.

## Skjermbildene

`ios/screenshots` lages av GitHub-jobben «iOS app» når den startes for hånd med «Take App Store screenshots» huket av. De er 1320 × 2868 piksler, som App Store krever for 6.9-tommers iPhone.

## Tvungen oppdatering og sponsorplasser (`site/data/app.json`)

Appen leser denne filen fra taoindex.app hver gang den starter.

- **Tvinge en oppdatering:** Sett `"min_version"` til den nye versjonen, for eksempel `"1.1"`, når den er godkjent i App Store. Alle med eldre versjon får da bare skjermen «Update TAOindex» med en knapp til App Store. Er telefonen uten nett, brukes forrige kjente innstilling.
- **App Store-lenken:** Når appen er opprettet i App Store Connect, legger du lenken inn i `"store_url"`, for eksempel `"https://apps.apple.com/app/id1234567890"` med appens Apple ID.
- **Sponsorer:** Sett `"ads": true` og legg inn sponsorer. Plassene er `"index"` (under de fire gruppene), `"news"` (etter tredje sak) og `"revenue"` (under prognosen). Det er ingen sporing og ingen telling av visninger.

```json
{
  "min_version": "1.0",
  "update_message": "A new version of TAOindex is ready. Update to keep using the app.",
  "store_url": "https://apps.apple.com/app/id1234567890",
  "ads": true,
  "sponsors": [
    {
      "id": "acme-jan27",
      "placement": "news",
      "name": "Acme",
      "title": "Run your own Bittensor miner",
      "text": "GPU servers in Oslo, ready in minutes.",
      "url": "https://acme.example",
      "cta": "See plans",
      "from": "2027-01-01",
      "until": "2027-01-31"
    }
  ]
}
```

Sett aldri `min_version` høyere enn versjonen som faktisk er ute i App Store, ellers blir alle låst ute.
