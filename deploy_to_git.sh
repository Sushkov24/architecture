#!/usr/bin/env bash
set -euo pipefail

REMOTE_URL="${1:-}"

if [ ! -d .git ]; then
  git init
fi

if [ ! -f .gitignore ]; then
  cat <<'EOF' > .gitignore
__pycache__/
*.pyc
.env
venv/
.venv/
EOF
fi

git add .

git commit -m "feat: initial implementation of Content Service with S3 integration and Docker" || true

if [ -n "$REMOTE_URL" ]; then
  if git remote get-url origin >/dev/null 2>&1; then
    git remote set-url origin "$REMOTE_URL"
  else
    git remote add origin "$REMOTE_URL"
  fi

  git branch -M main
  git push -u origin main
else
  echo "Remote URL is not provided."
  echo "Usage: ./deploy_to_git.sh <REMOTE_URL>"
fi
