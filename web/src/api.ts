function formatValidationItem(item: unknown): string | null {
  if (typeof item !== "object" || item === null) return null;
  const record = item as { loc?: unknown; msg?: unknown };
  if (typeof record.msg !== "string" || !record.msg) return null;
  if (Array.isArray(record.loc)) {
    const path = record.loc
      .filter(
        (part, index) =>
          !(
            index === 0 &&
            (part === "body" || part === "query" || part === "path")
          ),
      )
      .map(String)
      .join(".");
    return path ? `${path}: ${record.msg}` : record.msg;
  }
  return record.msg;
}

function extractErrorDetail(detail: unknown): string | null {
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail)) {
    const parts = detail
      .map(formatValidationItem)
      .filter((part): part is string => part !== null);
    if (parts.length > 0) return parts.join("; ");
  }
  if (typeof detail === "object" && detail !== null) {
    const record = detail as { message?: unknown; code?: unknown };
    if (typeof record.message === "string" && record.message.trim()) {
      return record.message;
    }
    if (typeof record.code === "string" && record.code.trim()) {
      return record.code;
    }
    return JSON.stringify(detail);
  }
  return null;
}

export async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = response.statusText
      ? `HTTP ${response.status} ${response.statusText}`
      : `HTTP ${response.status}`;
    try {
      const body: unknown = await response.json();
      if (typeof body === "object" && body !== null && "detail" in body) {
        const parsed = extractErrorDetail(body.detail);
        if (parsed) message = parsed;
      }
    } catch {
      // Keep the HTTP status when the response has no JSON body.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}
