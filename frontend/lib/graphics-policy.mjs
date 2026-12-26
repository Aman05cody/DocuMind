// A small conservative resource policy; no private document or account data.
export function graphicsEligible({reducedMotion,saveData,cores,memory}) {
  return !reducedMotion && !saveData && (cores || 4) >= 4 && (memory ?? 4) >= 4;
}
