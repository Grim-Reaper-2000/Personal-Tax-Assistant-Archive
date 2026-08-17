async function readBackendJsonResponse(response) {
  const raw = await response.text();
  let data = {};
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch (_error) {
      const summary = raw.replace(/\s+/g, " ").trim().slice(0, 300) || response.statusText;
      throw new Error(`Backend returned HTTP ${response.status}: ${summary}`);
    }
  }

  if (!response.ok) {
    const detail = data.detail ?? data.error ?? data.message ?? response.statusText;
    const message = typeof detail === "string" ? detail : JSON.stringify(detail);
    throw new Error(`Backend returned HTTP ${response.status}: ${message}`);
  }
  return data;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { readBackendJsonResponse };
}
