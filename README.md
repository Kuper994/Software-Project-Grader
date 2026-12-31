# PageRank online submission checker

Students upload a project TAR. This site checks that the archive, Python code, C interface and Docker
image are ready to build. It does not grade PageRank correctness, connect to the course database, or
run the five-fold evaluation. The course grader in `sp-testings/NewProject` does that.

The public site is two parts:

- GitHub Pages serves `index.html`, `app.js` and `style.css` from the repository root.
- A Cloudflare Worker at `worker/` receives the upload and starts a GitHub Actions run.

## What happens to an upload

1. The page sends the TAR to `POST /api/submit` on the Worker.
2. The Worker stores it as an asset on a temporary GitHub Release in this repository.
3. The Worker starts `.github/workflows/validate.yml` with `repository_dispatch`.
4. Actions builds the course image from `course-env/`, runs the six checks inside it, and deletes the
   temporary release. The page polls `GET /api/results/<job_id>` until that run finishes.
5. A scheduled Worker task deletes temporary releases that are still present after two hours.

GitHub keeps the Actions logs. There is no database and no file bucket.

## Checks

The rules follow the project instructions and Tests 1.1, 1.2 and the C interface part of Tests 2.1
and 2.2 in the course grader.

- The archive is an uncompressed `<student_id1>_<student_id2>.tar`. The two IDs are distinct and nine
  digits each. An individual submission uses `111111111` as the second ID. A Moodle `..._file_` prefix
  is removed before the name is checked. The only top-level folder must have the same name.
- Required files are `main.py`, `requirements.txt`, `Dockerfile`, `README.md`, `pagerank.c` and
  `pagerank.h`. `Dockerfile`, `pagerank.c` and `pagerank.h` must not be empty. `README.md` needs a
  short description and a Git repository link. OS metadata such as `.DS_Store` and `__MACOSX` is ignored.
- Python sources must compile.
- GCC checks the three declarations in `pagerank.h` against the types in section 3.1. Parameter names
  are free. The definitions in `pagerank.c`, plus any extra C files, must link. Student C code is not run.
- The student Dockerfile must build within 900 seconds.
- `pagerankmodule` must be a compiled extension and `pagerankmodule.pagerank` must be callable.

GitHub Actions runs these checks inside the image built from `course-env/Dockerfile` and
`course-env/requirements.txt`. Keep those two files identical to the course environment. The image is
cached and rebuilt when either file changes. The validator container receives the host Docker socket.
The C checks run in a second container from the same image, with no network and no Docker access.

Uploads are limited to 20 MB. The course grader accepts a larger unpacked archive.

## Set up a new site

You need a GitHub repository containing this code, a Cloudflare account, and Node.js.

### 1. GitHub repository

Push this repository to the GitHub account that will own the site. In the repository settings, under
**Pages**, set the source to **GitHub Actions**. A push to `main` runs `.github/workflows/pages.yml`
and publishes the site. The Pages URL is shown on that workflow run.

### 2. GitHub token for the Worker

Create a fine-grained personal access token at
<https://github.com/settings/personal-access-tokens/new>:

- Resource owner: the account that owns this repository.
- Repository access: only this repository.
- Permissions: **Contents: Read and write**, **Actions: Read and write**.
- Expiration: as long as the course needs. When it expires, follow **Replace the GitHub token** below.

Contents access lets the Worker create and delete the temporary releases. Actions access lets it start
a validation run and read the result. The Actions workflow uses its own built-in token to delete the
release. Do not put either token in the repository or pass one into a student Docker command.

### 3. Cloudflare Worker

Edit `worker/wrangler.toml` and set:

- `GITHUB_OWNER` to the GitHub account or organization.
- `GITHUB_REPO` to the repository name.
- `GITHUB_DEFAULT_BRANCH`, normally `main`.

Then, from this repository:

```bash
cd worker
npx wrangler login
npx wrangler secret put GITHUB_TOKEN
npx wrangler deploy
```

`wrangler secret put` asks for the token and stores it as the Worker secret `GITHUB_TOKEN`. The value
is not written to a file. `wrangler deploy` prints the Worker URL, such as
`https://pagerank-grader-api.<account>.workers.dev`.

### 4. Connect the page to the Worker

Set `API_BASE` at the top of `app.js` to that Worker URL, with no trailing slash. Commit and push to
`main`. The Pages workflow publishes the new page.

Open the Pages URL, upload `example/123456789_111111111.tar`, and confirm that all six checks pass.
The first run builds the course image and can take several minutes. Later runs reuse the cached image.

## Replace the GitHub token

Use this when a token expires or is regenerated. The secret name stays `GITHUB_TOKEN`.

```bash
cd worker
npx wrangler login
npx wrangler secret put GITHUB_TOKEN
```

Paste the new token when prompted and press Enter. Wrangler replaces the stored secret immediately.
A new `wrangler deploy` is not required, and `app.js` does not change.

You can confirm the update in the Cloudflare dashboard under **Workers & Pages**, the
`pagerank-grader-api` Worker, **Settings**, **Variables and Secrets**. The value itself is not shown.
Upload the example TAR again. A `401` or `403` from GitHub means the new token is missing a permission
or is scoped to the wrong repository.

## Run a check locally

The unit tests do not need Docker:

```bash
python3 -m unittest discover tests
```

To run the validator on one archive:

```bash
python3 -m validator.main example/123456789_111111111.tar --no-docker
```

To run it in the course image, with Docker running:

```bash
docker build -t course-env course-env
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD":/workspace \
  -v "$PWD/example:/uploads:ro" -w /workspace --entrypoint python course-env \
  -m validator.main /uploads/123456789_111111111.tar --c-check-image course-env
```

## Files

| Path | Purpose |
| --- | --- |
| `index.html`, `app.js`, `style.css` | The page published by GitHub Pages. |
| `worker/` | The Cloudflare Worker. `wrangler.toml` holds the repository settings. |
| `validator/` | The six checks. |
| `course-env/` | The course image used by GitHub Actions. |
| `example/` | A small TAR that passes this checker and is not a real solution. |
| `tests/` | Unit tests for the checker. |
| `.github/workflows/validate.yml` | Runs a student upload. |
| `.github/workflows/pages.yml` | Publishes the page. |
