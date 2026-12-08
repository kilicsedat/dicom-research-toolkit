# Putting this project on GitHub from your Mac

Written but not run by the assistant. Do these in Terminal, inside your project folder.

## 0. Before you start
1. Create a GitHub account if needed, and install Git (`git --version`; macOS offers to install it).
2. Install the GitHub CLI (optional but easiest): `brew install gh`, then `gh auth login`.
3. Check git knows who you are:
   ```
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   ```
   Use the email tied to your GitHub account, or GitHub's private `noreply` address (Settings > Emails).

## 1. Safety check (important for medical data)
```
cd ~/path/to/dicom_toolkit
find . -iname "*.dcm" -not -path "./.venv/*"        # must print nothing
ls anonymization_secret.txt 2>/dev/null              # must print nothing (it lives in ~/.dicomtk by default)
```
The `.gitignore` blocks DICOM files, secrets, key files, reports and output folders. After `git add`,
review with `git status` before committing. If a patient file or secret was ever committed, deleting it
later is NOT enough because it stays in history: delete the repo and start over.

## 2. Create the local repository
```
git init -b main
git add .
git status            # read the list: no data, no .venv, no secrets
git commit -m "Initial commit: DICOM Research Toolkit engine, CLI and desktop UI"
```
Keep `uv.lock` (it is created by `uv sync`) so installs are reproducible.

## 3a. Create the GitHub repo with gh (easiest)
```
gh repo create dicom-research-toolkit --private --source=. --remote=origin --push
```
Start **private**. Switch to public later (Settings > General > Danger Zone) when you are ready.

## 3b. Or in the browser
1. github.com > New repository > name `dicom-research-toolkit`, Private, do NOT add a README/licence/.gitignore (you already have them).
2. Then:
   ```
   git remote add origin https://github.com/<your-username>/dicom-research-toolkit.git
   git push -u origin main
   ```
   If asked for a password, use a personal access token or run `gh auth login` instead of a password.

## 4. After the first push
- Open the **Actions** tab: the `tests` workflow runs on macOS, Windows and Linux. It has never run before, so the first run may need fixes; paste the log to the assistant.
- In **Settings > Code security**, turn on Dependabot alerts and private vulnerability reporting.
- Add a repository description and topics: `dicom`, `medical-imaging`, `anonymization`, `deidentification`, `pyside6`, `research-tools`.
- Add screenshots to the README once you have real ones (never of real patient data), e.g. `docs/images/`.
- Tag a release when stable: `git tag v0.1.0 && git push --tags`.

## 5. Choose a licence deliberately (decision for you)
No licence file means "all rights reserved": others may view but not legally reuse the code. Options:
- **Keep proprietary** (you plan to sell): add a short proprietary `LICENSE` and keep the repo private or source-available.
- **Open source permissive** (MIT/Apache-2.0): maximum adoption, but anyone can use it commercially, including competitors.
- **Copyleft** (GPL/AGPL): open, but derivative products must stay open.
- **Open core**: open engine, paid desktop app/extras.
Also check dependency licences (PySide6 is LGPL) and consider legal advice before selling. The assistant is not a lawyer.

## Everyday workflow
```
git pull
git switch -c feature/my-change
# edit, then:
uv run pytest -q
git add -A && git commit -m "Describe the change"
git push -u origin feature/my-change      # then open a Pull Request
```
