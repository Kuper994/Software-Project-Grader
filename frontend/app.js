// Replace with your deployed Cloudflare Worker URL.
const API_BASE = "https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev";
const form = document.getElementById("upload-form");
const fileInput = document.getElementById("archive");
const button = document.getElementById("submit-button");
const statusNode = document.getElementById("status");
const resultsNode = document.getElementById("results");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function renderResults(results) {
  resultsNode.replaceChildren();
  for (const [name, item] of Object.entries(results)) {
    const row = document.createElement("div");
    row.className = "check";
    const label = document.createElement("strong");
    label.textContent = name.replaceAll("_", " ");
    const state = document.createElement("span");
    state.className = item.status;
    state.textContent = `${item.status.toUpperCase()} — ${item.message}`;
    row.append(label, state);
    resultsNode.append(row);

    if (item.details) {
      const details = document.createElement("pre");
      details.className = "details";
      details.textContent = item.details;
      resultsNode.append(details);
    }
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".tar")) {
    statusNode.textContent = "Please select a .tar file.";
    return;
  }

  button.disabled = true;
  resultsNode.replaceChildren();
  statusNode.textContent = "Uploading submission…";

  try {
    const body = new FormData();
    body.append("archive", file, file.name);
    const uploadResponse = await fetch(`${API_BASE}/api/submit`, {
      method: "POST",
      body
    });
    const uploadData = await uploadResponse.json();
    if (!uploadResponse.ok) throw new Error(uploadData.error || "Upload failed.");

    statusNode.textContent = "Submission received. Waiting for validation…";
    for (let attempt = 0; attempt < 90; attempt += 1) {
      await sleep(4000);
      const response = await fetch(`${API_BASE}/api/results/${uploadData.job_id}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not retrieve results.");
      if (data.status === "complete") {
        statusNode.textContent = "Validation completed.";
        renderResults(data.results || {});
        return;
      }
      if (data.status === "failed") throw new Error(data.message || "Validation failed.");
      statusNode.textContent = `Validation in progress… (${Math.min((attempt + 1) * 4, 360)} seconds)`;
    }
    statusNode.textContent = "The check is taking longer than expected. Keep this job ID: " + uploadData.job_id;
  } catch (error) {
    statusNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
