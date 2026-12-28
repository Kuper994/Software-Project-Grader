# PageRank Online Submission Checker — no R2

This version uses no R2 bucket, database, or separate storage service.

## Architecture

1. GitHub Pages hosts `frontend/`.
2. A Cloudflare Worker receives the TAR upload.
3. The Worker creates a temporary GitHub Release in this private repository and uploads the TAR as a release asset.
4. The Worker triggers GitHub Actions using `repository_dispatch`.
5. GitHub Actions downloads the asset, validates it on a fresh GitHub-hosted runner, prints the report to the Actions log, and deletes the temporary release.
6. The frontend polls the Worker. The Worker queries GitHub Actions and returns queued/running/passed/failed and the Actions run link.

No R2, database, or separate results store is used. GitHub still retains its normal Actions run history and logs. Temporary release assets are deleted after validation; a scheduled Worker cleanup removes stale temporary releases if a workflow never reaches cleanup.

## Setup

### GitHub
- Push this project to a GitHub repository (it can be private).
- Create a fine-grained token scoped to this repository with **Contents: Read and write** and **Actions: Read**.
- Store the token in Cloudflare as the Worker secret `GITHUB_TOKEN`.
- The Actions workflow uses its built-in `GITHUB_TOKEN` with `contents: write` to delete temporary releases and tags. It does not pass that token to student build commands.

### Cloudflare
Install Node.js, then:

```bash
cd worker
npx wrangler login
```

Edit `worker/wrangler.toml`: set `GITHUB_OWNER`, `GITHUB_REPO`, and `GITHUB_DEFAULT_BRANCH`.

```bash
npx wrangler secret put GITHUB_TOKEN
npx wrangler deploy
```

No R2 setup, bucket, or storage credentials are needed.

### Frontend
Set `API_BASE` in `frontend/app.js` to the deployed Worker URL. Enable GitHub Pages for `/frontend` (or deploy it using a Pages workflow).

### Submission format
The TAR must contain exactly one top-level folder named like `123456789 987654321` (two 9-digit IDs separated by a space). That folder must contain `main.py`, `requirements.txt`, `Dockerfile`, `README.md`, `pagerank.c`, and `pagerank.h`.

## Checks
- Safe TAR extraction and required-file checks.
- Python syntax compilation.
- Required C header declarations and C function definitions.
- Student Dockerfile build.
- `pagerankmodule` import and `pagerank` callable check.

This is a build-readiness checker, not a PageRank correctness grader. It does not connect to the course SQL database or run five-fold evaluation.

## Important
- Temporary GitHub Releases are the upload transport. Each archive is limited to 20 MB by this Worker.
- GitHub Actions run records/logs are retained by GitHub. Set the repository's Actions retention policy as desired.
- Student code is untrusted. Validation runs on a fresh GitHub-hosted runner. Do not pass secrets into Docker build/run commands.

