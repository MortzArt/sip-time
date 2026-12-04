<!-- Made by BUSY Bar Emulator from catalog.json. Edit it freely: once you change it, it is yours and is not made again. -->

# Sip Time

Never forget your tea again. Pour a cup, press Start, and Sip Time watches it cool: too hot, then the golden time to enjoy it, then an alert a few minutes before it goes cold. The mug's steam shows the state at a glance.

<img src="screenshots/front-1@8x.png" width="576" alt="Sip Time, the front display">
<img src="screenshots/front-2@8x.png" width="576" alt="Sip Time, the front display">
<img src="screenshots/front-3@8x.png" width="576" alt="Sip Time, the front display">
<img src="screenshots/front-4@8x.png" width="576" alt="Sip Time, the front display">
<img src="screenshots/back-1@8x.png" width="480" alt="Sip Time, the back display">
<img src="screenshots/back-2@8x.png" width="480" alt="Sip Time, the back display">

## How to use

- **Start** (or the wheel's press): press it when you pour, and again when you've drunk it
- **Back**: Quits; the cup carries on when you open the app again

When you've drunk it, the bar tells you how you did: a random line from 25 for each case, whether you braved it too hot ("Lava sip"), caught the golden time ("Chef kiss") or let it go cold ("RIP tea").

The front display shows the state and a countdown: WAIT until it's nice, then the time LEFT to drink it. A chime sounds when the golden time starts, an alert (and the LED) a few minutes before the drink goes cold. The back display shows the time left and the cup's timeline, too hot to cold, with a marker for now. Sip Time alerts you while it's open on the bar. The mug's motion is drawn by tools/make_art.py and packed with the BUSY Bar firmware's seq2anim encoder; the sounds are made by tools/make_sounds.py.

## Settings

Change them in the BUSY Bar's local web interface.

- **Nice to drink after (min)**: Minutes after pouring until it's cool enough to enjoy. 0: right away. Default: 5.
- **Cold after (min)**: Minutes after pouring until it's no longer warm. Default: 25.
- **Warn before cold (min)**: How long before it goes cold the bar tells you to drink it. Default: 3.
- **Sounds**: A chime when it's nice to drink, and an alert before it goes cold. Default: on.
- **Phone notifications (ntfy topic)**: Optional; see below. Default: empty (none).

## Notifications on your phone

Sip Time can also tell your phone, so you hear about your drink even when you've walked away from your desk. It uses [ntfy](https://ntfy.sh), a free notification service that needs no account.

1. Install the free **ntfy** app on your phone (App Store or Google Play).
2. In the app, tap **+** and subscribe to a topic. Pick a name nobody would guess, like `sip-kettle-7q2x9`: anyone who knows the name can read the topic.
3. On the BUSY Bar's settings page for Sip Time, enter the same name under **Phone notifications (ntfy topic)**. Letters, digits, `-` and `_` only.

You then get "Your drink is just right now." when the golden time starts, and "Drink it! It goes cold in N min." (high priority) before it goes cold. The BUSY Bar sends them over its Wi-Fi, while Sip Time is open on the bar. Nothing else is sent: only these two messages, to your topic on ntfy.sh.

## Build and install

```sh
npm ci
npm run build         # dist/dev.mortzart.siptime.tgz
npm run app:install   # on a BUSY Bar connected over USB
```

Or open the folder in BUSY Bar Emulator and press Refresh.

## License

MIT: see [LICENSE](LICENSE).

Made for [BUSY Bar](https://busy.app).
