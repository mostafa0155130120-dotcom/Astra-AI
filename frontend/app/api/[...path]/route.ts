import { NextRequest, NextResponse } from "next/server";

const API = process.env.ASTRA_API_URL || "http://localhost:8000";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path: segments } = await context.params;
  const path = segments.map(encodeURIComponent).join("/");
  const url = new URL("/" + path, API);
  request.nextUrl.searchParams.forEach((value,key)=>url.searchParams.set(key,value));
  try {
    const contentType = request.headers.get("content-type") || "";
    const isMultipart = contentType.includes("multipart/form-data");
    const headers: HeadersInit = {
      ...(isMultipart ? {} : {"Content-Type": contentType || "application/json"}),
      ...(request.headers.get("authorization") ? {Authorization:request.headers.get("authorization")!} : {})
    };
    const body = ["GET","HEAD"].includes(request.method) ? undefined : isMultipart ? await request.formData() : await request.text();
    const response = await fetch(url,{method:request.method,headers,body:body as BodyInit | undefined,cache:"no-store"});
    return new NextResponse(response.body,{status:response.status,headers:{"Content-Type":response.headers.get("content-type") || "application/json","Cache-Control":"no-store",...(response.headers.get("x-agent-run-id") ? {"X-Agent-Run-ID":response.headers.get("x-agent-run-id")!} : {}),...(response.headers.get("x-agent-conversation-id") ? {"X-Agent-Conversation-ID":response.headers.get("x-agent-conversation-id")!} : {})}});
  } catch {
    return NextResponse.json({detail:"Astra API is unavailable"},{status:503});
  }
}
export const GET=proxy;
export const POST=proxy;
export const PATCH=proxy;
export const DELETE=proxy;

