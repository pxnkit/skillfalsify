import type { Report } from "./types"

const endpoint = "/api/v1"

export async function getLatestReport(): Promise<Report | null> {
  const response = await fetch(`${endpoint}/reports/latest`)
  if (response.status === 404) {
    return null
  }
  if (!response.ok) {
    throw new Error(`Report request failed with status ${response.status}`)
  }
  return response.json() as Promise<Report>
}

export async function runDemo(seed = 17): Promise<Report> {
  const response = await fetch(`${endpoint}/demo/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ seed })
  })
  if (!response.ok) {
    throw new Error(`Demo run failed with status ${response.status}`)
  }
  return response.json() as Promise<Report>
}
