export type TimePreset = { label: string; min: number; max: number | null };
export type BudgetPreset = { label: string; min: number; max: number | null; exclusive: boolean };

export type Preferences = {
  moods: string[];
  moodNote: string;
  time?: number | null;
  budget?: number | null;
  distance?: number | null;
  timePreset?: TimePreset;
  budgetPreset?: BudgetPreset;
};

export type Card = {
  id: string;
  title: string;
  passage: string;
  minutes: number;
  cost: number;
  venue_name?: string;
  address?: string;
  source_url?: string;
  distance_miles?: number;
  traits?: string[];
  moods?: string[];
  matched_keywords?: string[];
  matched_presets?: string[];
  matched_signals?: string[];
  explanation?: string;
  energy_level?: string;
  tags?: string[];
  motivation_requirement?: string | null;
};

export type Activity = {
  id: string;
  name: string;
  wrapperName: string;
  description: string;
  time: number;
  price: number;
  icon: string;
  style: string;
  venue?: string;
  address?: string;
  sourceUrl?: string;
  miles?: number;
  matches: string[];
  explanation?: string;
  energy?: string;
  tags?: string[];
  motivation?: string | null;
};

export type BrowseResult = {
  retrieved: Card[];
  response?: string | null;
  activities?: string[];
  browse_token: string;
  preference_notices?: string[];
  empty_message?: string | null;
  requirements?: {
    available_time: number | null;
    budget: number | null;
    moods?: string[];
    max_distance?: number | null;
  };
};

export type DialogueEntry =
  | { role: "user"; text: string }
  | { role: "robot"; text?: string; picks?: Activity[] };

export type Feedback = "helpful" | "not_for_me";

export type Receipt = {
  answer: string;
  citation: { id: string; url: string };
  evidence?: { passage: string; notes: { trait: string; text: string }[] };
};

export type Purchase = {
  activity: Activity;
  issuedAt: Date;
  token: string;
  status: "printing" | "ready" | "error" | "expired";
  receipt?: Receipt;
  error?: string;
};
