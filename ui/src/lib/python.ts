import "server-only";

import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

import { rootDir } from "./data";

export interface PyResult {
  ok: boolean;
  stdout: string;
  stderr: string;
  error?: string;
  ms: number;
}

/** True if `python -m <module>` could plausibly run (module file or package exists under AGENTSHELF_ROOT). */
export function moduleExists(mod: string): boolean {
  const parts = mod.split(".");
  const base = path.join(rootDir(), ...parts);
  return existsSync(/*turbopackIgnore: true*/ `${base}.py`) || existsSync(/*turbopackIgnore: true*/ path.join(base, "__main__.py"));
}

/**
 * Run `python -m <module> ...args` in AGENTSHELF_ROOT. Arguments are passed as an argv array
 * (no shell), so user text cannot inject commands.
 */
export function runPythonModule(mod: string, args: string[], timeoutMs = 30_000): Promise<PyResult> {
  const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
  const t0 = Date.now();
  return new Promise((resolve) => {
    // turbopackIgnore: the Python project lives outside ui/ and must not be traced into the bundle
    execFile(
      /*turbopackIgnore: true*/ python,
      ["-m", mod, ...args],
      {
        cwd: rootDir(),
        timeout: timeoutMs,
        maxBuffer: 16 * 1024 * 1024,
        windowsHide: true,
        env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUTF8: "1" },
      },
      (err, stdout, stderr) => {
        resolve({
          ok: !err,
          stdout: String(stdout ?? ""),
          stderr: String(stderr ?? ""),
          error: err ? err.message : undefined,
          ms: Date.now() - t0,
        });
      },
    );
  });
}

/** Parse the last JSON object/array printed on stdout (tolerates log lines before it). */
export function parseJsonOutput(stdout: string): unknown {
  const s = stdout.trim();
  try {
    return JSON.parse(s);
  } catch {
    // fall through
  }
  const start = Math.min(...["{", "["].map((c) => s.indexOf(c)).filter((i) => i >= 0));
  if (Number.isFinite(start)) {
    try {
      return JSON.parse(s.slice(start));
    } catch {
      // fall through
    }
  }
  return null;
}
