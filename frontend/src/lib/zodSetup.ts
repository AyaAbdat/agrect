import { config } from "zod"

// The CSP forbids eval; without this zod tests for it and the browser logs a blocked attempt.
// Imported first in main.tsx so it runs before any schema is built.
config({ jitless: true })
