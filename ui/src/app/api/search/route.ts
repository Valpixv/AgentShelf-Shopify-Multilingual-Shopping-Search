import { searchText } from "@/lib/results";

export async function POST(req: Request) {
  let text = "";
  try {
    const body = (await req.json()) as { text?: unknown };
    text = typeof body.text === "string" ? body.text.trim() : "";
  } catch {
    // fall through to validation
  }
  if (!text) return Response.json({ error: "body must be {\"text\": \"...\"}" }, { status: 400 });
  if (text.length > 500) return Response.json({ error: "query too long (max 500 chars)" }, { status: 400 });
  return Response.json(await searchText(text));
}
