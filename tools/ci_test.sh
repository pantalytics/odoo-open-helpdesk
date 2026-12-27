#!/usr/bin/env bash
# Install pan_helpdesk and its bridges to other apps in a fresh database and
# run their tests, together with the tests of the OCA modules they build on.
#
# Default: the official Odoo image, Docker only (CI and laptops).
# ODOO_SRC=/path/to/odoo ODOO_PYTHON=/path/to/python: a local Odoo instead,
#   against the Postgres in DB_HOST/DB_USER/DB_PASSWORD (default localhost,
#   odoo, odoo). For a cloud session without Docker.
# OCA_HELPDESK: a checkout of OCA/helpdesk to use instead of cloning one.
# OCA_HELPDESK_REF: the branch or commit to clone (default the series).
# OCA_TIMESHEET, OCA_FIELD_SERVICE and their _REF: the same for those two.
# ODOO_IMAGE / PG_IMAGE override the images (e.g. a registry mirror).
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
series="$(python3 -c "import ast;print('.'.join(ast.literal_eval(open('$here/pan_helpdesk/__manifest__.py').read())['version'].split('.')[:2]))")"
work="$(mktemp -d)"
log="$work/odoo.log"
net="pan-helpdesk-ci-$$"
cleanup() {
  docker rm -f "$net-db" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

local_path=""
image_path=""
volumes=()
for repo in helpdesk timesheet field-service; do
  name="$(tr a-z- A-Z_ <<<"$repo")"
  given="OCA_$name"
  ref="OCA_${name}_REF"
  oca="${!given:-}"
  if [[ -z "$oca" ]]; then
    oca="$work/oca-$repo"
    git init -q "$oca"
    git -C "$oca" fetch -q --depth 1 "https://github.com/OCA/$repo" "${!ref:-$series}"
    git -C "$oca" checkout -q FETCH_HEAD
  fi
  echo "OCA/$repo at $(git -C "$oca" rev-parse HEAD 2>/dev/null || echo unknown)"
  local_path+="$oca,"
  image_path+="/mnt/oca-$repo,"
  volumes+=(-v "$oca:/mnt/oca-$repo:ro")
done

tags="/pan_helpdesk,/helpdesk_mgmt,/helpdesk_mgmt_sla,/helpdesk_mgmt_merge,/helpdesk_mgmt_rating,/helpdesk_ticket_close_inactive,/helpdesk_ticket_partner_response"
modules="pan_helpdesk"
# The bridges to other apps. One per line, so that two branches merge.
for bridge in \
  pan_helpdesk_account \
  pan_helpdesk_crm \
  pan_helpdesk_fieldservice \
  pan_helpdesk_forum \
  pan_helpdesk_livechat \
  pan_helpdesk_loyalty \
  pan_helpdesk_project \
  pan_helpdesk_repair \
  pan_helpdesk_slides \
  pan_helpdesk_sms \
  pan_helpdesk_stock \
  pan_helpdesk_timesheet \
  pan_helpdesk_website \
; do
  modules+=",$bridge"
  tags+=",/$bridge"
done
# The OCA modules under them.
for module in crm fieldservice project timesheet timesheet_sale; do
  tags+=",/helpdesk_mgmt_$module"
done
odoo_args=(-i "$modules" --test-enable --test-tags="$tags" --stop-after-init --log-level=test)

if [[ -n "${ODOO_SRC:-}" ]]; then
  db="helpdesk_ci_$$"
  "${ODOO_PYTHON:-python3}" "$ODOO_SRC/odoo-bin" -d "$db" \
    --db_host="${DB_HOST:-localhost}" --db_user="${DB_USER:-odoo}" --db_password="${DB_PASSWORD:-odoo}" \
    --addons-path="$ODOO_SRC/addons,$local_path$here" --http-port="${HTTP_PORT:-18569}" \
    "${odoo_args[@]}" 2>&1 | tee "$log"
  PGPASSWORD="${DB_PASSWORD:-odoo}" dropdb -h "${DB_HOST:-localhost}" -U "${DB_USER:-odoo}" --if-exists "$db" || true
else
  odoo_image="${ODOO_IMAGE:-odoo:$series}"
  pg_image="${PG_IMAGE:-postgres:16}"
  docker network create "$net" >/dev/null
  docker run -d --name "$net-db" --network "$net" \
    -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres "$pg_image" >/dev/null
  for _ in $(seq 1 30); do docker exec "$net-db" pg_isready -U odoo >/dev/null 2>&1 && break; sleep 1; done
  # The image's entrypoint takes the database from HOST / USER / PASSWORD.
  docker run --rm --network "$net" -v "$here:/mnt/extra-addons:ro" "${volumes[@]}" \
    -e HOST="$net-db" -e USER=odoo -e PASSWORD=odoo "$odoo_image" \
    odoo -d ci \
    --addons-path=/usr/lib/python3/dist-packages/odoo/addons,$image_path/mnt/extra-addons \
    "${odoo_args[@]}" 2>&1 | tee "$log"
fi

summary="$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$log" | tail -1 || true)"
echo "summary: ${summary:-none}"
[[ -n "$summary" ]] || { echo "No test summary: the tests did not run."; exit 1; }
[[ "$summary" =~ \ 0\ failed,\ 0\ error ]] || exit 1
[[ ! "$summary" =~ of\ 0\ tests ]] || { echo "Zero tests ran."; exit 1; }
for module in ${modules//,/ }; do
  grep -q "addons.$module.tests" "$log" || { echo "$module's own tests did not run."; exit 1; }
done
