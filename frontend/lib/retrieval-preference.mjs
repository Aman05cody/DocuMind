export const RETRIEVAL_KEY = "documind-retrieval-mode";
export const RETRIEVAL_MODES = ["keyword", "dense", "hybrid"];
export function readRetrievalPreference(storage) {
  try {
    const value = storage.getItem(RETRIEVAL_KEY);
    return RETRIEVAL_MODES.includes(value) ? value : "keyword";
  } catch { return "keyword"; }
}
export function writeRetrievalPreference(storage, value) {
  if (RETRIEVAL_MODES.includes(value)) try { storage.setItem(RETRIEVAL_KEY, value); } catch {}
}
export function effectiveRetrieval(preferred, supported, neuralReady) {
  return neuralReady && supported?.includes(preferred) && RETRIEVAL_MODES.includes(preferred) ? preferred : "keyword";
}
