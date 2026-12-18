#!/usr/bin/env bash
set -euo pipefail

# Run from Linux/WSL or Git Bash. State and logs belong outside the checkout.
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_root=$(cd -- "$script_dir/../../.." && pwd)
e2e_dir=$(cd -- "$script_dir/.." && pwd)
state_dir=${METASFRESH_E2E_STATE_DIR:?Set METASFRESH_E2E_STATE_DIR to a private directory outside the checkout}
legacy_revision=907c5b23abcdd0638eda6df3d54614c5c4f5ac4f
source_revision=$(git -C "$repo_root" rev-parse --verify --end-of-options "${METASFRESH_E2E_SOURCE_REVISION:-HEAD}^{commit}")
# E2E-only commits can reuse a pinned application build. Never identify changed
# application/build inputs as the pinned revision.
git -C "$repo_root" diff --quiet "$source_revision" HEAD -- . ':(exclude)e2e/testrigor' || {
    echo 'Pinned source differs from this checkout outside e2e/testrigor; use its checkout.' >&2
    exit 1
}
image_tag="e2e-${source_revision:0:11}"
mkdir -p -- "$state_dir"
state_dir=$(cd -- "$state_dir" && pwd)
umask 077
if [[ ! -e "$state_dir/installation-id" ]]; then
    installation_id=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \r\n')
    (set -o noclobber; printf '%s\n' "$installation_id" > "$state_dir/installation-id") || true
fi
installation_id=$(cat "$state_dir/installation-id")
[[ "$installation_id" =~ ^[0-9a-f]{32}$ ]] || { echo 'Invalid installation identity' >&2; exit 1; }
project="metasfresh-testrigor-$installation_id"
export TESTRIGOR_E2E_INSTALLATION_ID="$installation_id" TESTRIGOR_E2E_SOURCE_REVISION="$source_revision"
case "$state_dir/" in "$repo_root/"*) echo 'State directory must be outside the checkout' >&2; exit 2;; esac

# Native Windows Compose needs Windows paths for interpolated bind mounts.
export TESTRIGOR_E2E_DIR="$e2e_dir"
if command -v cygpath >/dev/null 2>&1; then
    TESTRIGOR_E2E_DIR=$(cygpath -m "$e2e_dir")
fi
export mfregistry=metasfresh mfversion="$image_tag" dbqualifier=local
compose=(docker compose --project-name "$project"
    -f "$repo_root/docker-builds/e2e-tests/compose.yml"
    -f "$e2e_dir/compose.local.yml" --profile frontend)

dc() { "${compose[@]}" "$@"; }
baseline_file="$state_dir/baseline-$source_revision.pgdump"
check_source() {
    [[ -f "$state_dir/deployment-source" && $(cat "$state_dir/deployment-source") == "$source_revision" ]] || {
        echo 'Deployment source receipt is missing or differs from this checkout.' >&2
        return 1
    }
}
check_baseline() {
    [[ -s "$baseline_file" && -s "$baseline_file.sha256" ]] || {
        echo 'No verified baseline exists; take a snapshot before creating test data.' >&2
        return 1
    }
    local expected actual
    expected=$(cat "$baseline_file.sha256")
    [[ "$expected" =~ ^[0-9a-f]{64}$ ]] || { echo 'Invalid baseline digest receipt' >&2; return 1; }
    actual=$(sha256sum -- "$baseline_file")
    [[ "${actual%% *}" == "$expected" ]] || { echo 'Baseline digest mismatch' >&2; return 1; }
}
check_owner() {
    local id owner ids
    owned_resources=0
    ids=$(dc ps --all --quiet) || return 1
    while IFS= read -r id; do
        id=${id//$'\r'/}
        [[ -z "$id" ]] && continue
        owner=$(docker inspect --format '{{ index .Config.Labels "org.metasfresh.testrigor-e2e.owner" }}|{{ index .Config.Labels "org.metasfresh.testrigor-e2e.installation" }}|{{ index .Config.Labels "org.metasfresh.testrigor-e2e.source" }}' "$id")
        owner=${owner//$'\r'/}
        [[ "$owner" == "installer|$installation_id|$source_revision" ]] || { echo "Refusing to change another installation/source container $id" >&2; return 1; }
        owned_resources=$((owned_resources + 1))
    done <<< "$ids"
    local volume="${project}_testrigor-db"
    local listed
    listed=$(docker volume ls --filter "name=^${volume}$" --format '{{.Name}}') || return 1
    listed=${listed//$'\r'/}
    [[ -z "$listed" || "$listed" == "$volume" ]] || { echo 'Unexpected volume ownership inventory' >&2; return 1; }
    if [[ -n "$listed" ]]; then
        owner=$(docker volume inspect --format '{{ index .Labels "org.metasfresh.testrigor-e2e.owner" }}|{{ index .Labels "org.metasfresh.testrigor-e2e.installation" }}|{{ index .Labels "org.metasfresh.testrigor-e2e.source" }}' "$volume")
        owner=${owner//$'\r'/}
        [[ "$owner" == "installer|$installation_id|$source_revision" ]] || { echo "Refusing to change another installation/source volume $volume" >&2; return 1; }
        owned_resources=$((owned_resources + 1))
    fi
}
build_image() {
    local name=$1
    shift
    local log="$state_dir/$(date -u +%Y%m%dT%H%M%SZ)-$name.log"
    set +e
    docker build --progress=plain "$@" 2>&1 | tee "$log"
    local result=${PIPESTATUS[0]}
    set -e
    printf '%s\n' "$result" > "$log.exit"
    return "$result"
}
build() {
    check_owner
    git -C "$repo_root" diff --quiet HEAD -- backend frontend misc docker-builds || {
        echo 'Application/build inputs have uncommitted tracked changes; use an isolated clean source checkout.' >&2
        return 1
    }
    [[ -z $(git -C "$repo_root" ls-files --others --exclude-standard -- backend frontend misc docker-builds) ]] || {
        echo 'Application/build inputs contain untracked files; preserve them and use an isolated checkout.' >&2
        return 1
    }
    # Preserve existing developer metadata; these files are ignored by the repo.
    local metadata="$repo_root/docker-builds/metadata"
    if [[ -e "$metadata/build-info.properties" || -e "$metadata/git.properties" ]]; then
        [[ -f "$state_dir/metadata-source" && $(cat "$state_dir/metadata-source") == "$source_revision" ]] || {
            echo 'Existing build metadata is not owned by this installer; preserve it and use an isolated checkout.' >&2
            return 1
        }
    else
        local version
        mkdir -p -- "$metadata"
        version=$(tr -d '\r\n' < "$repo_root/docker-builds/version.info")
        printf 'build.name=local-e2e-source\nbuild.version=%s.3-e2e.%s\nbuild.number=%s\n' \
            "$version" "$(date -u +%Y%m%d%H%M)" "$(date -u +%s)" > "$metadata/build-info.properties"
        printf 'git.remote.origin.url=https://github.com/metasfresh/metasfresh.git\ngit.commit.id=%s\n' \
            "$source_revision" > "$metadata/git.properties"
        printf '%s\n' "$source_revision" > "$state_dir/metadata-source"
    fi
    build_image common -f "$repo_root/docker-builds/Dockerfile.common" \
        --secret "id=mvn-settings,src=$repo_root/misc/dev-support/maven/settings.xml" \
        -t "metasfresh/metas-mvn-common:$image_tag" "$repo_root"
    local legacy="$state_dir/legacy-maven-$legacy_revision"
    if [[ ! -d "$legacy/.git" ]]; then
        git clone --no-checkout https://github.com/metasfresh/metasfresh-maven-repo.git "$legacy"
        git -C "$legacy" checkout --detach "$legacy_revision"
    fi
    [[ $(git -C "$legacy" rev-parse HEAD) == "$legacy_revision" ]]
    git -C "$legacy" diff --exit-code HEAD -- repository
    [[ -z $(git -C "$legacy" ls-files --others -- repository) ]] || {
        echo 'Legacy build context contains extra files; preserve it and use clean state.' >&2
        return 1
    }
    build_image legacy -f "$script_dir/Dockerfile.legacy-maven" \
        --build-arg "COMMON_IMAGE=metasfresh/metas-mvn-common:$image_tag" \
        -t "metasfresh/metas-mvn-common:$image_tag-legacy" "$legacy/repository"
    build_image backend -f "$repo_root/docker-builds/Dockerfile.backend" \
        --build-arg REGISTRY= --build-arg "REFNAME=$image_tag-legacy" \
        --secret "id=mvn-settings,src=$repo_root/misc/dev-support/maven/settings.xml" \
        -t "metasfresh/metas-mvn-backend:$image_tag" "$repo_root"
    local component
    for component in app api; do
        build_image "$component" -f "$repo_root/docker-builds/Dockerfile.backend.$component" \
            --build-arg REGISTRY= --build-arg "REFNAME=$image_tag" \
            -t "metasfresh/metas-$component:$image_tag" "$repo_root"
    done
    build_image frontend -f "$repo_root/docker-builds/Dockerfile.frontend" \
        -t "metasfresh/metas-frontend:$image_tag" "$repo_root"
    build_image db-init -f "$repo_root/docker-builds/Dockerfile.db-init" \
        -t "metasfresh/metas-db:$image_tag" "$repo_root"
    build_image db-preloaded -f "$repo_root/docker-builds/Dockerfile.db-preloaded" \
        --build-arg REGISTRY= --build-arg "REFNAME=$image_tag" \
        -t "metasfresh/metas-db:$image_tag-preloaded" "$repo_root"
    # The upstream wrapper supplies the runtime locales and postgres command.
    build_image db-runtime -f "$repo_root/docker-builds/db/init-preloaded/db/Dockerfile" \
        --build-arg mfregistry=metasfresh --build-arg "mfversion=$image_tag" --build-arg dbqualifier=preloaded \
        -t "metasfresh/metas-db:$image_tag-local" "$repo_root"
    build_image migration -f "$script_dir/Dockerfile.migration" \
        --build-arg "BACKEND_IMAGE=metasfresh/metas-mvn-backend:$image_tag" \
        -t "metasfresh/metas-db-migration-tool:$image_tag" "$repo_root"
}
up() {
    dc config --quiet
    check_owner
    if [[ -f "$state_dir/deployment-source" ]]; then
        [[ $(cat "$state_dir/deployment-source") == "$source_revision" ]] || {
            echo 'Existing deployment uses another source revision; use its checkout or explicitly reset it.' >&2
            return 1
        }
    fi
    # Record identity before a failed/partial startup can leave persistent data.
    printf '%s\n' "$source_revision" > "$state_dir/deployment-source"
    dc up --detach --wait --wait-timeout 600 db
    dc --profile bootstrap run --rm migration
    # Targeted `up webui` omits search: it isn't a dependency in the base file.
    dc up --detach --wait --wait-timeout 900 webui search
    dc exec -T webui curl --fail --silent http://localhost/ >/dev/null
    dc exec -T webapi curl --fail --silent http://localhost:8080/health
    dc exec -T app curl --fail --silent http://localhost:8282/health
    printf '\nLocal frontend: http://localhost:18300/login\nSource: %s\n' "$source_revision"
}
snapshot() {
    check_owner
    check_source
    if [[ -e "$baseline_file" ]]; then
        check_baseline
        echo 'Keeping the existing verified baseline.'
        return
    fi
    local partial="$baseline_file.$(date -u +%Y%m%dT%H%M%SZ).partial"
    # Bash redirection preserves binary archives on Linux and Git Bash.
    dc exec -T db pg_dump -U metasfresh -d metasfresh -Fc > "$partial"
    dc exec -T db pg_restore --list < "$partial" > "$partial.list"
    [[ -s "$partial" ]]
    mv -- "$partial" "$baseline_file"
    local digest
    digest=$(sha256sum -- "$baseline_file")
    printf '%s\n' "${digest%% *}" > "$baseline_file.sha256"
    echo 'Saved the private synthetic database baseline. Do not publish it.'
}
restore() {
    check_owner
    check_source
    check_baseline
    # Quiesce both JVMs before replacing their database state, then restart them
    # with empty caches. Remove only this project's disposable search state.
    dc stop webui webapi app
    # Recreate the isolated database: object-level --clean leaves objects absent
    # from the snapshot behind, and those can prevent its schemas being dropped.
    # Connect to postgres so pg_restore can replace metasfresh from the archive.
    dc exec -T db pg_restore --clean --if-exists --create --exit-on-error --no-owner \
        -U metasfresh -d postgres < "$baseline_file"
    dc rm --stop --force --volumes search
    up
}

case "${1:-install}" in
    install) build; up;;
    build) build;;
    up) up;;
    status) dc ps --all;;
    logs) dc logs --tail 100;;
    restart) check_owner; check_source; dc restart app webapi webui; up;;
    snapshot) snapshot;;
    restore) restore;;
    reset)
        check_owner
        if [[ "$owned_resources" -eq 0 ]]; then
            echo 'No installation resources exist; nothing to remove.'
        else
            check_source
            echo 'Removing this isolated test stack and its synthetic database; images and private evidence are retained.'
            dc down --volumes
        fi
        # Preserve source/provenance receipts; a reset does not select a new revision.
        ;;
    *) echo 'Usage: install-metasfresh.sh [install|build|up|status|logs|restart|snapshot|restore|reset]' >&2; exit 2;;
esac
