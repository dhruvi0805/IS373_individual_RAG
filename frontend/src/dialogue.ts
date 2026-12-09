type Limits = { time?: number | null; budget?: number | null; distance?: number | null };

export function readLimits(text: string, missing?: "time" | "budget"): Limits {
  const input = text.toLowerCase().replace(/’/g, "'");
  const hours = input.match(/\b(\d+(?:\.\d+)?|an?|half an?)\s*(?:hours?|hrs?|h)\b/);
  const minutes = input.match(/\b(\d+)\s*(?:minutes?|mins?|m)\b/);
  const dollars = input.match(/\$\s*(\d+(?:\.\d+)?)|\b(\d+(?:\.\d+)?)\s*(?:dollars?|bucks?|usd)\b/);
  const miles = input.match(/\b(?:within|under|up to|less than|at most)\s+(\d+(?:\.\d+)?)\s*(?:miles?|mi)\b/);
  const bare = /^\d+(?:\.\d+)?$/.test(input.trim()) ? Number(input) : undefined;
  const hourValue = hours ? (hours[1].startsWith("half") ? 0.5 : /^an?$/.test(hours[1]) ? 1 : Number(hours[1])) : 0;
  const duration = Math.floor(hourValue * 60 + Number(minutes?.[1] ?? 0));
  const time = /\b(?:any time|no time limit)\b/.test(input) ? null
    : duration > 0 && Number.isSafeInteger(duration) ? duration
    : missing === "time" && bare && Number.isSafeInteger(bare) ? bare : undefined;
  const budget = /\b(?:any budget|no budget limit)\b/.test(input) ? null
    : dollars ? Number(dollars[1] ?? dollars[2])
    : /\b(?:free|no money|spend nothing|zero dollars)\b/.test(input) ? 0
    : missing === "budget" ? bare : undefined;
  const distance = /\b(?:anywhere|any distance|no distance limit)\b/.test(input) ? null
    : miles ? Number(miles[1]) : undefined;
  return {
    ...(time !== undefined && { time }),
    ...(budget !== undefined && (budget === null || Number.isFinite(budget)) && { budget }),
    ...(distance !== undefined && (distance === null || Number.isFinite(distance)) && { distance }),
  };
}

const moodCues = {
  Creative: /\b(?:creative|artistic)\b/,
  Playful: /\b(?:playful|silly)\b/,
  Relaxed: /\b(?:relaxed|relaxing|calm|unwind)\b/,
  Active: /\b(?:active|restless|moving my body)\b/,
  Focused: /\b(?:focused|focus|concentrate)\b/,
  Social: /\b(?:social|socialize|with friends)\b/,
  Adventurous: /\b(?:adventurous|adventure)\b/,
  Curious: /\b(?:curious|curiosity)\b/,
};

export function readMoods(text: string) {
  return Object.entries(moodCues).flatMap(([mood, cue]) => {
    const match = cue.exec(text.toLowerCase());
    if (!match || /\b(?:not|no|never|avoid|don't)\b(?:\s+\w+){0,2}\s+$/.test(text.slice(0, match.index).toLowerCase())) return [];
    return [mood];
  });
}

export function isPreferenceFollowUp(text: string) {
  return /^(?:(?:actually[, ]+)?(?:i\s+(?:(?:now|only|just)\s+)?have|(?:my|the)\s+(?:budget|time|limit)\s+is)\s+(?:only\s+|just\s+)?(?:\$|\d|an?\s+hour|half\s+an?\s+hour)|(?:something|anything)\s+(?:cheaper|shorter|closer|similar)|what about|(?:any|no)\s+(?:time|budget|distance)|anywhere|make it)\b/i.test(text);
}
