import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { isPreferenceFollowUp, readLimits, readMoods } from "./dialogue";
import { RequestError, request } from "./services/api";
import type {
  Activity, BrowseResult, BudgetPreset, Card, DialogueEntry, Feedback, Preferences, Purchase, Receipt, TimePreset,
} from "./types";
import robotImage from "./robot.png";

const moodOptions = [
  ["Creative", "brush"], ["Playful", "smile"], ["Relaxed", "leaf"], ["Active", "bolt"],
  ["Focused", "target"], ["Social", "people"], ["Adventurous", "compass"], ["Curious", "search"],
] as const;
const timePresets = [
  { label: "Up to 20 minutes", min: 0, max: 20 },
  { label: "20–40 minutes", min: 20, max: 40 },
  { label: "40 minutes–1 hour", min: 40, max: 60 },
  { label: "1 hour+", min: 60, max: null },
] as const;
const budgetPresets = [
  { label: "Free", min: 0, max: 0, exclusive: false },
  { label: "Under $15", min: 0, max: 15, exclusive: true },
  { label: "$15–$30", min: 15, max: 30, exclusive: false },
  { label: "$30–45", min: 30, max: 45, exclusive: false },
  { label: "$45+", min: 45, max: null, exclusive: false },
] as const;
const distanceLimits = [1, 3, 5, 10, null];
const distanceLabels = ["Within 1 mile", "Within 3 miles", "Within 5 miles", "Within 10 miles", "Anywhere"];
const dropDuration = 680;
const landedPause = 1500;
const steps = [
  { label: "Mood", title: "What’s your mood?", currency: "Mood coins", tip: "Choose any moods that fit.", icon: "smile" },
  { label: "Time", title: "How much time do you have?", currency: "Time coins", tip: "Make room for a quick break or a longer outing.", icon: "clock" },
  { label: "Budget", title: "What’s your budget?", currency: "Budget bills", tip: "Choose what you feel comfortable spending.", icon: "bill" },
  { label: "Distance", title: "How far from NJIT?", currency: "Distance tokens", tip: "Maximum one-way distance from the Newark campus.", icon: "pin" },
] as const;

type Stage = "dialogue" | "wizard" | "edit" | "loading" | "browse" | "dispensing" | "receipt";
const initial: Preferences = { moods: [], moodNote: "" };
const sorts = ["Best matches", "Price", "Distance"] as const;
type Sort = typeof sorts[number];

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
    explanation: card.explanation, energy: card.energy_level, tags: card.tags, motivation: card.motivation_requirement,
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
    minutes: prefs.time ?? null,
    budget: prefs.budget ?? null,
    min_minutes: prefs.timePreset?.min,
    min_budget: prefs.budgetPreset?.min,
    budget_exclusive: prefs.budgetPreset?.exclusive,
    max_distance_miles: prefs.distance ?? null,
    rank_by_cosine: true,
  };
}

function dialoguePayload(prefs: Preferences, sessionId: string, context: string[] = []) {
  return {
    message: prefs.moodNote.trim() || prefs.moods.join(", ") || "Suggest an activity.",
    session_id: sessionId, context,
    preferences: {
      moods: prefs.moods.length ? prefs.moods : undefined,
      available_time: prefs.time, budget: prefs.budget, max_distance: prefs.distance,
      min_time: prefs.timePreset?.min, min_budget: prefs.budgetPreset?.min,
      exclusive_budget: prefs.budgetPreset?.exclusive,
    },
  };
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
  send: <path d="M12 19V5m-6 6 6-6 6 6" />,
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

function Robot({ state = "ready" }: { state?: "ready" | "thinking" }) {
  return <span className="dialogue-robot" data-state={state} aria-hidden="true">
    <img src={robotImage} alt="" draggable={false} />
  </span>;
}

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

function TimeOptions({ preferences, onSelect, onAny }: {
  preferences: Preferences; onSelect: (preset: TimePreset) => void; onAny?: () => void;
}) {
  return <div className="options dialogue-presets" role="group" aria-label="Time presets">
    {timePresets.map(preset => <button key={preset.label} type="button"
      aria-pressed={preferences.timePreset === preset} onClick={() => onSelect(preset)}>{preset.label}</button>)}
    {onAny && <button type="button" className="dialogue-any-option" onClick={onAny}>Any time</button>}
  </div>;
}

function BudgetControl({ preferences, onChange, onRelease, direct = false }: {
  preferences: Preferences;
  onChange: (budget: number | null, preset?: BudgetPreset) => void;
  onRelease?: (budget: number) => void;
  direct?: boolean;
}) {
  const { budget, budgetPreset } = preferences;
  const [sliderValue, setSliderValue] = useState<number>();
  const value = (onRelease ? sliderValue : undefined) ?? Math.min(100, budget ?? budgetPreset?.min ?? 0);
  const label = sliderValue !== undefined && onRelease ? `$${sliderValue}` : direct ? ""
    : budgetPreset?.label ?? (budget == null ? "Any budget" : `Up to $${budget}`);
  return <div className="dialogue-budget">
    <div className="dialogue-limit">
      {!direct && <label htmlFor="dialogue-budget">Budget</label>}
      <output htmlFor="dialogue-budget">{label}</output>
      <input id="dialogue-budget" type="range" min={0} max={100} value={value}
        aria-label={direct ? "Budget" : undefined} aria-valuetext={`$${value}`}
        onChange={event => {
          const amount = Number(event.target.value);
          if (onRelease) setSliderValue(amount);
          else onChange(amount);
        }}
        onPointerDown={event => {
          if (onRelease && event.isPrimary && event.button === 0) event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerUp={event => {
          if (event.isPrimary && event.button === 0) onRelease?.(Number(event.currentTarget.value));
        }}
        onKeyDown={event => {
          if (onRelease && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            onRelease(Number(event.currentTarget.value));
          }
        }} />
      <div className="dialogue-budget-ends"><span>$0</span><span>$100</span></div>
    </div>
    <div className="options dialogue-presets" role="group" aria-label="Budget presets">
      {budgetPresets.map(preset => <button key={preset.label} type="button"
        aria-pressed={budgetPreset === preset || (preset.max === 0 && budget === 0 && !budgetPreset)}
        onClick={() => { setSliderValue(undefined); onChange(preset.max, preset); }}>{preset.label}</button>)}
      <button type="button" className="dialogue-any-option"
        onClick={() => { setSliderValue(undefined); onChange(null); }}>Any budget</button>
    </div>
  </div>;
}

function filterKey(preferences: Preferences) {
  return JSON.stringify([
    [...new Set(preferences.moods)].sort(),
    preferences.time ?? null, preferences.timePreset?.min ?? 0,
    preferences.budget ?? null, preferences.budgetPreset?.min ?? 0,
    preferences.budget != null && Boolean(preferences.budgetPreset?.exclusive),
    preferences.distance ?? null,
  ]);
}

function PreferenceSidebar({ preferences, onChange, onApply, dirty, pending }: {
  preferences: Preferences; onChange: (preferences: Preferences) => void;
  onApply: () => void; dirty: boolean; pending: boolean;
}) {
  const timeIndex = preferences.timePreset ? timePresets.indexOf(preferences.timePreset) : -1;
  const budgetIndex = preferences.budgetPreset ? budgetPresets.indexOf(preferences.budgetPreset) : -1;
  const timeValue = timeIndex >= 0 ? String(timeIndex) : preferences.time == null ? "any" : "custom";
  const budgetValue = budgetIndex >= 0 ? String(budgetIndex)
    : preferences.budget == null ? "any" : preferences.budget === 0 ? "0" : "custom";
  const distanceIndex = distanceLimits.indexOf(preferences.distance ?? null);
  return <aside className="preferences-sidebar" aria-label="Search preferences">
    <fieldset className="sidebar-controls" disabled={pending}>
      <fieldset>
        <legend>Mood</legend>
        <div className="sidebar-moods">
          {moodOptions.map(([label]) => {
            const pressed = preferences.moods.includes(label);
            return <button key={label} type="button" aria-pressed={pressed}
              onClick={() => onChange({ ...preferences, moods: pressed
                ? preferences.moods.filter(mood => mood !== label) : [...preferences.moods, label] })}>{label}</button>;
          })}
        </div>
      </fieldset>
      <label>Time
        <select value={timeValue} onChange={event => {
          const preset = event.target.value === "any" ? undefined : timePresets[Number(event.target.value)];
          onChange({ ...preferences, time: preset?.max ?? null, timePreset: preset });
        }}>
          <option value="any">Any time</option>
          {timeValue === "custom" && <option value="custom">Up to {formatTime(preferences.time!)}</option>}
          {timePresets.map((preset, index) => <option value={index} key={preset.label}>{preset.label}</option>)}
        </select>
      </label>
      <label>Budget
        <select value={budgetValue} onChange={event => {
          const preset = event.target.value === "any" ? undefined : budgetPresets[Number(event.target.value)];
          onChange({ ...preferences, budget: preset?.max ?? null, budgetPreset: preset });
        }}>
          <option value="any">Any budget</option>
          {budgetValue === "custom" && <option value="custom">Up to {receiptPrice.format(preferences.budget!)}</option>}
          {budgetPresets.map((preset, index) => <option value={index} key={preset.label}>{preset.label}</option>)}
        </select>
      </label>
      <label>Distance <span className="sidebar-distance-note">from NJIT</span>
        <select value={distanceIndex >= 0 ? String(distanceIndex) : "custom"} onChange={event => {
          onChange({ ...preferences, distance: distanceLimits[Number(event.target.value)] });
        }}>
          {distanceIndex < 0 && <option value="custom">Within {preferences.distance} miles</option>}
          {distanceLabels.map((label, index) => <option value={index} key={label}>{label}</option>)}
        </select>
      </label>
    </fieldset>
    <button type="button" className="primary-button apply-preferences"
      disabled={!dirty || pending} onClick={onApply}>Apply filters</button>
  </aside>;
}

export default function App() {
  const [stage, setStage] = useState<Stage>("dialogue");
  const [reply, setReply] = useState("");
  const [editorReply, setEditorReply] = useState("");
  const [transcript, setTranscript] = useState<DialogueEntry[]>([]);
  const [editorPending, setEditorPending] = useState(false);
  const [editorOutgoing, setEditorOutgoing] = useState("");
  const editorRequest = useRef<AbortController | null>(null);
  const transcriptView = useRef<HTMLDivElement | null>(null);
  const conversation = useRef<string[]>([]);
  const [followUp, setFollowUp] = useState("");
  const [rankedSession, setRankedSession] = useState(false);
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const [votes, setVotes] = useState<Record<string, Feedback>>({});
  const [feedbackStatus, setFeedbackStatus] = useState<{ key: string; state: "saving" | "saved" | "error"; message?: string } | null>(null);
  const sendButton = useRef<HTMLButtonElement>(null);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<Preferences>(initial);
  const [preferences, setPreferences] = useState<Preferences>(initial);
  const [sort, setSort] = useState<Sort>("Best matches");
  const [browseToken, setBrowseToken] = useState("");
  const [notices, setNotices] = useState<string[]>([]);
  const [emptyMessage, setEmptyMessage] = useState("No matching snacks.");
  const [activities, setActivities] = useState<Activity[]>([]);
  const [seen, setSeen] = useState<Record<string, Activity>>({});
  const [error, setError] = useState("");
  const [processing, setProcessing] = useState({ choice: "", continuousPan: false, useDialogue: false });
  const [failedSearch, setFailedSearch] = useState<{ preferences: Preferences; surprise: boolean; choice: string; continuousPan: boolean; useDialogue: boolean } | null>(null);
  const [wizardFading, setWizardFading] = useState(false);
  const wizardTimer = useRef<number | undefined>(undefined);
  const searchInProgress = useRef(false);
  useEffect(() => () => window.clearTimeout(wizardTimer.current), []);
  useEffect(() => () => editorRequest.current?.abort(), []);
  const [hovered, setHovered] = useState<string | null>(null);
  const [detail, setDetail] = useState<Activity | null>(null);
  const [purchase, setPurchase] = useState<Purchase | null>(null);
  const [showReceipt, setShowReceipt] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [drawer, setDrawer] = useState<"menu" | "saved" | "history" | null>(null);
  const [dropping, setDropping] = useState<{ x: number; y: number; endX: number; endY: number; width: number; height: number } | null>(null);
  const screenTitle = useRef<HTMLHeadingElement | HTMLButtonElement>(null);
  const touchButton = useRef<HTMLButtonElement>(null);
  const cabinet = useRef<HTMLDivElement>(null);
  const cabinetTarget = useRef<HTMLSpanElement>(null);
  const screenFrame = useRef<HTMLDivElement>(null);
  const companionTimer = useRef<number | undefined>(undefined);
  const [companion, setCompanion] = useState<{ phase: "inside" | "outside" | "returning"; x: number; y: number; message: string; picks: Activity[] } | null>(null);
  const collection = useRef<HTMLButtonElement>(null);
  const focusDestination = useRef(false);
  const dispenseLock = useRef(false);
  const chosen = purchase?.activity;
  const packLanded = Boolean(chosen) && (stage === "receipt" || (stage === "dispensing" && !dropping));
  const closeup = stage === "dialogue" || stage === "wizard" || stage === "edit";
  const stocked = stage === "browse" || stage === "dispensing" || stage === "receipt";
  const busy = stage === "loading" || stage === "dispensing";
  useEffect(() => () => window.clearTimeout(companionTimer.current), []);

  const showCompanion = (message: string | undefined, picks: Activity[]) => {
    window.clearTimeout(companionTimer.current);
    const screen = screenFrame.current?.getBoundingClientRect();
    const x = screen ? screen.left + screen.width / 2 - 36 : window.innerWidth * .7;
    const y = screen ? screen.top + screen.height / 3 - 36 : window.innerHeight * .3;
    setCompanion({ phase: "inside", x, y, message: message ?? "", picks: picks.slice(0, 2) });
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const machineLeft = cabinetTarget.current?.getBoundingClientRect().left ?? window.innerWidth * .3;
      const destinationX = Math.max(12, machineLeft - 20 - 180);
      const destinationY = Math.max(12, window.innerHeight - 390);
      setCompanion(current => current && { ...current, phase: "outside", x: destinationX, y: destinationY });
    }));
  };

  useEffect(() => {
    if (closeup || companion?.phase !== "outside") return;
    const reposition = () => {
      const machineLeft = cabinetTarget.current?.getBoundingClientRect().left ?? window.innerWidth * .3;
      setCompanion(current => current?.phase === "outside" ? {
        ...current, x: Math.max(12, machineLeft - 20 - 180),
        y: Math.max(12, window.innerHeight - 390),
      } : current);
    };
    window.addEventListener("resize", reposition);
    return () => window.removeEventListener("resize", reposition);
  }, [closeup, companion?.phase]);

  useEffect(() => {
    if (!focusDestination.current) return;
    if (closeup) {
      screenTitle.current?.focus({ preventScroll: true });
      focusDestination.current = false;
    } else if (stage === "browse") {
      touchButton.current?.focus({ preventScroll: true });
      focusDestination.current = false;
    }
  }, [stage, step, closeup, draft.moodNote, draft.time, draft.budget]);

  useEffect(() => {
    if (stage === "edit" && transcriptView.current) {
      transcriptView.current.scrollTop = transcriptView.current.scrollHeight;
    }
  }, [stage, transcript, editorPending]);

  const ranked = useMemo(() => {
    if (sort === "Price") return [...activities].sort((a, b) => a.price - b.price);
    if (sort === "Distance") {
      return [...activities].sort((a, b) => (a.miles ?? Number.MAX_VALUE) - (b.miles ?? Number.MAX_VALUE));
    }
    return activities;
  }, [activities, sort]);
  const inspected = ranked.find(activity => activity.id === hovered) ?? ranked[0];
  const drawerActivities = (drawer === "saved" ? saved : drawer === "history" ? history : [])
    .flatMap(id => seen[id] ? [seen[id]] : []);
  const currency = closeup ? draft : preferences;
  const filtersChanged = filterKey(draft) !== filterKey(preferences);

  const goToStep = (index: number) => {
    window.clearTimeout(wizardTimer.current);
    wizardTimer.current = undefined;
    setWizardFading(false);
    setError("");
    setFailedSearch(null);
    focusDestination.current = true;
    setStep(index);
  };

  const startOver = () => {
    editorRequest.current?.abort();
    setEditorPending(false);
    setEditorReply("");
    setEditorOutgoing("");
    setTranscript([]);
    window.clearTimeout(companionTimer.current);
    setCompanion(null);
    focusDestination.current = true;
    setDraft(initial);
    setSort("Best matches");
    setReply("");
    conversation.current = [];
    setFollowUp("");
    setRankedSession(false);
    setSessionId(crypto.randomUUID());
    setVotes({});
    setFeedbackStatus(null);
    setError("");
    goToStep(0);
    setPurchase(null);
    setDropping(null);
    setShowReceipt(false);
    setDetail(null);
    setDrawer(null);
    setStage("dialogue");
  };

  const edit = () => {
    if (companion?.phase === "outside") {
      setCompanion(current => current && { ...current, phase: "returning",
        x: window.innerWidth * (window.innerWidth <= 470 ? .503 : window.innerWidth <= 790 ? .505 : .532) - 36,
        y: window.innerHeight * (window.innerWidth <= 470 ? .343 : .352) - 36 });
      window.clearTimeout(companionTimer.current);
      focusDestination.current = true;
      setDraft(preferences);
      setError("");
      setStage("edit");
      companionTimer.current = window.setTimeout(() => {
        setCompanion(current => current && { ...current, phase: "inside" });
      }, window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 820);
      return;
    }
    focusDestination.current = true;
    setDraft(preferences);
    setError("");
    setStage("edit");
  };

  const finishEditing = () => {
    editorRequest.current?.abort();
    setEditorPending(false);
    setEditorOutgoing("");
    setDraft(preferences);
    setError("");
    focusDestination.current = true;
    if (companion) showCompanion(companion.message, companion.picks);
    setStage("browse");
  };

  const storeResults = (result: BrowseResult, submitted: Preferences, useDialogue: boolean) => {
    const picks = result.retrieved.map(toActivity);
    setActivities(picks);
    setNotices(result.preference_notices ?? []);
    setEmptyMessage(result.empty_message ?? "No matching snacks.");
    setBrowseToken(result.browse_token);
    setRankedSession(useDialogue);
    setSeen(current => ({ ...current, ...Object.fromEntries(picks.map(pick => [pick.id, pick])) }));
    const requirements = result.requirements;
    const applied = requirements ? {
      ...submitted,
      time: requirements.available_time,
      budget: requirements.budget,
      moods: requirements.moods ?? submitted.moods,
      distance: requirements.max_distance === undefined ? submitted.distance : requirements.max_distance,
    } : submitted;
    setPreferences(applied);
    setDraft(applied);
    setPurchase(null);
    setHovered(null);
    return picks;
  };

  const refreshEditor = async (submitted: Preferences, userMessage?: string) => {
    editorRequest.current?.abort();
    const controller = new AbortController();
    editorRequest.current = controller;
    setDraft(submitted);
    setError("");
    setEditorPending(true);
    setEditorOutgoing(userMessage ?? "");
    if (userMessage) {
      setEditorReply("");
      setTranscript(current => [...current, { role: "user", text: userMessage }]);
    }
    try {
      const result = await request<BrowseResult | { follow_up: string }>(
        "/dialogue", { ...dialoguePayload(submitted, sessionId),
          message: userMessage ?? (submitted.moodNote.trim() || submitted.moods.join(", ") || "Suggest an activity."),
          context: transcript.filter(entry => entry.role === "user").map(entry => entry.text).slice(-3) }, controller.signal,
      );
      if (controller.signal.aborted) return;
      if ("follow_up" in result) {
        setTranscript(current => [...current, { role: "robot", text: result.follow_up }]);
        return;
      }
      const picks = storeResults(result, submitted, true);
      const recommended = (result.activities ?? picks.slice(0, 2).map(pick => pick.id))
        .map(id => picks.find(pick => pick.id === id)).filter((pick): pick is Activity => Boolean(pick));
      showCompanion(result.response ?? companion?.message, picks.slice(0, 2));
      setTranscript(current => [...current, { role: "robot", picks: recommended,
        text: result.response ?? (picks.length ? undefined : result.empty_message ?? "No activities fit your preferences.") }]);
      setSort(sorts[0]);
      focusDestination.current = true;
      setStage("browse");
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : "Unable to refresh your picks. Try again.");
        if (userMessage) setEditorReply(current => current || userMessage);
      }
    } finally {
      if (editorRequest.current === controller) {
        editorRequest.current = null;
        setEditorPending(false);
        setEditorOutgoing("");
      }
    }
  };

  const submitEditorReply = () => {
    const text = editorReply.trim();
    if (!text) return;
    if (editorPending && editorOutgoing === text) return;
    const limits = readLimits(text);
    const moods = readMoods(text);
    void refreshEditor({
      ...draft, ...limits,
      moodNote: isPreferenceFollowUp(text) && draft.moodNote ? draft.moodNote : text,
      moods: moods.length ? moods : draft.moods,
      timePreset: limits.time !== undefined ? undefined : draft.timePreset,
      budgetPreset: limits.budget !== undefined ? undefined : draft.budgetPreset,
    }, text);
  };

  const activate = async (submitted = draft, surprise = false, choice = "", continuousPan = false, useDialogue = false) => {
    if (searchInProgress.current) return;
    searchInProgress.current = true;
    const returnStage = stage === "edit" || stage === "dialogue" ? stage : "wizard";
    setError("");
    setFailedSearch(null);
    setProcessing({ choice, continuousPan, useDialogue });
    setStage("loading");
    try {
      const message = submitted.moodNote.trim() || submitted.moods.join(", ") || "Suggest an activity.";
      const response = useDialogue
        ? request<BrowseResult | { follow_up: string }>("/dialogue", dialoguePayload(submitted, sessionId,
          isPreferenceFollowUp(message) ? conversation.current.filter(text => text !== message).slice(-1) : []))
        : request<BrowseResult>("/browse", { ...query(submitted), surprise });
      const minimumPan = continuousPan || window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 700;
      const [result] = await Promise.all([
        response,
        minimumPan ? new Promise<void>(resolve => window.setTimeout(resolve, minimumPan)) : undefined,
      ]);
      if ("follow_up" in result) {
        setTranscript(current => [...current, { role: "user", text: message }, { role: "robot", text: result.follow_up }]);
        setFollowUp(result.follow_up);
        setReply("");
        focusDestination.current = true;
        setStage("dialogue");
        return;
      }
      const picks = storeResults(result, submitted, useDialogue);
      if (surprise || useDialogue) setSort(sorts[0]);
      if (useDialogue && submitted.moodNote.trim()) {
        conversation.current = [...conversation.current.filter(text => text !== message), message].slice(-3);
      }
      const recommended = (result.activities ?? picks.slice(0, 2).map(pick => pick.id))
        .map(id => picks.find(pick => pick.id === id)).filter((pick): pick is Activity => Boolean(pick));
      const robotEntry: DialogueEntry = { role: "robot", picks: recommended,
        text: result.response ?? (picks.length ? undefined : result.empty_message ?? "No activities fit your preferences.") };
      showCompanion(useDialogue ? robotEntry.text ?? companion?.message : companion?.message, picks.slice(0, 2));
      if (useDialogue) setTranscript(current => [...current, { role: "user", text: message }, robotEntry]);
      else setTranscript([robotEntry]);
      setReply("");
      setFollowUp("");
      focusDestination.current = true;
      setStage("browse");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to stock the machine.");
      focusDestination.current = true;
      setFailedSearch({ preferences: submitted, surprise, choice, continuousPan, useDialogue });
      setStage(returnStage);
    } finally {
      searchInProgress.current = false;
    }
  };

  const submitReply = () => {
    const text = reply.trim();
    if (text) void activate({ ...initial, ...readLimits(text), moodNote: text, moods: readMoods(text) }, false, "", false, true);
  };

  const submitFeedback = async (activityId: string, feedback: Feedback) => {
    const key = `${sessionId}:${activityId}`;
    setFeedbackStatus({ key, state: "saving" });
    try {
      await request<{ saved: boolean }>("/recommendation-feedback", {
        session_id: sessionId, activity_id: activityId, browse_token: browseToken, feedback,
      });
      setVotes(current => ({ ...current, [key]: feedback }));
      setFeedbackStatus(current => current?.key === key ? { key, state: "saved" } : current);
    } catch (failure) {
      const message = failure instanceof Error ? failure.message : "Couldn't save feedback.";
      setFeedbackStatus(current => current?.key === key ? { key, state: "error", message } : current);
    }
  };

  const skipToQuickPicks = () => {
    const captured = { ...draft, ...readLimits(reply) };
    setDraft({ ...captured, moodNote: [draft.moodNote, reply.trim()].filter(Boolean).join(". ").slice(0, 500),
      time: captured.time === undefined ? 45 : captured.time, budget: captured.budget === undefined ? 0 : captured.budget });
    setReply("");
    setError("");
    goToStep(0);
    setStage("wizard");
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

  const advanceWizard = (updated: Preferences, fade = false) => {
    if (wizardTimer.current !== undefined) return;
    setDraft(updated);
    if (!fade || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      goToStep(step + 1);
      return;
    }
    setWizardFading(true);
    wizardTimer.current = window.setTimeout(() => goToStep(step + 1), 350);
  };

  function preferenceControl(index: number) {
    const distanceIndex = distanceLimits.indexOf(draft.distance ?? null);
    const distanceLabel = distanceLabels[distanceIndex] ?? `Within ${draft.distance} miles`;
    const selectDistance = (selected: number) => {
      const updated = { ...draft, distance: distanceLimits[selected] };
      setDraft(updated);
      void activate(updated, false, distanceLabels[selected], true);
    };
    if (index === 3) return <div className="distance-control">
      <output htmlFor="distance">{distanceLabel}</output>
      <input id="distance" type="range" min={0} max={4} step={1} value={distanceIndex < 0 ? 4 : distanceIndex}
        aria-label="Distance from NJIT" aria-valuetext={distanceLabel}
        style={{ "--progress": `${(distanceIndex < 0 ? 4 : distanceIndex) * 25}%` } as CSSProperties}
        onChange={event => setDraft({ ...draft, distance: distanceLimits[Number(event.target.value)] })}
        onPointerDown={event => {
          if (event.isPrimary && event.button === 0) event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerUp={event => {
          if (event.isPrimary && event.button === 0) selectDistance(Number(event.currentTarget.value));
        }}
        onKeyDown={event => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            selectDistance(Number(event.currentTarget.value));
          }
        }} />
      <div className="distance-labels">
        {distanceLabels.map((label, i) => <button key={label} aria-pressed={distanceLimits[i] === (draft.distance ?? null)}
          onClick={() => selectDistance(i)}>{label}</button>)}
      </div>
    </div>;
    if (index === 0) return <div className="mood-control">
      <div className="mood-choices">
        <span className="mood-choices-label">Pick a mood</span>
        <div className="options mood-options" role="group" aria-label="Mood choices">
          {moodOptions.map(([label, icon]) => {
            const selected = draft.moods.includes(label);
            return <button key={label} aria-pressed={selected}
              onClick={() => advanceWizard({ ...draft, moods: [label] })}>
              <Icon name={icon} /><span>{label}</span>
            </button>;
          })}
        </div>
        <button className="text-button" onClick={() => advanceWizard({ ...draft, moods: [] })}>Skip</button>
      </div>
    </div>;
    if (index === 1) {
      const selectTime = (timePreset?: TimePreset) => {
        const updated = { ...draft, time: timePreset?.max ?? null, timePreset };
        advanceWizard(updated);
      };
      return <TimeOptions preferences={draft} onSelect={selectTime} onAny={() => selectTime()} />;
    }
    return <BudgetControl preferences={draft} onChange={(budget, budgetPreset) => {
      const updated = { ...draft, budget, budgetPreset };
      advanceWizard(updated);
    }} onRelease={budget => advanceWizard({ ...draft, budget, budgetPreset: undefined }, true)} />;
  }

  const receiptBackdrop = (stage === "dispensing" && packLanded) || showReceipt;
  const feedbackKey = detail ? `${sessionId}:${detail.id}` : "";
  const currentFeedback = feedbackStatus?.key === feedbackKey ? feedbackStatus : null;
  const canGiveFeedback = detail?.explanation && rankedSession && activities.some(item => item.id === detail.id);

  return <main className={`app${receiptBackdrop ? " has-receipt-backdrop" : ""}`}>
    <section className="station" aria-label="Dopamenu activity vending machine">
        <div className={`viewport ${closeup ? "is-close" : ""} ${stage === "loading" ? (processing.continuousPan ? "is-stocking is-panning-out" : "is-stocking") : ""} ${stage === "dispensing" || (stage === "receipt" && showReceipt) ? "is-vending" : ""}`}>
          <div className="viewport-grid" />
          <span className="cabinet-target" ref={cabinetTarget} aria-hidden="true" />
          {!closeup && <div className="filters" role="group" aria-label="Shelf filters and machine controls">
            <fieldset className="sort-control" disabled={busy}>
              <legend className="micro">Sort by</legend>
              {sorts.map(item => <label key={item}>
                <input type="radio" name="shelf-sort" checked={sort === item}
                  onChange={() => { setSort(item); setHovered(null); }} />
                <span>{item}</span>
              </label>)}
            </fieldset>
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
              {stage === "loading" && <div className="glass-message micro" role="status">Processing order…</div>}
            </div>

            <div className="screen-frame" ref={screenFrame}>
              <div className="frame-detail"><span /><span /></div>
              {closeup ? <div className={`touchscreen ${stage === "edit" ? "editing" : "questionnaire"}`}>
                <div className="os-bar micro">
                  <span><Icon name="machine" /> DOPAMENU OS</span>
                  <span><i /> SYSTEM ONLINE <button className="machine-menu" aria-label="Machine menu" aria-haspopup="dialog"
                    onClick={() => setDrawer("menu")}><Icon name="more" /></button></span>
                </div>
                {error && <div className="machine-error" role="alert">
                  <p>{error}</p>
                  {failedSearch && <button className="text-button" onClick={() =>
                    void activate(failedSearch.preferences, failedSearch.surprise, failedSearch.choice, failedSearch.continuousPan, failedSearch.useDialogue)}>Try again</button>}
                </div>}
                {stage === "dialogue" ? <>
                  <div className="wizard-content mood-step dialogue-content">
                    <div className="question robot-greeting">
                      <Robot />
                      <h2 ref={screenTitle} tabIndex={-1}>{followUp || "Hey, how are you feeling today?"}</h2>
                    </div>
                    <form className="dialogue-composer" onSubmit={event => { event.preventDefault(); submitReply(); }}>
                      <div className="mood-note">
                        <textarea aria-label="Your reply" rows={2} maxLength={500} value={reply} onChange={event => setReply(event.target.value)}
                          onKeyDown={event => {
                            if (event.nativeEvent.isComposing) return;
                            if (event.key === "Tab" && !event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey && !reply.trim()) {
                              event.preventDefault();
                              setReply(event.currentTarget.placeholder);
                              requestAnimationFrame(() => sendButton.current?.focus());
                            }
                            if (event.key === "Enter" && !event.shiftKey) {
                              event.preventDefault();
                              submitReply();
                            }
                          }}
                          placeholder="I'm restless and bored and I have 20 mins..." />
                      </div>
                      <button className="primary-button dialogue-send" aria-label="Send" ref={sendButton} disabled={!reply.trim()}>
                        <Icon name="send" />
                      </button>
                    </form>
                    <button className="primary-button dialogue-surprise" onClick={() => void activate(initial, true, "", true)}>Surprise me</button>
                  </div>
                  <div className="screen-actions dialogue-footer">
                    <button className="secondary-button dialogue-skip" onClick={skipToQuickPicks}>
                      Skip to quick picks <Icon name="arrow" />
                    </button>
                  </div>
                </> : stage === "wizard" ? <>
                  <div className={`wizard-content${step === 0 ? " mood-step" : ""}${wizardFading ? " wizard-fading" : ""}`} key={step} inert={wizardFading}>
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
                    <button className="text-button" onClick={() => step > 0 ? goToStep(step - 1) : startOver()}>
                      <Icon name="back" /> Back
                    </button>
                  </div>
                </> : <div className="preferences-editor">
                  <section className="preferences-dialogue" aria-label="Preferences conversation">
                    <header className="preferences-heading">
                      <button type="button" className="text-button" ref={screenTitle} onClick={finishEditing}>← Back to Shelf</button>
                    </header>
                    <div className="preferences-transcript" ref={transcriptView} role="log" aria-label="Conversation">
                      {transcript.map((entry, index) => entry.role === "user"
                        ? <div key={index} className="preference-turn user-turn"><p>{entry.text}</p></div>
                        : <div key={index} className="preference-turn robot-turn">
                          <Robot />
                          <div className="robot-message">
                            {entry.text && <p>{entry.text}</p>}
                            {!!entry.picks?.length && <ol>
                              {entry.picks.map(pick => <li key={pick.id}>
                                <strong>{pick.name}</strong>
                                <small>{formatTime(pick.time)} · {priceLabel(pick.price)}</small>
                                <p>{pick.explanation ?? pick.description}</p>
                              </li>)}
                            </ol>}
                          </div>
                        </div>)}
                      {editorPending && <div className="preference-turn robot-turn" role="status">
                        <Robot state="thinking" /><p>Updating your picks…</p>
                      </div>}
                    </div>
                    <form className="dialogue-composer preference-composer" onSubmit={event => {
                      event.preventDefault();
                      submitEditorReply();
                    }}>
                      <div className="mood-note">
                        <textarea aria-label="Add to the conversation" rows={2} maxLength={500}
                          placeholder="Tell me what you’d like to change…" value={editorReply}
                          onChange={event => setEditorReply(event.target.value)}
                          onKeyDown={event => {
                            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                              event.preventDefault();
                              submitEditorReply();
                            }
                          }} />
                      </div>
                      <button className="primary-button dialogue-send" aria-label="Send follow-up" disabled={!editorReply.trim() || (editorPending && editorReply.trim() === editorOutgoing)}><Icon name="send" /></button>
                    </form>
                  </section>
                  <PreferenceSidebar preferences={draft} onChange={setDraft} dirty={filtersChanged}
                    pending={editorPending} onApply={() => {
                      if (filtersChanged && !editorRequest.current) void refreshEditor(draft);
                    }} />
                </div>}
              </div> : <button className="touchscreen mini-screen" disabled={busy} ref={touchButton} onClick={edit} aria-label="Edit preferences on the touchscreen">
                <span className="mini-os micro"><i /> DOPAMENU OS</span>
                <span className="mini-content">
                  {stage === "loading" ? (
                    processing.useDialogue ? <Robot state="thinking" /> : <span className="mini-icon"><Icon name="machine" /></span>
                  ) : rankedSession ? (companion ? null : <Robot />) : <span className="mini-icon"><Icon name={inspected?.icon ?? "sliders"} /></span>}
                  <small className="micro" role="status">{stage === "dispensing" ? "PRINTING RECEIPT…" : stage === "loading" ? (processing.useDialogue ? "FINDING YOUR MATCHES" : "PROCESSING") : inspected ? "ON THE SHELF" : "YOUR PICKS"}</small>
                  <strong>{stage === "loading" ? "Processing order" : inspected?.name ?? "No exact matches."}</strong>
                  {stocked && notices.length > 0 && <span className="mini-location">{notices.join(" ")}</span>}
                  <span className="mini-description">{stage === "loading" ? (processing.choice || "Getting your picks ready…") : inspected?.explanation ?? inspected?.description ?? "Try widening your filters."}</span>
                  {stocked && inspected && <span className="mini-stats">{formatTime(inspected.time)} · {priceLabel(inspected.price)}{inspected.energy && ` · ${inspected.energy} energy`}</span>}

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

    {companion && (!closeup || companion.phase === "returning") && <div className={`shelf-companion is-${companion.phase}`} style={{ left: companion.x, top: companion.y }}>
      <Robot />
      {(companion.message || companion.picks.length > 0) && <div className="companion-bubble" role="status">
        {companion.message && <p>{companion.message}</p>}
        {!!companion.picks.length && <div className="companion-picks">
          {companion.picks.map(pick => <button key={pick.id} type="button" onClick={() => setDetail(pick)}>{pick.name}</button>)}
        </div>}
      </div>}
    </div>}

    {detail && <Dialog label={detail.name} onClose={() => setDetail(null)}>
      <div className="detail-visual"><Package activity={detail} /></div>
      <div className="detail-copy">
        <span className="micro">FROM THE SHELF / {detail.id}</span>
        <h2>{detail.name}</h2><p>{detail.description}</p>
        <ActivityStats activity={detail} />
        {detail.explanation && <div className="robot-explanation"><Robot />
          <p className="match-note"><strong>Why this fits</strong> · {detail.explanation}</p>
        </div>}
        {detail.energy && <p>Energy required: {detail.energy}</p>}
        {detail.motivation && <p>Motivation needed: {detail.motivation}</p>}
        {!!detail.tags?.length && <p>Tags: {detail.tags.map(tag => tag.replace(/_/g, " ")).join(", ")}</p>}
        {detail.matches.length > 0 && <p className="match-note">Matches {detail.matches.slice(0, 5).join(", ")}</p>}
        {detail.address && <p className="location"><Icon name="pin" /> {detail.address}</p>}
        {detail.sourceUrl && <p><a className="underline" href={detail.sourceUrl} target="_blank" rel="noreferrer">Visit venue website</a></p>}
        {error && <p role="alert" className="machine-error">{error}</p>}
        <div className="dialog-actions">
          <button className="secondary-button" onClick={() => toggleSaved(detail.id)} aria-pressed={saved.includes(detail.id)}><Icon name="bookmark" /> {saved.includes(detail.id) ? "Saved" : "Save"}</button>
          <button className="primary-button" onClick={() => dispense(detail)}>Dispense my pick <Icon name="down" /></button>
        </div>
        {canGiveFeedback && <fieldset className="recommendation-feedback" disabled={currentFeedback?.state === "saving"}>
          <legend>Is this a good fit?</legend>
          <button className="text-button" aria-pressed={votes[feedbackKey] === "helpful"} onClick={() => void submitFeedback(detail.id, "helpful")}>Yes, helpful</button>
          <button className="text-button" aria-pressed={votes[feedbackKey] === "not_for_me"} onClick={() => void submitFeedback(detail.id, "not_for_me")}>Not for me</button>
          {currentFeedback?.state === "saved" && <p role="status">Feedback saved.</p>}
          {currentFeedback?.state === "error" && <p role="alert">{currentFeedback.message}</p>}
        </fieldset>}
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
        <p className="menu-summary"><strong>Preferences</strong> {currency.moods.join(" + ") || (currency.moodNote.trim() ? "Mood note added" : "Any mood")} · {currency.timePreset?.label ?? (currency.time == null ? "Any time" : formatTime(currency.time))} · {currency.budgetPreset?.label ?? (currency.budget == null ? "Any budget" : currency.budget === 0 ? "Free" : `Up to $${currency.budget}`)} · {currency.distance == null ? "Anywhere" : `Within ${currency.distance} miles`}</p>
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
