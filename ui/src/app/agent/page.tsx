import type { Metadata } from "next";

import { AgentChat } from "./agent-chat";

export const metadata: Metadata = { title: "Agent" };

export default function AgentPage() {
  return <AgentChat />;
}
