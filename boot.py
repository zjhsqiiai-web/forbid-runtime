import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request

REPO = os.environ.get("GH_REPO", "").strip()            # e.g. yourname/forbid-live-auth
TOKEN = os.environ.get("GH_PAT", "").strip()            # fine-grained read-only token
BRANCH = os.environ.get("GH_BRANCH", "").strip()        # blank = repo's default branch
ENTRY = os.environ.get("ENTRY_FILE", "new-auth.py").strip()

APP_DIR = "/tmp/forbid_app"
BAKED_HASH_FILE = "/app/.req_hash"

if not REPO or not TOKEN:
    print("❌ Set GH_REPO and GH_PAT in Railway Variables.", flush=True)
    sys.exit(1)

url = f"https://api.github.com/repos/{REPO}/tarball/{BRANCH}" if BRANCH else f"https://api.github.com/repos/{REPO}/tarball"
req = urllib.request.Request(url, headers={"User-Agent": "forbid-boot"})
# Unredirected so GH_PAT is sent ONLY to api.github.com, not across the redirect to codeload
req.add_unredirected_header("Authorization", f"Bearer {TOKEN}")
req.add_unredirected_header("Accept", "application/vnd.github+json")
req.add_unredirected_header("X-GitHub-Api-Version", "2022-11-28")

fd, tmp_tar = tempfile.mkstemp(suffix=".tar.gz")
os.close(fd)

try:
    with urllib.request.urlopen(req, timeout=30) as resp, open(tmp_tar, "wb") as out:
        shutil.copyfileobj(resp, out)
except urllib.error.HTTPError as e:
    print(f"❌ GitHub download failed (HTTP {e.code}). Check GH_REPO, GH_PAT, and Contents: Read-only.", flush=True)
    sys.exit(1)
except Exception as e:
    print(f"❌ Network error downloading repo: {e}", flush=True)
    sys.exit(1)

# Clean folder so deleted/renamed files in forbid-live-auth disappear automatically
shutil.rmtree(APP_DIR, ignore_errors=True)
os.makedirs(APP_DIR, exist_ok=True)
app_root = os.path.realpath(APP_DIR)

with tarfile.open(tmp_tar, "r:gz") as tf:
    for member in tf.getmembers():
        if not (member.isfile() or member.isdir()):
            continue
        parts = member.name.split("/", 1)  # strip GitHub's top wrapper folder
        if len(parts) < 2 or not parts[1]:
            continue
        dest = os.path.realpath(os.path.join(app_root, parts[1]))
        if not dest.startswith(app_root + os.sep):
            continue
        if member.isdir():
            os.makedirs(dest, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = tf.extractfile(member)
            if src is not None:
                with src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)

os.remove(tmp_tar)

# Only run pip install if you edited requirements.txt in forbid-live-auth
req_path = os.path.join(APP_DIR, "requirements.txt")
if os.path.isfile(req_path):
    live_hash = hashlib.sha256(
        open(req_path, "rb").read().replace(b"\r\n", b"\n").strip()
    ).hexdigest()
    baked_hash = open(BAKED_HASH_FILE).read().strip() if os.path.isfile(BAKED_HASH_FILE) else ""
    if live_hash != baked_hash:
        print("📦 requirements.txt changed — installing updated packages...", flush=True)
        res = subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", req_path])
        if res.returncode != 0:
            print("❌ pip install failed.", flush=True)
            sys.exit(1)

entry_path = os.path.join(APP_DIR, ENTRY)
if not os.path.isfile(entry_path):
    print(f"❌ Entry file '{ENTRY}' not found in {REPO}.", flush=True)
    sys.exit(1)

os.chdir(APP_DIR)
os.execv(sys.executable, [sys.executable, entry_path])
