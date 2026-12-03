import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

const formatter = fileURLToPath(new URL("./web_receipt.py", import.meta.url));

function format(args, raw, signal) {
  return new Promise((resolve, reject) => {
    const child = execFile("python3", [formatter, ...args], {
      signal,
      maxBuffer: 2 * 1024 * 1024,
    }, (error, output) => {
      if (error) reject(error);
      else resolve(output.replace(/\n$/, ""));
    });
    child.stdin.on("error", reject);
    child.stdin.end(raw);
  });
}

export function apply(ctx) {
  const lastQuery = new WeakMap();
  ctx.on("tools/post-execute", async (call, result, next) => {
    const decision = await next();
    if (result.isError || decision.kind !== "accept" || "value" in decision || "content" in decision) {
      return decision;
    }
    if (call.name !== "web_search" && call.name !== "web_fetch") return decision;
    const rawText = result.content.filter(block => block.type === "text").map(block => block.text).join("\n");
    const options = [call.name];
    if (call.name === "web_search") {
      const query = call.arguments.queries.join(" ");
      if (call.agent) lastQuery.set(call.agent, query);
    } else {
      options.push("--query", lastQuery.get(call.agent) ?? "", "--url", call.arguments.url);
      if (result.value.truncated) options.push("--truncated");
    }
    const text = await format(options, rawText, call.signal);
    return { ...decision, content: [{ type: "text", text }] };
  });
}
