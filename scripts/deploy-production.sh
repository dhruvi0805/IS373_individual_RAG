#!/usr/bin/env bash
set -euo pipefail

sha=${1:?Expected a commit SHA}
[[ $sha =~ ^[0-9a-f]{40}$ ]] || exit 2
state=$HOME/dopamenu-deploy
origin=https://dopamenu.dhruvi.live
mkdir -p "$state/releases"
exec 9>"$state/deploy.lock"
flock -w 900 9

git -C "$state/repo.git" fetch --no-tags origin +refs/heads/main:refs/heads/main
main=$(git -C "$state/repo.git" rev-parse refs/heads/main)
if [[ $sha != "$main" ]]; then
    echo "Skipping $sha because main now points to $main."
    exit 0
fi

previous=$(cat "$state/current")
[[ $previous =~ ^[0-9a-f]{40}$ ]] || exit 2
if [[ $previous == "$sha" ]]; then
    echo "$sha is already deployed."
    exit 0
fi

compose() {
    local directory=$state/releases/$1
    local -a env_file=()
    shift
    if [[ -f $state/production.env ]]; then
        env_file=(--env-file "$state/production.env")
    fi
    docker compose --project-name dopamenu --project-directory "$directory" \
        "${env_file[@]}" \
        -f "$directory/compose.yaml" -f "$directory/compose.droplet.yaml" \
        -f "$directory/deploy-image.yaml" "$@"
}

wait_for_site() {
    local attempt
    for attempt in {1..30}; do
        if curl -fsS --max-time 5 "$origin/" -o /dev/null &&
           curl -fsS --max-time 5 "$origin/$1" -o /dev/null; then
            return 0
        fi
        sleep 3
    done
    return 1
}

docker image inspect "dopamenu-release:$previous" >/dev/null
compose "$previous" config --quiet

release=$state/releases/$sha
mkdir -p "$release"
git -C "$state/repo.git" archive "$sha" | tar -x -C "$release"
printf 'services:\n  app:\n    image: dopamenu-release:%s\n' "$sha" > "$release/deploy-image.yaml"
compose "$sha" config --quiet
compose "$sha" build app

rollback() {
    local status=$?
    trap - EXIT HUP INT TERM
    if (( status != 0 )); then
        echo "Deployment failed. Restoring $previous." >&2
        if ! compose "$previous" up -d --no-build --pull never app || ! wait_for_site import; then
            echo "Rollback failed. Check the droplet's Compose logs." >&2
        fi
    fi
    exit "$status"
}

trap rollback EXIT
trap 'exit 1' HUP INT TERM
compose "$sha" up -d --no-build app
wait_for_site health
(
    cd "$release"
    python3 check.py --url "$origin"
)
printf '%s\n' "$sha" > "$state/current.next"
mv "$state/current.next" "$state/current"
trap - EXIT HUP INT TERM
echo "Deployed and verified $sha."
