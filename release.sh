#!/bin/bash
# ./release.sh 설명.md : 빌드 → 시험판 릴리즈 → 실제 윈도우에서 실행 확인 → 통과하면 정식 릴리즈
set -euo pipefail
cd "$(dirname "$0")"
NOTES=${1:?릴리즈 설명 파일을 지정하세요}
[ -z "$(git status --porcelain)" ] || { echo "커밋하지 않은 변경이 있습니다"; exit 1; }
TAG=v$(sed -n 's/^VERSION = "\(.*\)".*/\1/p' src/one_dadeum.py)
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then echo "$TAG 는 이미 있습니다. VERSION을 올리세요"; exit 1; fi
# 엉뚱한 파일이 섞여 올라가지 않게 막는다
EXTRA=$(git ls-files | grep -vE '^(src|packaging|\.github)/|^(README\.md|\.gitignore|build\.sh|release\.sh)$' || true)
[ -z "$EXTRA" ] || { echo "예상하지 못한 파일이 들어 있습니다:"; echo "$EXTRA" | head; exit 1; }
./build.sh
git push origin main
git tag "$TAG" && git push origin "$TAG"
gh release create "$TAG" --verify-tag --prerelease --title "온다듬 $TAG" --notes-file "$NOTES" \
  "dist/OneDadeum-windows-$TAG.zip#윈도우용" "dist/OneDadeum-mac-$TAG.zip#맥용"
OLD=$(gh run list -w windows-test.yml -L 1 --json databaseId -q '.[0].databaseId // 0')
gh workflow run windows-test.yml --ref main -f tag="$TAG"
for _ in $(seq 20); do
  RUN=$(gh run list -w windows-test.yml -L 1 --json databaseId -q '.[0].databaseId // 0')
  [ "$RUN" != "$OLD" ] && break; sleep 2
done
[ "$RUN" != "$OLD" ] || { echo "윈도우 확인을 시작하지 못했습니다"; exit 1; }
gh run watch "$RUN" --exit-status --interval 5 >/dev/null || { gh run view "$RUN" --log-failed | tail -30; echo "윈도우 확인 실패: 시험판으로 남겨 둡니다"; exit 1; }
gh run view "$RUN" --log | grep -E '통과|이미 설치된' | grep -v 'Write-Host' || true
gh release edit "$TAG" --prerelease=false --latest
