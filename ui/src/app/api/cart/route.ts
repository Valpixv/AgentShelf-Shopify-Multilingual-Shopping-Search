import { moduleExists, parseJsonOutput, runPythonModule } from "@/lib/python";

/**
 * Add-to-cart for the /agent demo.
 *
 * This route can only ever lead to Shop MCP `create_cart`. It never calls create_checkout,
 * complete_checkout or any payment tool, and it never follows a checkout URL. By default it is a
 * stub that returns the create_cart arguments it *would* send. Set AGENTSHELF_ENABLE_CART=1 (and
 * provide `python -m shop.cart`) to create a real cart; the user still has to open the cart and
 * check out themselves.
 */
interface CartBody {
  product_id?: string;
  variant_id?: string | null;
  shop_domain?: string | null;
  title?: string;
  quantity?: number;
  size?: string | null;
}

export async function POST(req: Request) {
  let body: CartBody;
  try {
    body = (await req.json()) as CartBody;
  } catch {
    return Response.json({ error: "invalid JSON" }, { status: 400 });
  }
  const quantity = Math.max(1, Math.min(10, Math.floor(Number(body.quantity ?? 1)) || 1));
  const variant = typeof body.variant_id === "string" ? body.variant_id : null;
  const shop = typeof body.shop_domain === "string" ? body.shop_domain : null;
  if (!variant || !shop) {
    return Response.json(
      { status: "error", message: "This product has no variant id / seller domain, so a cart can't be built." },
      { status: 400 },
    );
  }

  const wouldCall = {
    tool: "create_cart",
    args: { shop, cart: { line_items: [{ item: { id: variant }, quantity }] } },
  };

  const enabled = process.env.AGENTSHELF_ENABLE_CART === "1";
  if (!enabled || !moduleExists("shop.cart")) {
    return Response.json({
      status: "demo",
      message: "demo: cart not created",
      detail: enabled
        ? "AGENTSHELF_ENABLE_CART=1 but `python -m shop.cart` does not exist yet."
        : "Cart creation is disabled in this demo (set AGENTSHELF_ENABLE_CART=1 to enable). Checkout is never called.",
      would_call: wouldCall,
      size: body.size ?? null,
    });
  }

  const args = ["--shop", shop, "--variant", variant, "--quantity", String(quantity)];
  const r = await runPythonModule("shop.cart", args, 45_000);
  if (!r.ok) {
    return Response.json({
      status: "error",
      message: "shop.cart failed; no cart was created.",
      detail: (r.stderr || r.error || "").split(/\r?\n/).filter(Boolean).slice(-3).join(" | "),
      would_call: wouldCall,
    });
  }
  return Response.json({
    status: "created",
    message: "Cart created at the merchant. Checkout was NOT started; open the cart to review it yourself.",
    cart: parseJsonOutput(r.stdout),
    would_call: wouldCall,
  });
}
