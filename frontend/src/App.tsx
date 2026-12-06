import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";

const moodOptions = [
  ["Creative", "brush"], ["Playful", "smile"], ["Relaxed", "leaf"], ["Active", "bolt"],
  ["Focused", "target"], ["Social", "people"], ["Adventurous", "compass"], ["Curious", "search"],
] as const;
const times = ["15 min", "30 min", "45 min", "1 hour", "2 hours"];
const minuteLimits = [15, 30, 45, 60, 120];
const budgets = ["Free", "Up to $10", "Up to $30", "Up to $50", "Up to $75"];
const budgetLimits = [0, 10, 30, 50, 75];
const distanceLimits = [1, 3, 5, 10, null];
const distanceLabels = ["Within 1 mile", "Within 3 miles", "Within 5 miles", "Within 10 miles", "Anywhere"];
const dropDuration = 680;
const landedPause = 1500;
const steps = [
  { label: "Mood", title: "What’s your mood?", currency: "Mood coins", tip: "Write how you’re feeling, choose a mood below, or do both.", icon: "smile" },
  { label: "Time", title: "How much time do you have?", currency: "Time coins", tip: "Make room for a quick break or a longer outing.", icon: "clock" },
  { label: "Budget", title: "What’s your budget?", currency: "Budget bills", tip: "Choose what you feel comfortable spending.", icon: "bill" },
  { label: "Distance", title: "How far from NJIT?", currency: "Distance tokens", tip: "Maximum one-way distance from the Newark campus.", icon: "pin" },
] as const;

type Preferences = { moods: string[]; moodNote: string; time: number; budget: number; distance: number };
type Stage = "wizard" | "edit" | "loading" | "browse" | "dispensing" | "receipt";
const initial: Preferences = { moods: [], moodNote: "", time: 2, budget: 0, distance: 4 };
const sorts = ["Best match", "Price", "Time"] as const;
type Sort = typeof sorts[number];

type Card = {
  id: string; title: string; passage: string; minutes: number; cost: number;
  venue_name?: string; address?: string; source_url?: string; distance_miles?: number;
  traits?: string[]; moods?: string[];
  matched_keywords?: string[]; matched_presets?: string[]; matched_signals?: string[];
};
type Activity = { id: string; name: string; wrapperName: string; description: string; time: number; price: number; icon: string; style: string; venue?: string; address?: string; sourceUrl?: string; miles?: number; matches: string[] };
type BrowseResult = {
  retrieved: Card[]; browse_token: string; preference_notices?: string[]; empty_message?: string | null;
};
type Receipt = {
  answer: string;
  citation: { id: string; url: string };
  evidence?: { passage: string; notes: { trait: string; text: string }[] };
};
type Purchase = {
  activity: Activity; issuedAt: Date; token: string;
  status: "printing" | "ready" | "error" | "expired";
  receipt?: Receipt; error?: string;
};

const wrapperColors = ["coral", "lavender", "sky", "terracotta"];
const wrapperNames: Record<string, string> = {
  "Fat sandwich at RU Hungry": "Fat Sandwich\nRU Hungry",
  "Espresso break at Method Cafe": "Espresso\nMethod Cafe",
  "Bubble tea at Intrinsic Cafe": "Bubble Tea\nIntrinsic Cafe",
  "Portuguese barbecue at Ferry Street Barbecue": "Portuguese BBQ\nFerry Street",
  "Browse books at the Main Library": "Browse Books\nMain Library",
  "Try indoor bouldering at Method": "Bouldering\nMethod",
  "Public roller skate at Branch Brook": "Roller Skate\nBranch Brook",
  "Book an infrared sauna session at The Salt Cavern": "Infrared Sauna\nSalt Cavern",
  "Book a salt-room session at The Salt Cavern": "Salt Room\nSalt Cavern",
  "Intro to wheel throwing at Mud Clay Studio": "Wheel Throwing\nMud Clay",
  "Pottery wheel class at Clay by Indigo Road": "Pottery Wheel\nIndigo Road",
};

const musicPicks = new Set(["ACT-21", "ACT-23", "ACT-24"]);
const drinkPicks = /^(?:blind tea|coffee at|espresso|bubble tea|chai)/i;

function packageIcon(card: Card) {
  const traits = new Set(card.traits);
  const primaryMood = card.moods?.[0]?.toLowerCase();
  if (musicPicks.has(card.id)) return "music";
  if (traits.has("drink") && (!traits.has("food") || drinkPicks.test(card.title))) return "cup";
  if (["food", "meal", "snack"].some(trait => traits.has(trait))) return "plate";
  if (/photo|camera/i.test(card.title)) return "camera";
  if (/museum|gallery/i.test(card.title)) return "museum";
  if (traits.has("game") || traits.has("puzzle")) return "dice";
  if (traits.has("hands_on") || primaryMood === "creative") return "brush";
  if (traits.has("outdoor")) return "leaf";
  if (traits.has("movement") || primaryMood === "active") return "bolt";
  if (traits.has("small_group") || primaryMood === "social") return "people";
  if (primaryMood === "adventurous") return "compass";
  return "spark";
}

function toActivity(card: Card): Activity {
  const index = Number(card.id.split("-")[1]) - 1;
  return {
    id: card.id, name: card.title, wrapperName: wrapperNames[card.title] ?? card.title,
    description: card.passage, time: card.minutes,
    price: card.cost, venue: card.venue_name, address: card.address,
    sourceUrl: card.source_url, miles: card.distance_miles,
    matches: [...new Set([...(card.matched_presets ?? []), ...(card.matched_signals ?? []),
      ...(card.matched_keywords ?? [])].map(match => match.replace(/_/g, " ")))],
    icon: packageIcon(card), style: wrapperColors[index % wrapperColors.length] ?? wrapperColors[0],
  };
}

function query(prefs: Preferences) {
  return {
    mood_note: prefs.moodNote.trim(),
    mood_presets: prefs.moods,
    minutes: minuteLimits[prefs.time],
    budget: budgetLimits[prefs.budget],
    max_distance_miles: distanceLimits[prefs.distance],
  };
}

class RequestError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

async function request<T>(route: string, payload: object): Promise<T> {
  const response = await fetch(route, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new RequestError(data.error || "The machine is unavailable. Try again.", response.status);
  return data;
}

const paths: Record<string, ReactNode> = {
  machine: <><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M14 3v18M7 7h4m-4 4h4m-4 6h4m6-9v2m0 3v1" /></>,
  smile: <><circle cx="12" cy="12" r="8.5" /><path d="M8.5 13.5a4 4 0 0 0 7 0M9 9.5h.01m6 0h.01" /></>,
  brush: <><path d="m13 13 6.5-7.5a1.4 1.4 0 0 0-2-2L10 10m0 0 3 3m-3-3-1.5 1.5m4.5 1.5-1.5 1.5M11.5 14.5c-.2 3.8-2.6 5-7.5 5 1.7-1.4 1-3.1 2-4.7 1-1.8 3.8-2.1 5.5-.3Z" /></>,
  leaf: <><path d="M20 4c-9 0-14 4-14 10a4 4 0 0 0 4 4c6 0 10-5 10-14ZM4 20 14 10" /></>,
  bolt: <path d="m13 2-8 12h6l-1 8 9-12h-6l1-8Z" />,
  target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></>,
  people: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2m1-15a3 3 0 0 1 0 6m1 3a5 5 0 0 1 4 5v1" /></>,
  compass: <><circle cx="12" cy="12" r="9" /><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6" /><path d="m15 15 4.5 4.5" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></>,
  bill: <><rect x="3" y="6" width="18" height="12" rx="2" /><circle cx="12" cy="12" r="2.5" /><path d="M6 9v6m12-6v6" /></>,
  pin: <><path d="M19 10c0 5-7 11-7 11s-7-6-7-11a7 7 0 1 1 14 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
  bookmark: <path d="M6 4h12v16l-6-4-6 4V4Z" />,
  history: <><path d="M4 12a8 8 0 1 0 1-4m-1-4v5h5m3-2v5l3 2" /></>,
  more: <><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
  back: <path d="M20 12H5m6-6-6 6 6 6" />,
  down: <path d="M12 4v15m-6-6 6 6 6-6" />,
  expand: <path d="M14 4h6v6m0-6-6 6M10 20H4v-6m0 6 6-6" />,
  check: <path d="m5 12 4 4L19 6" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  sliders: <><path d="M4 7h5m4 0h7M4 12h10m4 0h2M4 17h3m4 0h9" /><circle cx="11" cy="7" r="2" /><circle cx="16" cy="12" r="2" /><circle cx="9" cy="17" r="2" /></>,
  flag: <path d="M6 21V4l13 2-4 4 4 4-13-2" />,
  cup: <><path d="M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5ZM17 10h2a2 2 0 0 1 0 4h-2M8 6V3m4 3V3" /></>,
  plate: <>
    <circle cx="12" cy="12" r="10.55" strokeWidth="1.5" />
    <path strokeWidth=".85" d="M7.8 6.5v3.2m1.4-3.2v3.2m1.4-3.2v3.2" />
    <g fill="currentColor" stroke="none">
      <path d="M7.38 9.1h3.64v.65a1.82 1.82 0 0 1-1.22 1.72l.15 5.9a.75.75 0 0 1-1.5 0l.15-5.9a1.82 1.82 0 0 1-1.22-1.72Z" />
      <ellipse cx="14.45" cy="9.2" rx="2.03" ry="3" />
      <rect x="13.7" y="11" width="1.5" height="7.15" rx=".75" />
    </g>
  </>,
  music: <><path d="M10 17V5l10-2v12M10 9l10-2" /><ellipse cx="7" cy="17.5" rx="3" ry="2.3" /><ellipse cx="17" cy="15.5" rx="3" ry="2.3" /></>,
  spark: <path d="M12 3v18M3 12h18M6 6l12 12M18 6 6 18" />,
  museum: <path d="m3 9 9-5 9 5H3Zm2 11h14M7 12v5m5-5v5m5-5v5" />,
  dice: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M8 8h.01m8 0h.01m-4 4h.01m-4 4h.01m8 0h.01" /></>,
  camera: <><path d="M4 7h4l2-3h4l2 3h4v12H4Z" /><circle cx="12" cy="13" r="3" /></>,
};

function Icon({ name }: { name: string }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true">{paths[name]}</svg>;
}

function formatTime(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const remaining = minutes % 60;
  return [hours && `${hours} hr`, remaining && `${remaining} min`].filter(Boolean).join(" ");
}

function priceLabel(price: number) {
  return price === 0 ? "Free" : `$${price}`;
}

const receiptPrice = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const receiptDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function Package({ activity }: { activity: Activity }) {
  return <span className={`package ${activity.style}`} data-icon={activity.icon} aria-hidden="true">
    <span className="pack-content">
      <span className="pack-brand">DOPAMENU</span>
      <span className="pack-art"><Icon name={activity.icon} /></span>
      <strong className={activity.wrapperName.length > 28 ? "pack-title is-long" : "pack-title"}>
        {activity.wrapperName}
      </strong>
    </span>
  </span>;
}

function Dialog({ children, onClose, label, kind }: { children: ReactNode; onClose: () => void; label: string; kind?: string }) {
  const element = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = element.current;
    node?.showModal();
    return () => node?.close();
  }, []);
  return <dialog className={`dialog ${kind ?? ""}`} ref={element} aria-label={label}
    onCancel={event => { event.preventDefault(); onClose(); }} onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="dialog-inner">
      <button className="close button-icon" aria-label="Close" onClick={onClose}><Icon name="close" /></button>
      {children}
    </div>
  </dialog>;
}

function ActivityStats({ activity }: { activity: Activity }) {
  return <dl className="activity-stats">
    <div><dt>Duration</dt><dd>{formatTime(activity.time)}</dd></div>
    <div><dt>Est. cost</dt><dd>{priceLabel(activity.price)}</dd></div>
    {activity.venue && activity.miles !== undefined && <div><dt>From NJIT</dt><dd>About {activity.miles} mi</dd></div>}
  </dl>;
}

export default function App() {
  const [stage, setStage] = useState<Stage>("wizard");
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<Preferences>(initial);
  const [preferences, setPreferences] = useState<Preferences>(initial);
  const [sort, setSort] = useState<Sort>("Best match");
  const [browseToken, setBrowseToken] = useState("");
  const [notices, setNotices] = useState<string[]>([]);
  const [emptyMessage, setEmptyMessage] = useState("No matching snacks.");
  const [activities, setActivities] = useState<Activity[]>([]);
  const [seen, setSeen] = useState<Record<string, Activity>>({});
  const [error, setError] = useState("");
  const [hovered, setHovered] = useState<string | null>(null);
  const [detail, setDetail] = useState<Activity | null>(null);
  const [purchase, setPurchase] = useState<Purchase | null>(null);
  const [showReceipt, setShowReceipt] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [drawer, setDrawer] = useState<"menu" | "saved" | "history" | null>(null);
  const [dropping, setDropping] = useState<{ x: number; y: number; endX: number; endY: number; width: number; height: number } | null>(null);
  const screenTitle = useRef<HTMLHeadingElement>(null);
  const touchButton = useRef<HTMLButtonElement>(null);
  const cabinet = useRef<HTMLDivElement>(null);
  const collection = useRef<HTMLButtonElement>(null);
  const focusDestination = useRef(false);
  const dispenseLock = useRef(false);
  const chosen = purchase?.activity;
  const packLanded = Boolean(chosen) && (stage === "receipt" || (stage === "dispensing" && !dropping));
  const closeup = stage === "wizard" || stage === "edit";
  const stocked = stage === "browse" || stage === "dispensing" || stage === "receipt";
  const busy = stage === "loading" || stage === "dispensing";

  useEffect(() => {
    if (!focusDestination.current) return;
    if (closeup) {
      screenTitle.current?.focus({ preventScroll: true });
      focusDestination.current = false;
    } else if (stage === "browse") {
      touchButton.current?.focus({ preventScroll: true });
      focusDestination.current = false;
    }
  }, [stage, step, closeup]);

  const ranked = useMemo(() => {
    if (sort === "Price") return [...activities].sort((a, b) => a.price - b.price);
    if (sort === "Time") return [...activities].sort((a, b) => a.time - b.time);
    return activities;
  }, [activities, sort]);
  const inspected = ranked.find(activity => activity.id === hovered) ?? ranked[0];
  const drawerActivities = (drawer === "saved" ? saved : drawer === "history" ? history : [])
    .flatMap(id => seen[id] ? [seen[id]] : []);
  const currency = closeup ? draft : preferences;
  const moodSelection = [draft.moodNote.trim() && "Note added", draft.moods.length > 0 && `${draft.moods.length} selected`].filter(Boolean).join(" · ");

  const goToStep = (index: number) => {
    focusDestination.current = true;
    setStep(index);
  };

  const startOver = () => {
    focusDestination.current = true;
    setDraft(initial);
    setError("");
    setStep(0);
    setPurchase(null);
    setDropping(null);
    setShowReceipt(false);
    setDetail(null);
    setDrawer(null);
    setStage("wizard");
  };

  const edit = () => {
    focusDestination.current = true;
    setDraft(preferences);
    setError("");
    setStage("edit");
  };

  const activate = async () => {
    const returnStage = closeup && stage === "edit" ? "edit" : "wizard";
    setError("");
    setStage("loading");
    try {
      const result = await request<BrowseResult>("/browse", query(draft));
      const picks = result.retrieved.map(toActivity);
      setActivities(picks);
      setNotices(result.preference_notices ?? []);
      setEmptyMessage(result.empty_message ?? "No matching snacks.");
      setBrowseToken(result.browse_token);
      setSeen(current => ({ ...current, ...Object.fromEntries(picks.map(pick => [pick.id, pick])) }));
      setPreferences(draft);
      setPurchase(null);
      setHovered(null);
      focusDestination.current = true;
      setStage("browse");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to stock the machine.");
      focusDestination.current = true;
      setStage(returnStage);
    }
  };

  const printReceipt = async (pick: Purchase) => {
    setPurchase(current => current?.issuedAt === pick.issuedAt
      ? { ...current, status: "printing", error: undefined } : current);
    try {
      const receipt = await request<Receipt>("/vend", { browse_token: pick.token, activity_id: pick.activity.id });
      setPurchase(current => current?.issuedAt === pick.issuedAt
        ? { ...current, status: "ready", receipt } : current);
    } catch (failure) {
      const expired = failure instanceof RequestError && failure.status === 409;
      setPurchase(current => current?.issuedAt === pick.issuedAt
        ? { ...current, status: expired ? "expired" : "error",
            error: failure instanceof Error ? failure.message : "Unable to print the receipt." }
        : current);
    }
  };

  const dispense = (activity: Activity) => {
    if (dispenseLock.current) return;
    dispenseLock.current = true;
    setError("");
    const body = cabinet.current?.getBoundingClientRect();
    const pack = cabinet.current?.querySelector(`[data-package="${activity.id}"] .package`)?.getBoundingClientRect();
    const slot = collection.current?.getBoundingClientRect();
    if (body && pack && slot) {
      setDropping({
        x: pack.left - body.left, y: pack.top - body.top, width: pack.width, height: pack.height,
        endX: slot.left + slot.width / 2 - pack.left - pack.width / 2,
        endY: slot.top + slot.height / 2 - pack.top - pack.height / 2,
      });
    }
    const pick: Purchase = { activity, issuedAt: new Date(), token: browseToken, status: "printing" };
    setPurchase(pick);
    setDetail(null);
    setStage("dispensing");
    void printReceipt(pick);

    const openReceipt = () => {
      setDropping(null);
      setHistory(current => [activity.id, ...current.filter(id => id !== activity.id)]);
      setStage("receipt");
      setShowReceipt(true);
      dispenseLock.current = false;
    };
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches && body && pack && slot) {
      window.setTimeout(() => {
        setDropping(null);
        window.setTimeout(openReceipt, landedPause);
      }, dropDuration);
    } else {
      openReceipt();
    }
  };

  const toggleSaved = (id: string) => {
    setSaved(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id]);
  };

  function preferenceControl(index: number) {
    if (index === 3) return <div className="distance-control">
      <output htmlFor="distance">{distanceLabels[draft.distance]}</output>
      <input id="distance" type="range" min={0} max={4} step={1} value={draft.distance}
        aria-label="Distance from NJIT" aria-valuetext={distanceLabels[draft.distance]}
        style={{ "--progress": `${draft.distance * 25}%` } as CSSProperties}
        onChange={event => setDraft({ ...draft, distance: Number(event.target.value) })} />
      <div className="distance-labels">
        {distanceLabels.map((label, i) => <button key={label} aria-pressed={i === draft.distance}
          onClick={() => setDraft({ ...draft, distance: i })}>{label}</button>)}
      </div>
    </div>;
    if (index === 0) return <div className="mood-control">
      <label className="mood-note">
        <span>In your own words <small>Optional</small></span>
        <textarea rows={2} maxLength={500} placeholder="I’m restless and want to get outside…"
          value={draft.moodNote} onChange={event => setDraft({ ...draft, moodNote: event.target.value })} />
      </label>
      <div className="mood-choices">
        <span className="mood-choices-label">Pick any that fit</span>
        <div className="options mood-options" role="group" aria-label="Mood choices">
          {moodOptions.map(([label, icon]) => {
            const selected = draft.moods.includes(label);
            return <button key={label} aria-pressed={selected}
              onClick={() => setDraft({ ...draft, moods: selected ? draft.moods.filter(mood => mood !== label) : [...draft.moods, label] })}>
              <Icon name={icon} /><span>{label}</span>
            </button>;
          })}
        </div>
      </div>
    </div>;
    const kind = index === 1 ? "time" : "budget";
    return <div className="options single-options">
      {(index === 1 ? times : budgets).map((label, i) => <button key={label} aria-pressed={draft[kind] === i}
        onClick={() => setDraft({ ...draft, [kind]: i })}><Icon name={steps[index].icon} /><span>{label}</span></button>)}
    </div>;
  }

  const receiptBackdrop = (stage === "dispensing" && packLanded) || showReceipt;

  return <main className={`app${receiptBackdrop ? " has-receipt-backdrop" : ""}`}>
    <section className="station" aria-label="Dopamenu activity vending machine">
        <div className={`viewport ${closeup ? "is-close" : ""} ${stage === "loading" ? "is-stocking" : ""} ${stage === "dispensing" || (stage === "receipt" && showReceipt) ? "is-vending" : ""}`}>
          <div className="viewport-grid" />
          {!closeup && <div className="filters" role="group" aria-label="Shelf filters and machine controls">
            <label className="sort-control">
              <span className="micro"><Icon name="sliders" /> Sort by</span>
              <select value={sort} disabled={busy} onChange={event => { setSort(event.target.value as Sort); setHovered(null); }}>
                {sorts.map(item => <option key={item}>{item}</option>)}
              </select>
            </label>
            <button className="machine-menu" aria-label="Machine menu" aria-haspopup="dialog" disabled={busy}
              onClick={() => setDrawer("menu")}><Icon name="more" /></button>
          </div>}
          <div ref={cabinet} className="cabinet">
            <div className="cabinet-name"><Icon name="machine" /><span>DOPAMENU<small>ACTIVITY VENDING CO.</small></span></div>
            <div className="bay-label micro"><span><i /> FRESH PICKS</span><span>{stocked ? String(ranked.length).padStart(2, "0") : "—"} IN STOCK</span></div>
            <div className="glass">
              <div className="shelves" aria-label={stocked ? "Activity packages" : undefined} aria-hidden={!stocked}>
                {Array.from({ length: 12 }, (_, index) => {
                  const item = ranked[index];
                  return <div className="shelf-slot" key={index}>
                    <span className="coil" aria-hidden="true" />
                    {stocked && item
                      ? <button className={`shelf-pick ${stage === "dispensing" && chosen?.id === item.id ? "is-dropping" : ""}`} data-package={item.id}
                          disabled={busy} aria-label={`View ${item.name}, ${priceLabel(item.price)}`}
                          onMouseEnter={() => setHovered(item.id)} onFocus={() => setHovered(item.id)}
                          onClick={() => { setHovered(item.id); setDetail(item); }}><Package activity={item} /></button>
                      : <span aria-hidden="true" className="empty-pack" />}
                    <span className="shelf-edge"><span>{String.fromCharCode(65 + Math.floor(index / 4))}{index % 4 + 1}</span><span>{stocked && item ? priceLabel(item.price) : "—"}</span></span>
                  </div>;
                })}
              </div>
              {!ranked.length && stocked && <div className="glass-message">{emptyMessage}<br /><button onClick={edit}>Edit preferences <Icon name="arrow" /></button></div>}
              {stage === "loading" && <div className="glass-message micro" role="status">STOCKING YOUR SHELVES…</div>}
            </div>

            <div className="screen-frame">
              <div className="frame-detail"><span /><span /></div>
              {closeup ? <div className={`touchscreen ${stage === "edit" ? "editing" : "questionnaire"}`}>
                <div className="os-bar micro">
                  <span><Icon name="machine" /> DOPAMENU OS</span>
                  <span><i /> SYSTEM ONLINE <button className="machine-menu" aria-label="Machine menu" aria-haspopup="dialog"
                    onClick={() => setDrawer("menu")}><Icon name="more" /></button></span>
                </div>
                {error && <p role="alert" className="machine-error">{error}</p>}
                {stage === "wizard" ? <>
                  <div className={`wizard-content${step === 0 ? " mood-step" : ""}`} key={step}>
                    <div className="progress" aria-label={`Step ${step + 1} of ${steps.length}`}>
                      {steps.map((item, index) => <div key={item.label} className={index <= step ? "filled" : ""} aria-current={index === step ? "step" : undefined}>
                        <i /> <span>{item.label}</span>
                      </div>)}
                    </div>
                    <div className="question">
                      <div className="question-kicker micro"><span><Icon name={steps[step].icon} /></span> 0{step + 1} / {steps[step].currency}</div>
                      <h2 ref={screenTitle} tabIndex={-1}>{steps[step].title}</h2>
                      <p>{steps[step].tip}</p>
                    </div>
                    {preferenceControl(step)}
                  </div>
                  <div className="screen-actions">
                    {step > 0 ? <button className="text-button" onClick={() => goToStep(step - 1)}><Icon name="back" /> Back</button>
                      : <span className="selection-label"><i /> {moodSelection || "Mood is optional"}</span>}
                    <button className="primary-button" onClick={() => step === steps.length - 1 ? activate() : goToStep(step + 1)}>
                      {step === steps.length - 1 ? "Find my fun" : "Next question"} <Icon name="arrow" />
                    </button>
                  </div>
                </> : <>
                  <div className="edit-content">
                    <div className="question">
                      <div className="question-kicker micro"><span><Icon name="sliders" /></span> YOUR CURRENCY</div>
                      <h2 ref={screenTitle} tabIndex={-1}>Edit your preferences.</h2>
                    </div>
                    <div className="edit-grid">
                      {steps.map((item, index) => <section key={item.label} aria-label={item.label}><h3>{item.label}</h3>{preferenceControl(index)}</section>)}
                    </div>
                  </div>
                  <div className="screen-actions">
                    <button className="text-button" onClick={() => { focusDestination.current = true; setStage("browse"); }}><Icon name="back" /> Cancel</button>
                    <button className="primary-button" onClick={activate}>Find my fun <Icon name="arrow" /></button>
                  </div>
                </>}
              </div> : <button className="touchscreen mini-screen" disabled={busy} ref={touchButton} onClick={edit} aria-label="Edit preferences on the touchscreen">
                <span className="mini-os micro"><i /> DOPAMENU OS</span>
                <span className="mini-content">
                  <span className="mini-icon"><Icon name={stage === "loading" ? "machine" : inspected?.icon ?? "sliders"} /></span>
                  <small className="micro" role="status">{stage === "dispensing" ? "PRINTING RECEIPT…" : stage === "loading" ? "PROCESSING" : inspected ? "ON THE SHELF" : "YOUR PICKS"}</small>
                  <strong>{stage === "loading" ? "Getting your picks ready." : inspected?.name ?? "No exact matches."}</strong>
                  {stocked && notices.length > 0 && <span className="mini-location">{notices.join(" ")}</span>}
                  <span className="mini-description">{stage === "loading" ? "One moment…" : inspected?.description ?? "Try widening your filters."}</span>
                  {stocked && inspected && <span className="mini-stats">{formatTime(inspected.time)} · {priceLabel(inspected.price)}</span>}

                </span>
                <span className="mini-cta"><Icon name="expand" /> Edit preferences <Icon name="arrow" /></span>
              </button>}
            </div>

            <div className="hardware" aria-hidden="true">
              <div className="keypad">{Array.from({ length: 9 }, (_, n) => <i key={n}>{n + 1}</i>)}</div>
              <div className="coin-hardware"><span><i /></span><small>COIN SLOT</small></div>
            </div>
            <button ref={collection} className={`collection ${packLanded ? "has-pick" : ""}`} disabled={stage !== "receipt" || !chosen}
              onClick={() => setShowReceipt(true)}>
              <span className="micro"><Icon name="down" /> {stage === "receipt" ? "VIEW RECEIPT" : "PUSH TO COLLECT"}</span>
              <span className="collection-opening">{packLanded && chosen && <Package activity={chosen} />}</span>
            </button>
            <div className="serial micro" aria-hidden="true"><span>DM–01</span><i /><i /><i /></div>
            {stage === "dispensing" && chosen && dropping && <div className="dropping-pack" aria-hidden="true" style={{
              "--drop-duration": `${dropDuration}ms`,
              left: dropping.x, top: dropping.y, width: dropping.width, height: dropping.height,
              "--drop-x": `${dropping.endX}px`, "--drop-y": `${dropping.endY}px`,
            } as CSSProperties}><Package activity={chosen} /></div>}
          </div>
        </div>
    </section>

    {detail && <Dialog label={detail.name} onClose={() => setDetail(null)}>
      <div className="detail-visual"><Package activity={detail} /></div>
      <div className="detail-copy">
        <span className="micro">FROM THE SHELF / {detail.id}</span>
        <h2>{detail.name}</h2><p>{detail.description}</p>
        <ActivityStats activity={detail} />
        {detail.matches.length > 0 && <p className="match-note">Matches {detail.matches.slice(0, 5).join(", ")}</p>}
        {detail.address && <p className="location"><Icon name="pin" /> {detail.address}</p>}
        {detail.sourceUrl && <p><a className="underline" href={detail.sourceUrl} target="_blank" rel="noreferrer">Visit venue website</a></p>}
        {error && <p role="alert" className="machine-error">{error}</p>}
        <div className="dialog-actions">
          <button className="secondary-button" onClick={() => toggleSaved(detail.id)} aria-pressed={saved.includes(detail.id)}><Icon name="bookmark" /> {saved.includes(detail.id) ? "Saved" : "Save"}</button>
          <button className="primary-button" onClick={() => dispense(detail)}>Dispense my pick <Icon name="down" /></button>
        </div>
      </div>
    </Dialog>}

    {showReceipt && purchase && <Dialog label="Your activity receipt" kind="receipt-dialog" onClose={() => setShowReceipt(false)}>
      <article className="receipt-paper">
        <header className="receipt-header">
          <Icon name="machine" />
          <span>DOPAMENU</span>
          <h2 className="micro">ACTIVITY RECEIPT</h2>
        </header>
        <dl className="receipt-meta">
          <div><dt>Receipt no.</dt><dd>DM-{purchase.issuedAt.getTime().toString(36).toUpperCase()}</dd></div>
          <div><dt>Issued</dt><dd><time dateTime={purchase.issuedAt.toISOString()}>{receiptDate.format(purchase.issuedAt)}</time></dd></div>
        </dl>
        <div className="receipt-item">
          <div><span className="micro">1 × ACTIVITY</span><h3>{purchase.activity.name}</h3></div>
          <strong>{receiptPrice.format(purchase.activity.price)}</strong>
        </div>
        <p className="receipt-description">{purchase.activity.description}</p>
        <dl className="receipt-details">
          <div><dt>Duration</dt><dd>{formatTime(purchase.activity.time)}</dd></div>
        </dl>
        <div className="receipt-total"><span>ESTIMATED TOTAL</span><strong>{receiptPrice.format(purchase.activity.price)}</strong></div>
        <p className="receipt-disclaimer">Demo receipt · No payment was taken.</p>
        <section className="receipt-mood">
          <h3><Icon name="smile" /> Why this pick fits</h3>
          {purchase.status === "printing" && <p role="status">Printing your recommendation…</p>}
          {purchase.receipt && <p>{purchase.receipt.answer}</p>}
          {purchase.receipt?.evidence && <details className="receipt-evidence">
            <summary>Source used</summary>
            <blockquote>{purchase.receipt.evidence.passage}</blockquote>
            {purchase.receipt.evidence.notes.length > 0 && <ul>
              {purchase.receipt.evidence.notes.map(note => <li key={note.trait}>
                <strong>{note.trait.replace(/_/g, " ")}</strong> {note.text}
              </li>)}
            </ul>}
          </details>}
          {purchase.error && <p role="alert">{purchase.error}</p>}
          {purchase.status === "error" && <button className="text-button" onClick={() => void printReceipt(purchase)}>Retry receipt</button>}
          {purchase.status === "expired" && <button className="text-button" onClick={() => { setShowReceipt(false); edit(); }}>Stock the machine again</button>}
          <a href={purchase.receipt?.citation.url ?? `/source/${encodeURIComponent(purchase.activity.id)}`}
            target="_blank" rel="noreferrer">Open source {purchase.activity.id}</a>
        </section>
        <div className="dialog-actions">
          <button className="secondary-button" aria-pressed={saved.includes(purchase.activity.id)} onClick={() => toggleSaved(purchase.activity.id)}><Icon name="bookmark" /> {saved.includes(purchase.activity.id) ? "Saved" : "Save activity"}</button>
          <button className="primary-button" onClick={() => setShowReceipt(false)}>Let’s go! <Icon name="check" /></button>
        </div>
        <button className="text-button try-again" onClick={() => { setShowReceipt(false); setPurchase(null); setStage("browse"); }}>Try another <Icon name="arrow" /></button>
      </article>
    </Dialog>}

    {drawer === "menu" && <Dialog key="menu" label="Machine menu" kind="list-dialog" onClose={() => setDrawer(null)}>
      <div className="detail-copy">
        <span className="micro">DOPAMENU OS</span>
        <h2>Machine menu</h2>
        <div className="menu-actions">
          <button onClick={() => setDrawer("saved")}><Icon name="bookmark" /> Saved activities <small>{saved.length}</small></button>
          <button onClick={() => setDrawer("history")}><Icon name="clock" /> History <small>{history.length}</small></button>
          <a href="/demo">RAG demonstration and evidence</a>
          <button onClick={startOver}><Icon name="history" /> Start over <Icon name="arrow" /></button>
        </div>
        <p className="menu-summary"><strong>Preferences</strong> {currency.moods.join(" + ") || (currency.moodNote.trim() ? "Mood note added" : "Any mood")} · {times[currency.time]} · {budgets[currency.budget]} · {distanceLabels[currency.distance]}</p>
      </div>
    </Dialog>}

    {(drawer === "saved" || drawer === "history") && <Dialog key={drawer} label={drawer === "saved" ? "Saved activities" : "Machine history"} kind="list-dialog" onClose={() => setDrawer(null)}>
      <div className="detail-copy">
        <span className="micro">{drawer === "saved" ? "YOUR STASH" : "PAST PICKS"}</span>
        <h2>{drawer === "saved" ? "Saved activities" : "Machine history"}</h2>
        {drawerActivities.length ? drawerActivities.map(item => <div className="drawer-item" key={item.id}>
          <span><Icon name={item.icon} /></span><div><strong>{item.name}</strong><p>{formatTime(item.time)} · {priceLabel(item.price)}</p></div>
          <button className="button-icon" aria-label={saved.includes(item.id) ? `Unsave ${item.name}` : `Save ${item.name}`} aria-pressed={saved.includes(item.id)} onClick={() => toggleSaved(item.id)}><Icon name="bookmark" /></button>
        </div>) : <p className="empty-message">{drawer === "saved" ? "Save an activity to keep it here for later." : "Your dispensed activities will show up here."}</p>}
      </div>
    </Dialog>}
  </main>;
}
