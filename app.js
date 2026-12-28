// Replace with your deployed Cloudflare Worker URL.
const API_BASE = "https://pagerank-grader-api.yael-kuper16.workers.dev";
const form = document.getElementById("upload-form");
const fileInput = document.getElementById("archive");
const button = document.getElementById("submit-button");
const statusNode = document.getElementById("status");
const resultsNode = document.getElementById("results");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function showOutcome(data) {
  resultsNode.replaceChildren();
  const box = document.createElement("div");
  box.className = `result ${data.passed ? "success" : "failure"}`;
  const heading = document.createElement("h2");
  heading.textContent = data.passed ? "Submission passed the checks" : "Submission did not pass";
  box.append(heading);
  const explanation = document.createElement("p");
  explanation.textContent = data.passed
    ? "Archive, required files, C declarations, Docker build and extension import passed."
    : `Validation result: ${data.conclusion || "failed"}. Open the workflow log for details.`;
  box.append(explanation);
  if (data.run_url) {
    const link = document.createElement("a");
    link.href = data.run_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "View detailed validation log";
    box.append(link);
  }
  resultsNode.append(box);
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
    const upload = await fetch(`${API_BASE}/api/submit`, { method: "POST", body });
    const submitted = await upload.json();
    if (!upload.ok) throw new Error(submitted.error || "Upload failed.");
    statusNode.textContent = "Submission received. Waiting for validation…";

    for (let i = 0; i < 90; i += 1) {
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
    statusNode.textContent = `Still running. Job ID: ${submitted.job_id}`;
  } catch (error) {
    statusNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
