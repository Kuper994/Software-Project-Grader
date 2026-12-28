const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

function response(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders },
  });
}

async function sha256Hex(data) {
  const hash = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function hmac(key, data, format = "raw") {
  const imported = await crypto.subtle.importKey(
    "raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]
  );
  const signed = await crypto.subtle.sign("HMAC", imported, new TextEncoder().encode(data));
  return format === "hex"
    ? [...new Uint8Array(signed)].map((b) => b.toString(16).padStart(2, "0")).join("")
    : new Uint8Array(signed);
}

function awsEncode(value) {
  return encodeURIComponent(value).replace(/[!'()*]/g,
    (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
}

async function presignedGetUrl(env, key, expires = 900) {
  const host = `${env.R2_ACCOUNT_ID}.r2.cloudflarestorage.com`;
  const region = "auto";
  const service = "s3";
  const now = new Date();
  const date = now.toISOString().replace(/[:-]|\.\d{3}/g, "");
  const day = date.slice(0, 8);
  const scope = `${day}/${region}/${service}/aws4_request`;
  const credential = `${env.R2_ACCESS_KEY_ID}/${scope}`;
  const path = `/${awsEncode(env.R2_BUCKET)}/${key.split("/").map(awsEncode).join("/")}`;
  const params = [
    ["X-Amz-Algorithm", "AWS4-HMAC-SHA256"],
    ["X-Amz-Credential", credential],
    ["X-Amz-Date", date],
    ["X-Amz-Expires", String(expires)],
    ["X-Amz-SignedHeaders", "host"],
  ].sort((a, b) => a[0].localeCompare(b[0]));
  const query = params.map(([k, v]) => `${awsEncode(k)}=${awsEncode(v)}`).join("&");
  const canonical = `GET\n${path}\n${query}\nhost:${host}\n\nhost\nUNSIGNED-PAYLOAD`;
  const stringToSign = `AWS4-HMAC-SHA256\n${date}\n${scope}\n${await sha256Hex(new TextEncoder().encode(canonical))}`;
  const kDate = await hmac(new TextEncoder().encode(`AWS4${env.R2_SECRET_ACCESS_KEY}`), day);
  const kRegion = await hmac(kDate, region);
  const kService = await hmac(kRegion, service);
  const kSigning = await hmac(kService, "aws4_request");
  const signature = await hmac(kSigning, stringToSign, "hex");
  return `https://${host}${path}?${query}&X-Amz-Signature=${signature}`;
}

async function dispatchWorkflow(env, payload) {
  const url = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/dispatches`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Accept": "application/vnd.github+json",
      "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "pagerank-grader",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ event_type: "validate-submission", client_payload: payload }),
  });
  if (!response.ok) throw new Error(`GitHub dispatch failed (${response.status}).`);
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { headers: corsHeaders });
    const url = new URL(request.url);

    if (request.method === "POST" && url.pathname === "/api/submit") {
      try {
        const form = await request.formData();
        const file = form.get("archive");
        if (!(file instanceof File) || !file.name.toLowerCase().endsWith(".tar")) {
          return response({ error: "Upload a .tar archive." }, 400);
        }
        if (file.size === 0 || file.size > 20 * 1024 * 1024) {
          return response({ error: "Archive must be between 1 byte and 20 MB." }, 400);
        }
        const jobId = crypto.randomUUID();
        const key = `submissions/${jobId}.tar`;
        await env.SUBMISSIONS.put(key, file.stream(), {
          httpMetadata: { contentType: "application/x-tar" },
        });
        await env.SUBMISSIONS.put(`results/${jobId}.json`,
          JSON.stringify({ status: "queued" }), {
            httpMetadata: { contentType: "application/json" },
          });
        const downloadUrl = await presignedGetUrl(env, key);
        await dispatchWorkflow(env, { job_id: jobId, download_url: downloadUrl });
        return response({ job_id: jobId, status: "queued" }, 202);
      } catch (error) {
        return response({ error: error.message || "Could not submit archive." }, 500);
      }
    }

    const resultMatch = url.pathname.match(/^\/api\/results\/([a-f0-9-]{36})$/);
    if (request.method === "GET" && resultMatch) {
      const object = await env.SUBMISSIONS.get(`results/${resultMatch[1]}.json`);
      if (!object) return response({ error: "Job not found." }, 404);
      return new Response(object.body, {
        headers: { "Content-Type": "application/json", ...corsHeaders },
      });
    }

    const callbackMatch = url.pathname.match(/^\/api\/result\/([a-f0-9-]{36})$/);
    if (request.method === "POST" && callbackMatch) {
      if (request.headers.get("Authorization") !== `Bearer ${env.CALLBACK_SECRET}`) {
        return response({ error: "Unauthorized." }, 401);
      }
      try {
        const results = await request.json();
        await env.SUBMISSIONS.put(`results/${callbackMatch[1]}.json`,
          JSON.stringify({ status: "complete", results }), {
            httpMetadata: { contentType: "application/json" },
          });
        return response({ ok: true });
      } catch {
        return response({ error: "Invalid result payload." }, 400);
      }
    }

    return response({ error: "Not found." }, 404);
  },
};
