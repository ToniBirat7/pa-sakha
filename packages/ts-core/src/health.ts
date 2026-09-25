// Hand-written until the OpenAPI-generated client lands (ADR 0005); keep in sync with pa_sakha_api.app.Health.
export type Health = {
  status: 'ok'
  environment: string
}

export async function fetchHealth(
  baseUrl: string,
  fetchImpl: typeof fetch = fetch,
): Promise<Health> {
  const response = await fetchImpl(new URL('/health', baseUrl))
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`)
  }
  return (await response.json()) as Health
}
