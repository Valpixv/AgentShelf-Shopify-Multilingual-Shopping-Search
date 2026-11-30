import { connection, type NextRequest } from "next/server";

import { getPrecomputed } from "@/lib/results";

export async function GET(req: NextRequest) {
  await connection();
  const id = req.nextUrl.searchParams.get("id");
  if (!id) return Response.json({ error: "missing ?id=" }, { status: 400 });
  const payload = await getPrecomputed(id);
  if (!payload) return Response.json({ error: `unknown query id ${id}` }, { status: 404 });
  return Response.json(payload);
}
