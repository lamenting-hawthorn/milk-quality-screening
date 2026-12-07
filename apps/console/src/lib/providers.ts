// Helpers for the report provider list.

/** Read the allowed providers from the server's 403 text: "(enabled: a, b)". */
export function enabledFromError(message: string): string[] | null {
  const m = message.match(/\(enabled:\s*([^)]*)\)/)
  return m ? m[1]!.split(',').map((s) => s.trim()).filter(Boolean) : null
}
