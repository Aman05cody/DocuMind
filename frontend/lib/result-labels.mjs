/** @param {{status:string, sources:readonly unknown[], answer?:string|null}} result */
export function passageLabel(result) {
  if (!result.sources.length) return "No matching passages found.";
  if (result.status === "answered" && result.answer) return "Retrieved passages — citations in the answer identify supporting excerpts.";
  if (result.status === "insufficient_evidence") return "Retrieved excerpts only — insufficient evidence for an answer. These passages do not establish an answer.";
  return "Retrieved excerpts only — no AI-generated answer.";
}
