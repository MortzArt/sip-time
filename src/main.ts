import { device } from "@shared/device";
import { loadValues, type SettingsValues } from "@shared/settings";
import manifest from "./appmeta/manifest.json";

/** The name the app draws under; the device clears elements by this id. */
const APP = manifest.id;

const WHITE = "#FFFFFFFF";
const GRAY = "#8A8F9CFF";

const MINUTE = 60000;
/** How long the one-shot sections of animations/mug.anim last (tools/make_art.py): the pour, and the last sip. */
const POUR_MS = 1000;
const DONE_MS = 1200;
/** While a cup is on, the back display's marker moves this often; the countdowns count by themselves. */
const TICK_MS = 15000;
/** A cup left cold this long after it went cold is put away. */
const FORGET_MS = 3 * 60 * MINUTE;
const CUP_KEY = "cup";
/** How long the message after the last sip stays before the app waits for the next cup. */
const NOTE_MS = 6000;

/** What the bar says when the drink is finished: a big word (up to 9 letters) and a small line (up to 10). */
type Note = { top: string; bottom: string; color: string };
type Verdict = "hot" | "good" | "cold";

/** Twenty-five each, picked at random: drunk while still too hot, in the golden time (or its last minutes), or cold. */
const NOTES: Record<Verdict, [string, string][]> = {
  hot: [
    ["You OK??", "TONGUE OK?"],
    ["Lava sip", "BRAVE SOUL"],
    ["Ouch...", "WORTH IT?"],
    ["Dragon!", "FIRE MODE"],
    ["Speedrun", "NEW RECORD"],
    ["Scorched", "RIP TASTE"],
    ["No chill", "LITERALLY"],
    ["Ow ow ow", "BLOW FIRST"],
    ["Too eager", "SIP SLOWER"],
    ["Hot take", "TOO SOON"],
    ["Volcano", "MOUTH LAVA"],
    ["Steamy!", "EASY TIGER"],
    ["Hero?", "BOLD MOVE"],
    ["Blazing", "CALM DOWN"],
    ["Sizzle", "TASTEBUDS?"],
    ["Rookie", "BLOW ON IT"],
    ["Whoa!", "SLOW DOWN"],
    ["Molten", "PATIENCE.."],
    ["YOLO sip", "NO REGRETS"],
    ["Feisty", "HOT HEAD"],
    ["Ember", "TOO WARM"],
    ["Inferno", "TOO EARLY"],
    ["Spicy!", "NOT YET"],
    ["Hot mess", "TRY LATER"],
    ["Bold.", "VERY BOLD"],
  ],
  good: [
    ["Chef kiss", "PERFECTION"],
    ["Bliss.", "PURE JOY"],
    ["Nailed it", "GOLDEN SIP"],
    ["Ahh...", "JUST RIGHT"],
    ["Legend", "TOP TIMING"],
    ["So cozy", "WARM VIBES"],
    ["Smooth", "LIKE JAZZ"],
    ["10/10", "WOULD SIP"],
    ["Zen mode", "CALM SIPS"],
    ["Cheers!", "WELL TIMED"],
    ["Sublime", "SIP WIN"],
    ["Golden", "MOMENT"],
    ["Pro move", "TEA MASTER"],
    ["Heaven", "WARM HUG"],
    ["Flawless", "NO NOTES"],
    ["Classy", "PINKY UP"],
    ["Mmm...", "SO GOOD"],
    ["Peak sip", "NAILED IT"],
    ["Vibes", "IMMACULATE"],
    ["On point", "SWEET SPOT"],
    ["Crushed", "EASY WIN"],
    ["Iconic", "CERTIFIED"],
    ["Elite", "SIP LEVEL"],
    ["Champion", "OF SIPS"],
    ["Divine", "JUST WOW"],
  ],
  cold: [
    ["Brrr...", "ICED TEA?"],
    ["RIP tea", "GONE COLD"],
    ["Frozen", "LET IT GO"],
    ["Ice age", "WAS WARM.."],
    ["Too late", "COLD BREW?"],
    ["Oops", "FORGOT ME?"],
    ["Chilly", "MICROWAVE?"],
    ["Cold one", "CHEERS?"],
    ["Ghosted", "SAD MUG"],
    ["Next cup", "BE QUICKER"],
    ["Arctic", "POLAR SIP"],
    ["Ice cold", "MY BAD?"],
    ["Yikes", "SO COLD"],
    ["Tundra", "WHERE R U?"],
    ["Left out", "POOR TEA"],
    ["Snowed", "SNOWED IN"],
    ["Glacier", "SLOW PACE"],
    ["Lukewarm", "AT BEST"],
    ["Shiver", "BRRRRRR"],
    ["Cool...", "TOO COOL"],
    ["Polar", "BEAR SIP"],
    ["Forgot?", "IT HAPPENS"],
    ["Titanic", "SANK IT"],
    ["Late sip", "SO LATE"],
    ["Freezer", "WARM IT UP"],
  ],
};

/** The app's own sounds (tools/make_sounds.py). */
const SOUND = { ready: "sounds/sip_ready.snd", hurry: "sounds/sip_hurry.snd" };

/**
 * A cup goes through these, by the minutes since it was poured: too hot, the golden time to drink it, the last
 * minutes of it, cold. "idle": no cup.
 */
type Phase = "idle" | "hot" | "golden" | "hurry" | "cold";

const LOOK: Record<Phase, { word: string; color: string; led?: string }> = {
  idle: { word: "Pour?", color: WHITE },
  hot: { word: "Too hot", color: "#FF6A2BFF" },
  golden: { word: "Sip time", color: "#FFC83DFF", led: "#FFB000FF" },
  hurry: { word: "Drink!", color: "#FFE14DFF", led: "#FF7A00FF" },
  cold: { word: "Cold", color: "#6EC6FFFF", led: "#2E8BFFFF" },
};

type Settings = { ready: number; warn: number; cold: number; sound: boolean; topic: string };

/** The settings, made consistent: drinkable before it's cold, and the warning inside the golden time. */
function readSettings(values: SettingsValues | null): Settings {
  const int = (v: unknown, fallback: number, min: number, max: number) => {
    const n = typeof v === "number" && Number.isFinite(v) ? Math.round(v) : fallback;
    return Math.min(max, Math.max(min, n));
  };
  const ready = int(values?.ready_min, 5, 0, 60);
  const cold = Math.max(ready + 1, int(values?.cold_min, 25, 2, 180));
  const warn = Math.min(cold - ready, int(values?.warn_min, 3, 1, 30));
  // An ntfy topic is letters, digits, - and _; anything else turns the notifications off rather than going somewhere odd.
  const topic = typeof values?.phone_topic === "string" ? values.phone_topic.trim() : "";
  return { ready, warn, cold, sound: values?.sound !== false, topic: /^[A-Za-z0-9_-]{1,64}$/.test(topic) ? topic : "" };
}

type Cup = { readyAt: number; hurryAt: number; coldAt: number; pouredAt: number };

function cupFrom(pouredAt: number, s: Settings): Cup {
  return {
    pouredAt,
    readyAt: pouredAt + s.ready * MINUTE,
    hurryAt: pouredAt + (s.cold - s.warn) * MINUTE,
    coldAt: pouredAt + s.cold * MINUTE,
  };
}

function phaseAt(cup: Cup | null, now: number): Phase {
  if (!cup) return "idle";
  if (now < cup.readyAt) return "hot";
  if (now < cup.hurryAt) return "golden";
  if (now < cup.coldAt) return "hurry";
  return "cold";
}

// ------------------------------------------------------------------------------------------------- the screen

type Element = Record<string, unknown> & { id: string };

/**
 * Sends only what changed since the last frame and clears what is gone: the countdowns count by themselves, so a
 * frame mostly changes nothing. One frame at a time; a frame asked for meanwhile replaces any frame still waiting.
 */
function createScreen() {
  const shown = new Map<string, string>();
  let busy = false;
  let next: { elements: Element[]; led?: string } | null = null;
  /** Set after a short Back: firmware 1.3.1 has cleared the screen by then, 1.5.1 has not. Either way, start clean. */
  let stale = false;

  async function clearAll(): Promise<void> {
    // Refused (409) on 1.5.1 while a BUSY or CUSTOM timer runs: the draw that follows still goes ahead.
    await device.DisplayClear({ application_name: APP }).catch((err: unknown) => console.error(`${APP}: clear: ${errorText(err)}`));
  }

  function draw(elements: Element[], led?: string) {
    const request = { application_name: APP, priority: 50, elements, ...(led ? { led_notification_color: led } : {}) };
    // busy-lib's types are stricter about optional fields than the firmware; these shapes follow the firmware.
    return device.DisplayDraw(request as never);
  }

  async function send(elements: Element[], led?: string): Promise<void> {
    if (stale) {
      stale = false;
      shown.clear();
      await clearAll();
    }
    const changed = elements.filter((e) => shown.get(e.id) !== JSON.stringify(e));
    const present = new Set(elements.map((e) => e.id));
    const gone = [...shown.keys()].filter((id) => !present.has(id));
    if (led && changed.length === 0 && elements.length > 0) changed.push(elements[0]!);
    try {
      if (gone.length > 0) await device.DisplayClear({ application_name: APP, element_ids: gone });
      if (changed.length > 0) await draw(changed, led);
    } catch (err) {
      // The screen is not what was sent (an id already gone, say): start from a clean one.
      console.error(`${APP}: redrawing everything: ${errorText(err)}`);
      await clearAll();
      await draw(elements, led);
    }
    shown.clear();
    for (const e of elements) shown.set(e.id, JSON.stringify(e));
  }

  return {
    async show(elements: Element[], led?: string): Promise<void> {
      next = { elements, led };
      if (busy) return;
      busy = true;
      while (next) {
        const frame: { elements: Element[]; led?: string } = next;
        next = null;
        await send(frame.elements, frame.led).catch((err: unknown) => console.error(`${APP}: ${errorText(err)}`));
      }
      busy = false;
    },
    /** The next frame clears the screen and sends every element again. */
    reset(): void {
      stale = true;
    },
  };
}

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

const text = (id: string, value: string, font: string, color: string, x: number, y: number, extra: object = {}): Element => ({
  id,
  type: "text",
  text: value,
  font,
  color,
  x,
  y,
  align: "top_left",
  ...extra,
});

const rect = (id: string, x: number, y: number, width: number, height: number, color: string, extra: object = {}): Element => ({
  id,
  type: "rectangle",
  x,
  y,
  width,
  height,
  fill: "solid",
  fill_colors: [color],
  border_width: 0,
  ...extra,
});

/** Counts down to `at` by itself, in the firmware's small digits. */
const countdown = (id: string, at: number, color: string, x: number, y: number, extra: object = {}): Element => ({
  id,
  type: "countdown",
  timestamp: String(Math.ceil(at / 1000)),
  direction: "time_left",
  show_hours: "when_non_zero",
  color,
  x,
  y,
  ...extra,
});

type View = { phase: Phase; cup: Cup | null; now: number; settings: Settings; pouring: boolean; done: boolean; note: Note | null };

/** Which part of animations/mug.anim plays now. */
function mugSection(v: View): { section: string; loop: boolean } {
  if (v.done) return { section: "done", loop: false };
  if (v.pouring) return { section: "pour", loop: false };
  return { section: v.phase, loop: true };
}

/** What the second line counts down to, and the word after it. */
function deadline(v: View): { at: number; word: string } | null {
  if (!v.cup) return null;
  if (v.phase === "hot") return { at: v.cup.readyAt, word: "WAIT" };
  if (v.phase === "golden" || v.phase === "hurry") return { at: v.cup.coldAt, word: "LEFT" };
  return null;
}

/** The text starts here: the mug and its steam stay in x 0..16. */
const X = 18;

/** Front display, 72x16 in color: the mug on the left, the state and its countdown beside it. */
function front(v: View): Element[] {
  // A drawn animation keeps playing what it started with, so a new section gets a new id: the old mug is cleared, the new one starts.
  const motion = mugSection(v);
  const mug: Element = { id: `mug_${motion.section}`, type: "animation", path: "animations/mug.anim", ...motion, x: 0, y: 0 };
  if (v.note) return [mug, text("word", v.note.top, "bold", v.note.color, X, -2), text("hint", v.note.bottom, "tiny", GRAY, X, 10)];
  const look = LOOK[v.phase];
  const out: Element[] = [mug, text("word", look.word, "bold", look.color, X, -2)];
  const due = deadline(v);
  if (due) {
    out.push(countdown(`left_${due.word}`, due.at, WHITE, X, 9));
    // The countdown grows an hours field ("1:05:00") while an hour or more is left.
    out.push(text("hint", due.word, "tiny", GRAY, X + (due.at - v.now >= 60 * MINUTE ? 35 : 25), 10));
  } else {
    out.push(text("hint", v.phase === "cold" ? "DRANK IT?" : "PRESS START", "tiny", GRAY, X, 10));
  }
  return out;
}

/** Back display, 160x80 in gray (the right 12 px are the firmware's status bar): the big mug and the cup's timeline. */
function back(v: View): Element[] {
  const on = { display: "back" };
  const phase = v.note ? "idle" : v.phase;
  const R = 66;
  const out: Element[] = [{ id: "b_mug", type: "image", path: `images/back_${phase}.png`, x: 33, y: 40, align: "center", display: "back" }];

  if (!v.cup || v.note) {
    out.push(text("b_title", v.note ? v.note.top : "Sip Time", "bold", WHITE, R, 4, on));
    const lines = v.note
      ? [v.note.bottom, "", "Next cup?", "Press START", "when you pour."]
      : ["Pour a hot drink,", "then press START.", "", `Best after ${v.settings.ready} min,`, `cold after ${v.settings.cold} min.`];
    lines.forEach((line, i) => out.push(text(`b_line${i}`, line, "tiny", i < 2 ? WHITE : GRAY, R, 22 + i * 8, on)));
    return out;
  }

  const cup = v.cup;
  const look = LOOK[v.phase];
  out.push(text("b_title", look.word, "bold", WHITE, R, 4, on));
  const due = deadline(v);
  if (due) {
    out.push(countdown(`b_left_${due.word}`, due.at, WHITE, R, 20, on));
    out.push(text("b_hint", due.word === "LEFT" ? "TO DRINK IT" : "TILL IT'S NICE", "tiny", GRAY, R + (due.at - v.now >= 60 * MINUTE ? 36 : 26), 21, on));
  } else {
    out.push(text("b_hint", "Gone cold. Drank it?", "tiny", GRAY, R, 21, on));
  }
  const ago = Math.floor((v.now - cup.pouredAt) / MINUTE);
  out.push(text("b_ago", ago < 1 ? "Poured just now" : `Poured ${ago} min ago`, "tiny", GRAY, R, 31, on));

  // The cup's timeline: too hot, golden, the last minutes, cold; the marker is now.
  const W = 78;
  const Y = 52;
  const span = cup.coldAt - cup.pouredAt;
  const end = cup.pouredAt + span * 1.2;
  const px = (t: number) => R + Math.round(((Math.min(t, end) - cup.pouredAt) / (end - cup.pouredAt)) * W);
  const zones: [string, number, number, string][] = [
    ["hot", cup.pouredAt, cup.readyAt, "#7A7A7AFF"],
    ["golden", cup.readyAt, cup.hurryAt, WHITE],
    ["hurry", cup.hurryAt, cup.coldAt, "#B4B4B4FF"],
    ["cold", cup.coldAt, end, "#3A3A3AFF"],
  ];
  for (const [name, a, b, color] of zones) {
    const w = px(b) - px(a);
    // A pixel's gap between zones keeps them apart in gray.
    if (w > 1) out.push(rect(`b_zone_${name}`, px(a), Y, w - 1, 5, color, on));
  }
  const at = Math.min(px(v.now), R + W - 1);
  out.push(rect("b_now", at - 1, Y - 5, 3, 3, WHITE, on));
  out.push(rect("b_now_line", at, Y - 2, 1, 9, WHITE, on));
  if (v.settings.ready > 0 && px(cup.readyAt) - R > 8) out.push(text("b_t1", `${v.settings.ready}m`, "tiny", GRAY, px(cup.readyAt), Y + 9, { ...on, align: "top_mid" }));
  out.push(text("b_t2", `${v.settings.cold}m`, "tiny", GRAY, px(cup.coldAt), Y + 9, { ...on, align: "top_mid" }));
  return out;
}

// ------------------------------------------------------------------------------------------------------- the app

/**
 * Entry point, called at the end of the file: the device runs this script from top to bottom and starts nothing by itself.
 */
function main(): void {
  const screen = createScreen();
  let settings = readSettings(null);
  let pouredAt = 0;
  let cup: Cup | null = null;
  /** The phase last shown: an alert sounds only when the cup moves on while the app watches, never for one already past. */
  let shownPhase: Phase = "idle";
  let pouring = false;
  let done = false;
  let note: Note | null = null;
  let noteTimer: ReturnType<typeof setTimeout> | undefined;
  /** The note shown last, so the same one doesn't come twice in a row. */
  let lastNote = "";
  let ready = false;
  let stopped = false;
  let tick: ReturnType<typeof setTimeout> | undefined;
  let motionTimer: ReturnType<typeof setTimeout> | undefined;

  const report = (err: unknown) => console.error(`${APP}: ${errorText(err)}`);

  function play(path: string): void {
    if (settings.sound) void device.AudioPlay({ application_name: APP, path } as never).catch(report);
  }

  /**
   * A notification on the phone through ntfy.sh, if a topic is set: the two moments worth knowing away from the desk.
   * It carries only these words. Best effort: a failure is logged and the cup goes on.
   */
  function notifyPhone(phase: Phase): void {
    if (!settings.topic || (phase !== "golden" && phase !== "hurry")) return;
    const [title, message] =
      phase === "golden"
        ? ["Sip time", "Your drink is just right now."]
        : ["Drink it!", `It goes cold in ${settings.warn} min.`];
    void fetch(`https://ntfy.sh/${settings.topic}`, {
      method: "POST",
      headers: { Title: title, Tags: phase === "golden" ? "coffee" : "hourglass", Priority: phase === "hurry" ? "high" : "default" },
      body: message,
    })
      .then((res) => {
        if (!res.ok) console.error(`${APP}: phone notification: ntfy answered ${res.status}`);
        else console.log(`${APP}: phone notified (${phase})`);
      })
      .catch((err: unknown) => console.error(`${APP}: phone notification: ${errorText(err)}`));
  }

  function render(led?: string): void {
    if (stopped || !ready) return;
    const now = Date.now();
    const view: View = { phase: phaseAt(cup, now), cup, now, settings, pouring, done, note };
    void screen.show([...front(view), ...back(view)], led);
  }

  /** Looks at the cup now: sounds and lights the change of phase, then sleeps until the next one (or the next marker step). */
  function update(): void {
    if (stopped || !ready) return;
    const now = Date.now();
    if (cup && now - cup.coldAt > FORGET_MS) putAway();
    const phase = phaseAt(cup, now);
    let led: string | undefined;
    if (phase !== shownPhase) {
      const live = shownPhase !== "idle";
      shownPhase = phase;
      if (live) {
        led = LOOK[phase].led;
        if (phase === "golden") play(SOUND.ready);
        if (phase === "hurry") play(SOUND.hurry);
        notifyPhone(phase);
        console.log(`${APP}: ${phase}`);
      }
    }
    render(led);
    schedule(now);
  }

  function schedule(now: number): void {
    if (tick !== undefined) clearTimeout(tick);
    tick = undefined;
    if (!cup || stopped) return;
    const next = [cup.readyAt, cup.hurryAt, cup.coldAt].find((t) => t > now);
    // Cold and staying cold: one look a minute, for the marker and to put the cup away in the end.
    const wait = next !== undefined ? Math.min(next - now + 50, TICK_MS) : MINUTE;
    tick = setTimeout(() => {
      tick = undefined;
      update();
    }, wait);
  }

  function pour(): void {
    pouredAt = Date.now();
    cup = cupFrom(pouredAt, settings);
    localStorage.setItem(CUP_KEY, String(pouredAt));
    done = false;
    note = null;
    if (noteTimer !== undefined) clearTimeout(noteTimer);
    noteTimer = undefined;
    // A new cup starts watching from now: its first change of phase is live.
    shownPhase = phaseAt(cup, pouredAt);
    console.log(`${APP}: poured, best from +${settings.ready} min, cold at +${settings.cold} min`);
    oneShot("pour");
    if (shownPhase === "golden") {
      play(SOUND.ready);
      notifyPhone("golden");
    }
    update();
  }

  /** The drink is finished: the mug takes its last sip and the bar says how it went, then waits for the next cup. */
  function finish(): void {
    const phase = phaseAt(cup, Date.now());
    const verdict: Verdict = phase === "hot" ? "hot" : phase === "cold" ? "cold" : "good";
    const pool = NOTES[verdict].filter(([top]) => top !== lastNote);
    const [top, bottom] = pool[Math.floor(Math.random() * pool.length)]!;
    lastNote = top;
    note = { top, bottom, color: LOOK[verdict === "good" ? "golden" : verdict].color };
    console.log(`${APP}: drunk ${verdict}: ${top}`);
    if (noteTimer !== undefined) clearTimeout(noteTimer);
    noteTimer = setTimeout(() => {
      noteTimer = undefined;
      note = null;
      render();
    }, NOTE_MS);
    putAway();
    oneShot("done");
    update();
  }

  function putAway(): void {
    cup = null;
    pouredAt = 0;
    shownPhase = "idle";
    localStorage.setItem(CUP_KEY, "");
  }

  function oneShot(which: "pour" | "done"): void {
    if (motionTimer !== undefined) clearTimeout(motionTimer);
    pouring = which === "pour";
    done = which === "done";
    motionTimer = setTimeout(
      () => {
        motionTimer = undefined;
        pouring = false;
        done = false;
        render();
      },
      which === "pour" ? POUR_MS : DONE_MS,
    );
  }

  function quit(): void {
    stopped = true;
    if (tick !== undefined) clearTimeout(tick);
    if (motionTimer !== undefined) clearTimeout(motionTimer);
    if (noteTimer !== undefined) clearTimeout(noteTimer);
    // The handler calling quit() is the last handle: detach it once that callback has returned.
    setTimeout(unbind, 0);
  }

  const unbind = listen("input", (event) => {
    if (stopped || !ready || event.action !== "short") return;
    // Start (or the wheel's press): the first press is "poured", the second "drunk".
    if (event.key === "start" || event.key === "ok") {
      if (cup) finish();
      else pour();
    } else if (event.key === "back") {
      // Firmware 1.3.1 clears the app's screen on a short Back. The cup stays: opening the app again picks it up.
      screen.reset();
      quit();
    }
  });

  void loadValues()
    .then((values) => {
      settings = readSettings(values);
    })
    .catch(report)
    .finally(() => {
      if (stopped) return;
      // A cup poured before the app was closed: carry on with it, without replaying the alerts it already had.
      const stored = Number(localStorage.getItem(CUP_KEY) ?? "");
      if (stored > 0 && stored <= Date.now()) {
        pouredAt = stored;
        cup = cupFrom(pouredAt, settings);
        shownPhase = phaseAt(cup, Date.now());
      }
      ready = true;
      update();
    });
}

main();
