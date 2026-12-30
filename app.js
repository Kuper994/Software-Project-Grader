// Replace with your deployed Cloudflare Worker URL.
const API_BASE = "https://pagerank-grader-api.yael-kuper16.workers.dev";
const form = document.getElementById("upload-form");
const fileInput = document.getElementById("archive");
const button = document.getElementById("submit-button");
const statusNode = document.getElementById("status");
const resultsNode = document.getElementById("results");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Returns the archive name without Moodle's prefix, or null if the name is invalid.
function submissionName(name) {
  const upload = name.split("_file_").pop();
  const match = /^([0-9]{9})_([0-9]{9})\.tar$/.exec(upload);
  return match && match[1] !== "111111111" && match[1] !== match[2] ? upload : null;
}
const NAME_RULE = "Name the archive <student_id1>_<student_id2>.tar using two distinct nine-digit IDs. " +
  "Use 111111111 only as the second ID for an individual submission.";

const CHECKS = [
  ["archive", "Archive structure and required files"],
  ["python_syntax", "Python syntax"],
  ["header_signatures", "C header declarations"],
  ["c_definitions", "C function definitions"],
  ["docker_build", "Docker build"],
  ["extension_import", "Python extension import"],
];

function showOutcome(data) {
  resultsNode.replaceChildren();
  const heading = document.createElement("h2");
  heading.textContent = data.passed ? "All checks passed" : "Some checks failed";
  resultsNode.append(heading);

  const list = document.createElement("div");
  list.className = "check-list";
  for (const [key, label] of CHECKS) {
    const status = data.checks?.[key] || "not_run";
    const row = document.createElement("div");
    row.className = "check";
    const name = document.createElement("span");
    name.textContent = label;
    const value = document.createElement("strong");
    value.className = status === "passed" ? "passed" : status === "failed" ? "failed" : "skipped";
    value.textContent = status === "passed" ? "Passed" : status === "failed" ? "Failed" : "Not run";
    row.append(name, value);
    list.append(row);
  }
  resultsNode.append(list);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;
  if (!submissionName(file.name)) {
    resultsNode.replaceChildren();
    statusNode.textContent = NAME_RULE;
    return;
  }

  button.disabled = true;
  resultsNode.replaceChildren();
  statusNode.textContent = "Uploading submission…";
  try {
    const body = new FormData();
    body.append("archive", file, file.name);
    const upload = await fetch(`${API_BASE}/api/submit`, { method: "POST", body });
    const submitted = await upload.json();
    if (!upload.ok) throw new Error(submitted.error || "Upload failed.");
    statusNode.textContent = "Submission received. Waiting for validation…";

    // Cover the 40-minute workflow limit (course image setup plus a 15-minute Docker build).
    for (let i = 0; i < 600; i += 1) {
      await sleep(4000);
      const response = await fetch(`${API_BASE}/api/results/${submitted.job_id}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not retrieve validation status.");
      if (data.status === "completed") {
        statusNode.textContent = "Validation completed.";
        showOutcome(data);
        return;
      }
      statusNode.textContent = "Validation running…";
    }
    statusNode.textContent = "Validation is taking longer than expected. Please check again later.";
  } catch (error) {
    statusNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
