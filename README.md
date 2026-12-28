# PageRank Online Submission Checker

A GitHub Pages frontend + Cloudflare Worker upload/API + GitHub Actions validator.

## Architecture

1. GitHub Pages serves `frontend/`.
2. A Cloudflare Worker receives `.tar` uploads and stores them in a private R2 bucket.
3. The Worker dispatches a `repository_dispatch` event to this repository.
4. A GitHub-hosted Actions runner downloads the archive and validates it in a disposable Docker environment.
5. A separate reporting job sends the result back to the Worker. The reporting job has the callback secret; the job that builds/runs student code does not.

The Worker uses an R2 bucket binding named `SUBMISSIONS`. Configure the bucket as **private**. The Worker streams the archive to R2 and creates a short-lived download URL using an R2 S3-compatible presigned URL. To keep this scaffold self-contained, the Worker includes the small AWS Signature V4 presigning implementation.

## Repository setup

1. Create a GitHub repository and push this project.
2. In **Settings → Actions → General**, enable read/write permissions for repository actions if needed.
3. Create a fine-grained GitHub token with access to this repository and permission to write repository contents/dispatch events. Store it as a Cloudflare Worker secret named `GITHUB_TOKEN`.
4. Set Worker secrets:
   - `GITHUB_TOKEN`: fine-grained token for dispatching `repository_dispatch`.
   - `GITHUB_OWNER`: GitHub owner or organization.
   - `GITHUB_REPO`: repository name.
   - `CALLBACK_SECRET`: long random secret shared with the reporting job.
   - `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`: R2 S3 credentials/details used to create presigned download URLs.
5. Bind the private R2 bucket to the Worker as `SUBMISSIONS`.
6. Deploy `worker/src/index.js` using Wrangler. Example `wrangler.toml` is provided.
7. Add a GitHub Actions repository secret named `CALLBACK_URL` with the Worker base URL, e.g. `https://grader-api.example.workers.dev`.
8. Add a GitHub Actions repository secret named `CALLBACK_SECRET` with the same value as the Worker secret.
9. In `frontend/app.js`, set `API_BASE` to the deployed Worker URL.
10. Enable GitHub Pages: **Settings → Pages → Build and deployment → Source → GitHub Actions**. The `pages.yml` workflow deploys the `frontend/` directory.

## GitHub setup and push

```bash
git init
git add .
git commit -m "Initial online grader"
git branch -M main
git remote add origin https://github.com/OWNER/pagerank-grader.git
git push -u origin main
```

## Local validator test

The validator expects the archive to contain one top-level directory named like `123456789 987654321` (space between IDs), with the project files inside.

```bash
python -m validator.main path/to/123456789_987654321.tar
```

To test Dockerfile build and module import, run on a machine with Docker:

```bash
python -m validator.main path/to/submission.tar --docker
```

The online workflow always runs the Docker checks. Student Dockerfiles and code are untrusted. The workflow runs on a fresh GitHub-hosted runner, without repository secrets in the validation job. Review GitHub Actions usage limits and repository access before opening the service publicly.

## Checks performed

- Safe TAR inspection/extraction (rejects absolute paths, `..`, links, special files, oversized archives and excessive file counts).
- Expected top-level student directory and required files.
- Python syntax compilation.
- Required C declarations and matching function definitions.
- Docker image build (including the student's Dockerfile).
- Import of `pagerankmodule` inside the built image.

This is a build/readiness checker, not a correctness grader. It does not run the full five-fold SQL evaluation. It also cannot prove that C declarations and definitions are ABI-compatible in every possible compiler scenario; the Docker build and extension import provide additional checks.
# Software-Project-Grader
