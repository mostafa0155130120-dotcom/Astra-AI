import { NextRequest, NextResponse } from "next/server";

const API = process.env.ASTRA_API_URL || "http://localhost:8000";

async function proxy(request: NextRequest, context: { params: { path: string[] } }) {
  const path = context.params.path.map(encodeURIComponent).join("/");
  const url = new URL("/" + path, API);
  request.nextUrl.searchParams.forEach((value,key)=>url.searchParams.set(key,value));
  try {
    const response = await fetch(url,{method:request.method,headers:{
      "Content-Type":request.headers.get("content-type") || "application/json",
      ...(request.headers.get("authorization") ? {Authorization:request.headers.get("authorization")!} : {})
    },body:["GET","HEAD"].includes(request.method)?undefined:await request.text(),cache:"no-store"});
    return new NextResponse(response.body,{status:response.status,headers:{"Content-Type":response.headers.get("content-type") || "application/json","Cache-Control":"no-store"}});
  } catch {
    return NextResponse.json({detail:"Astra API is unavailable"},{status:503});
  }
}
export const GET=proxy;
export const POST=proxy;
export const PATCH=proxy;
export const DELETE=proxy;
