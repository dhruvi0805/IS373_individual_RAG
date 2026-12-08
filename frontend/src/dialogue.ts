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
  const distance = miles ? Number(miles[1]) : undefined;
  return {
    ...(time !== undefined && { time }),
    ...(budget !== undefined && (budget === null || Number.isFinite(budget)) && { budget }),
    ...(distance !== undefined && Number.isFinite(distance) && { distance }),
  };
}
