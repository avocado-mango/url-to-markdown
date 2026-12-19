import { lookup } from "node:dns/promises";
import http from "node:http";
import https from "node:https";
import { dependency } from "./runtime.mjs";

const ipaddr = dependency("ipaddr.js");

export function publicURL(input) {
  const url = new URL(input);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.port) {
    throw new Error("Use a public HTTP(S) URL on its standard port without embedded credentials.");
  }
  return url;
}

export async function resolvePublic(url, resolve = lookup) {
  const host = url.hostname.replace(/^\[|\]$/g, "").replace(/\.$/, "");
  if (!host.includes(".") && !host.includes(":") || /\.(localhost|local|internal|home|lan)$/i.test(host)) {
    throw new Error("Local hostname blocked.");
  }
  const addresses = await resolve(host, { all: true, verbatim: false });
  if (!addresses.length || addresses.some(({ address }) => {
    const ip = ipaddr.parse(address);
    return ip.range() !== "unicast" || (ip.kind() === "ipv6" && !ip.match(ipaddr.parse("2000::"), 3));
  })) throw new Error("Non-public address blocked.");
  return addresses[0];
}

// Never ask Chromium to resolve the host a second time. Pin the connection to a
// validated address while retaining the URL hostname for the Host header and TLS.
export async function fetchResource(request) {
  const url = publicURL(request.url());
  if (request.method() !== "GET") throw new Error("Only GET requests are supported.");
  const { address, family } = await resolvePublic(url);
  const transport = url.protocol === "https:" ? https : http;
  const headers = { "accept-encoding": "identity" };
  for (const name of ["accept", "accept-language", "user-agent", "origin"]) {
    if (request.headers()[name]) headers[name] = request.headers()[name];
  }
  const response = await new Promise((resolve, reject) => {
    transport.get(url, {
      headers, agent: false, family, signal: AbortSignal.timeout(15000),
      lookup: (_host, _options, callback) => callback(null, address, family),
    }, resolve).on("error", reject);
  });
  const safeHeaders = {};
  for (const key of ["content-type", "content-encoding", "content-security-policy",
    "access-control-allow-origin", "cross-origin-resource-policy", "x-content-type-options"]) {
    if (typeof response.headers[key] === "string") safeHeaders[key] = response.headers[key];
  }
  // Supply the redirect to the browser only after validating its destination.
  // Subsequent requests must pass through the same route handler.
  if (response.statusCode >= 300 && response.statusCode < 400 && response.headers.location) {
    response.destroy();
    const next = publicURL(new URL(response.headers.location, url));
    await resolvePublic(next);
    return { status: response.statusCode, headers: { location: next.href }, body: "" };
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of response) {
    size += chunk.length;
    if (size > 16 * 1024 * 1024) throw new Error("Response exceeds 16 MiB.");
    chunks.push(chunk);
  }
  return { status: response.statusCode, headers: safeHeaders, body: Buffer.concat(chunks) };
}
