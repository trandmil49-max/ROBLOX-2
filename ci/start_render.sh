#!/bin/bash
# commit the job files to the `state` branch, then start the render workflow
set -e
JOB="$1"; CHAT="$2"
git add -f "jobs/$JOB"
git -c user.name=bot -c user.email=bot@users.noreply.github.com commit -qm "job $JOB" 
git push -q origin HEAD:state
gh workflow run render.yml -R "$GITHUB_REPOSITORY" -f job="$JOB" -f chat="$CHAT"
