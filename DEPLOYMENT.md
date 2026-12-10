# Dopamenu production deployment

GitHub Actions deploys to the existing DigitalOcean droplet on pushes to `main`, including PR merges. Other branches, tags, and unmerged PRs do not trigger this workflow. The server serializes deployments, and a queued run skips its commit if `main` has already moved on.

## One-time setup before merging the workflow

1. Create a deployment SSH key and authorize its public key for the droplet account that manages the `dopamenu` Compose project. The account needs noninteractive Docker access and the droplet needs Git, Bash, `flock`, Curl, Python 3, and Docker Compose. Docker access grants elevated privileges on the host.
2. Create a GitHub Actions environment named `production` and restrict its deployment branches to `main`. Set environment variables `DOPAMENU_DEPLOY_HOST` and `DOPAMENU_DEPLOY_USER`. Set secrets `DOPAMENU_DEPLOY_KEY` to the private key and `DOPAMENU_KNOWN_HOSTS` to the droplet's SSH known-hosts entry. Verify the host key against the droplet console before saving it.
3. On the droplet, as the deployment account, seed the rollback state with the **verified commit currently serving production**. These commands record the existing app image and Compose files. Identify the running commit from the last manual deployment before running them.

   ```bash
   set -euo pipefail
   state="$HOME/dopamenu-deploy"
   current_sha='REPLACE_WITH_CURRENT_PRODUCTION_SHA'
   [[ $current_sha =~ ^[0-9a-f]{40}$ ]]
   mkdir -p "$state/releases/$current_sha"
   git clone --bare https://github.com/dhruvi0805/IS373_individual_RAG.git "$state/repo.git"
   git -C "$state/repo.git" archive "$current_sha" |
       tar -x -C "$state/releases/$current_sha"
   container=$(docker ps --filter label=com.docker.compose.project=dopamenu \
       --filter label=com.docker.compose.service=app --format '{{.ID}}')
   docker image tag "$(docker inspect --format '{{.Image}}' "$container")" \
       "dopamenu-release:$current_sha"
   printf 'services:\n  app:\n    image: dopamenu-release:%s\n' "$current_sha" \
       > "$state/releases/$current_sha/deploy-image.yaml"
   printf '%s\n' "$current_sha" > "$state/current"
   ```

   If the existing deployment uses a custom Compose `.env`, place a copy at `$HOME/dopamenu-deploy/production.env`. Keep it on the droplet.

4. Merge the workflow into `main` and check the **Deploy Dopamenu** run in GitHub Actions. Verify the public site reflects the change. Push a feature branch and confirm there is no production run.

## Check or recover a deployment

The Actions log records the deployed SHA after the homepage, `/health`, and hosted RAG check pass. On the droplet, `$HOME/dopamenu-deploy/current` records the last verified SHA. The workflow keeps the existing Compose project and its named volumes.

A build failure leaves the serving app in place. If startup or verification fails during rollout, the job attempts to restore the previous app image and Compose configuration and exits with failure. Keep the tagged image and release files for the current verified SHA available on the droplet. For a manual rollback after a successful release, revert the change on `main` to trigger a new deployment. For a transient failure, rerun the Actions job while its commit is still the tip of `main`.
