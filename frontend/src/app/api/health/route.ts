// Frontend healthcheck endpoint used by the Docker HEALTHCHECK in frontend/Dockerfile.
// Independent of the backend — only confirms the Next server is serving requests.
export function GET() {
  return Response.json({ status: "ok" });
}
