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
- Create a second fine-grained token with **Contents: Read-only** on the private `sp-testings` repository and
  store it in this repository as the Actions secret `COURSE_ENV_TOKEN`.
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
The archive must be an uncompressed TAR named `<student_id1>_<student_id2>.tar`, for example
`123456789_987654321.tar`. IDs are two distinct 9-digit numbers. Individual submissions use `111111111` as the
second ID. The TAR must contain exactly one top-level folder with the same name (`123456789_987654321`). That
folder must contain `main.py`, `requirements.txt`, `Dockerfile`, `README.md`, `pagerank.c`, `pagerank.h`, and
`setup.py`.

## Checks
The rules follow the project instructions and the matching checks in the course grader (Tests 1.1, 1.2 and the
interface part of Tests 2.1 and 2.2).

- Safe TAR extraction (OS metadata files such as `.DS_Store` and `__MACOSX` are ignored), archive and folder
  naming, required files, nonempty `Dockerfile`, `pagerank.c` and `pagerank.h`, and a project description plus
  Git repository link in `README.md`.
- Python syntax compilation.
- Required C header declarations, checked by GCC against the types in section 3.1. Parameter names are free.
- C function definitions, checked by compiling and linking against those declarations. Student C code is not run.
- Student Dockerfile build (up to 900 seconds).
- `pagerankmodule` import as a compiled extension and `pagerank` callable check, using the image's Python.

### Course environment
GitHub Actions runs all checks inside the course image defined by `NewProject/Dockerfile` and
`NewProject/requirements.txt` in the private `Kuper994/sp-testings` repository. Override the location with the
Actions variables `COURSE_ENV_REPO` and `COURSE_ENV_DIR`. Only those two files are fetched, so the Dockerfile
must not copy anything else.

The validator container gets the host Docker socket, as in the course `docker-compose.yml`. The C checks run in a
separate unprivileged container from the same image, without network or Docker access. The built image is cached
in GitHub Actions and rebuilt when either file changes. Its build log is kept out of the public Actions log.

Run locally with `python -m validator.main 123456789_987654321.tar` (add `--no-docker` to skip Docker) and run
the tests with `python -m unittest discover tests`.

To run locally in the course environment, build its image and start the validator inside it:

```bash
docker build -t course-env path/to/sp-testings/NewProject
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD":/workspace \
  -v /path/to/uploads:/uploads:ro -w /workspace --entrypoint python course-env \
  -m validator.main /uploads/123456789_987654321.tar --c-check-image course-env
```

This is a build-readiness checker, not a PageRank correctness grader. It does not connect to the course SQL database or run five-fold evaluation.

## Important
- Temporary GitHub Releases are the upload transport. Each archive is limited to 20 MB by this Worker.
- GitHub Actions run records/logs are retained by GitHub. Set the repository's Actions retention policy as desired.
- Student code is untrusted. Validation runs on a fresh GitHub-hosted runner. Do not pass secrets into Docker build/run commands.

