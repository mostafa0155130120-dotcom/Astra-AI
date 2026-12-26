import { NextRequest, NextResponse } from "next/server";

const API = process.env.ASTRA_API_URL || "http://localhost:8000";
const cookie = "astra_session";
const tokenRoutes = new Set([
  "auth/login",
  "auth/register",
  "auth/guest",
  "auth/upgrade",
  "auth/exchange",
]);

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path: segments } = await context.params;
  const path = segments.map(encodeURIComponent).join("/");
  const url = new URL("/" + path, API);
  const secure =
    request.nextUrl.protocol === "https:" ||
    request.headers.get("x-forwarded-proto") === "https";
  const options = {
    httpOnly: true,
    secure,
    sameSite: "lax" as const,
    path: "/",
  };
  if (
    request.method !== "GET" &&
    request.headers.get("x-astra-request") !== "1"
  )
    return NextResponse.json(
      { detail: "Missing request header" },
      { status: 403 },
    );
  if (
    request.headers.get("sec-fetch-site") === "cross-site" ||
    url.origin !== new URL(API).origin
  )
    return NextResponse.json({ detail: "Invalid origin" }, { status: 403 });
  url.search = request.nextUrl.search;
  const headers = new Headers();
  const session = request.cookies.get(cookie)?.value;
  if (session) headers.set("Authorization", "Bearer " + session);
  else if (request.headers.get("authorization"))
    headers.set("Authorization", request.headers.get("authorization")!);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  try {
    if (Number(request.headers.get("content-length") || 0) > 11 * 1024 * 1024)
      return NextResponse.json(
        { detail: "File exceeds 10 MB" },
        { status: 413 },
      );
    const body =
      request.method === "GET" ? undefined : await request.arrayBuffer();
    if (path === "auth/exchange" && body) {
      const expected = request.cookies.get("astra_state")?.value;
      if (
        !expected ||
        JSON.parse(new TextDecoder().decode(body)).state !== expected
      )
        return NextResponse.json(
          { detail: "Google sign-in could not be verified" },
          { status: 403 },
        );
    }
    const res = await fetch(url, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
    });
    const outHeaders = new Headers({
      "Content-Type": res.headers.get("content-type") || "application/json",
      "Cache-Control": "no-store",
    });
    if (res.headers.has("x-request-id"))
      outHeaders.set("X-Request-ID", res.headers.get("x-request-id")!);
    if (res.headers.has("retry-after"))
      outHeaders.set("Retry-After", res.headers.get("retry-after")!);
    if (res.ok && tokenRoutes.has(path)) {
      const { access_token } = await res.json();
      if (!access_token) throw Error();
      const out = NextResponse.json(
        { authenticated: true },
        { headers: outHeaders },
      );
      out.cookies.set(cookie, access_token, options);
      out.cookies.delete("astra_state");
      return out;
    }
    if (res.ok && path === "auth/google") {
      const data = await res.json();
      const out = NextResponse.json(data, { headers: outHeaders });
      out.cookies.set(
        "astra_state",
        new URL(data.authorization_url).searchParams.get("state")!,
        { ...options, maxAge: 600 },
      );
      return out;
    }
    const out = new NextResponse(res.body, {
      status: res.status,
      headers: outHeaders,
    });
    if (path === "auth/logout") out.cookies.delete(cookie);
    return out;
  } catch {
    return NextResponse.json(
      { detail: "Astra API is unavailable" },
      { status: 503 },
    );
  }
}
export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
