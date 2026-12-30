const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

function githubHeaders(env) {
  return {
    "Accept": "application/vnd.github+json",
    "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "pagerank-submission-grader",
  };
}

function repoUrl(env) {
  return `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}`;
}

async function githubRequest(url, env, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { ...githubHeaders(env), ...(options.headers || {}) },
  });
  if (!response.ok) {
    throw new Error(`GitHub API ${response.status}: ${(await response.text()).slice(0, 400)}`);
  }
  return response.status === 204 ? null : response.json();
}

async function deleteRelease(env, releaseId, tag) {
  if (releaseId) {
    await fetch(`${repoUrl(env)}/releases/${releaseId}`, {
      method: "DELETE", headers: githubHeaders(env),
    });
  }
  if (tag) {
    await fetch(`${repoUrl(env)}/git/refs/tags/${encodeURIComponent(tag)}`, {
      method: "DELETE", headers: githubHeaders(env),
    });
  }
}

async function createTemporaryRelease(env, file, jobId) {
  const tag = `grader-${jobId}`;
  const release = await githubRequest(`${repoUrl(env)}/releases`, env, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tag_name: tag,
      name: `Temporary submission ${jobId}`,
      draft: false,
      prerelease: true,
      target_commitish: env.GITHUB_DEFAULT_BRANCH || "main",
    }),
  });

  try {
    const uploadUrl = release.upload_url.split("{")[0] +
      `?name=${encodeURIComponent("submission.tar")}`;
    const uploaded = await fetch(uploadUrl, {
      method: "POST",
      headers: { ...githubHeaders(env), "Content-Type": "application/x-tar" },
      body: file.stream(),
    });
    if (!uploaded.ok) {
      throw new Error(`Release asset upload failed (${uploaded.status}): ${(await uploaded.text()).slice(0, 400)}`);
    }
    const asset = await uploaded.json();
    return { tag, releaseId: release.id, assetId: asset.id };
  } catch (error) {
    await deleteRelease(env, release.id, tag);
    throw error;
  }
}

// Returns the archive name without Moodle's prefix, or null if the name is invalid.
function submissionName(name) {
  const upload = name.split("_file_").pop();
  const match = /^([0-9]{9})_([0-9]{9})\.tar$/.exec(upload);
  return match && match[1] !== "111111111" && match[1] !== match[2] ? upload : null;
}
const NAME_RULE = "Name the archive <student_id1>_<student_id2>.tar using two distinct nine-digit IDs. " +
  "Use 111111111 only as the second ID for an individual submission.";

async function submit(request, env) {
  const form = await request.formData();
  const file = form.get("archive");
  const archiveName = file instanceof File ? submissionName(file.name) : null;
  if (!archiveName) {
    return json({ error: NAME_RULE }, 400);
  }
  if (file.size < 1 || file.size > 20 * 1024 * 1024) {
    return json({ error: "Archive must be between 1 byte and 20 MB." }, 400);
  }

  const jobId = crypto.randomUUID();
  const temporary = await createTemporaryRelease(env, file, jobId);
  try {
    await githubRequest(`${repoUrl(env)}/dispatches`, env, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        event_type: "validate-submission",
        client_payload: {
          job_id: jobId,
          release_tag: temporary.tag,
          release_id: temporary.releaseId,
          asset_id: temporary.assetId,
          archive_name: archiveName,
        },
      }),
    });
  } catch (error) {
    await deleteRelease(env, temporary.releaseId, temporary.tag);
    throw error;
  }
  return json({ job_id: jobId, status: "queued" }, 202);
}

const CHECK_STEPS = {
  archive: "Archive structure and required files",
  python_syntax: "Python syntax",
  header_signatures: "C header declarations",
  c_definitions: "C function definitions",
  docker_build: "Docker build",
  extension_import: "Python extension import",
};

async function getResult(env, jobId) {
  const url = `${repoUrl(env)}/actions/workflows/validate.yml/runs?event=repository_dispatch&per_page=100`;
  const data = await githubRequest(url, env);
  const run = data.workflow_runs.find(
    (item) => item.display_title === `Submission check ${jobId}`
  );
  if (!run) return json({ status: "queued" });
  if (run.status !== "completed") return json({ status: run.status || "in_progress" });

  const jobs = await githubRequest(`${repoUrl(env)}/actions/runs/${run.id}/jobs?per_page=100`, env);
  const steps = jobs.jobs.flatMap((job) => job.steps || []);
  const checks = {};
  for (const [key, stepName] of Object.entries(CHECK_STEPS)) {
    const step = steps.find((item) => item.name === stepName);
    checks[key] = !step || step.conclusion === "skipped"
      ? "not_run"
      : step.conclusion === "success" ? "passed" : "failed";
  }

  return json({
    status: "completed",
    conclusion: run.conclusion,
    passed: Object.values(checks).every((value) => value === "passed"),
    checks,
    run_url: run.html_url,
  });
}

async function cleanupStaleReleases(env) {
  const releases = await githubRequest(`${repoUrl(env)}/releases?per_page=100`, env);
  const cutoff = Date.now() - 2 * 60 * 60 * 1000;
  for (const release of releases) {
    if (release.tag_name?.startsWith("grader-") && Date.parse(release.created_at) < cutoff) {
      await deleteRelease(env, release.id, release.tag_name);
    }
  }
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS });
    const path = new URL(request.url).pathname;
    try {
      if (request.method === "POST" && path === "/api/submit") return await submit(request, env);
      const match = path.match(/^\/api\/results\/([a-f0-9-]{36})$/);
      if (request.method === "GET" && match) return await getResult(env, match[1]);
      return json({ error: "Not found." }, 404);
    } catch (error) {
      return json({ error: error.message || "Request failed." }, 500);
    }
  },

  async scheduled(_event, env, context) {
    context.waitUntil(cleanupStaleReleases(env));
  },
};
