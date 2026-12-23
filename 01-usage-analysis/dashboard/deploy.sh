#!/usr/bin/env bash
# 開発環境（fr-dev-age）の Cloud Run へデプロイする。本番環境では使わない。
# 使い方: ./deploy.sh [build|sa|deploy|all]   （既定: all）
# 事前に `gcloud auth login` と、Artifact Registry・Cloud Run・IAM の権限が必要。
set -euo pipefail

PROJECT="${PROJECT:-fr-dev-age}"
REGION="${REGION:-asia-northeast1}"
SERVICE="${SERVICE:-cpp-usage-dashboard}"
REPO="${REPO:-cpp-dashboard}"
SA_NAME="${SA_NAME:-cpp-dashboard-run}"
SA="${SA_NAME}@${PROJECT}.iam.gserviceaccount.com"
USAGE_RATE_TABLE="${USAGE_RATE_TABLE:-fr-dev-age.dev_tdse_cpp_retrospective.usage_rate}"
IMAGE="${IMAGE:-${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/${SERVICE}:$(date +%Y%m%d-%H%M%S)}"

# 実行SAに最小権限を付与する（データセット単位の読み取り + ジョブ実行）
setup_sa() {
  gcloud iam service-accounts describe "$SA" --project "$PROJECT" >/dev/null 2>&1 \
    || gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT" \
         --display-name "CPP dashboard runtime"
  gcloud projects add-iam-policy-binding "$PROJECT" \
    --member "serviceAccount:${SA}" --role roles/bigquery.jobUser --condition=None >/dev/null
  echo "データセットへの roles/bigquery.dataViewer 付与は、下記を手動で実行する:"
  echo "  bq add-iam-policy-binding --member=serviceAccount:${SA} --role=roles/bigquery.dataViewer ${PROJECT}:dev_tdse_cpp_retrospective"
}

build_image() {
  gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT" >/dev/null 2>&1 \
    || gcloud artifacts repositories create "$REPO" --repository-format docker \
         --location "$REGION" --project "$PROJECT"
  gcloud builds submit . --tag "$IMAGE" --project "$PROJECT"
}

# 認証必須（--no-allow-unauthenticated）。匿名公開しない。
deploy_service() {
  gcloud run deploy "$SERVICE" \
    --image "$IMAGE" \
    --project "$PROJECT" --region "$REGION" \
    --service-account "$SA" \
    --no-allow-unauthenticated \
    --memory 1Gi --cpu 1 \
    --min-instances 0 --max-instances 2 \
    --set-env-vars "DATA_SOURCE=bigquery,GCP_PROJECT=${PROJECT},USAGE_RATE_TABLE=${USAGE_RATE_TABLE}"
  echo "閲覧者への許可（社内ユーザー/グループ）:"
  echo "  gcloud run services add-iam-policy-binding ${SERVICE} --region ${REGION} --project ${PROJECT} --member=group:<社内グループ> --role=roles/run.invoker"
}

case "${1:-all}" in
  sa) setup_sa ;;
  build) build_image ;;
  deploy) deploy_service ;;
  all) setup_sa; build_image; deploy_service ;;
  *) echo "usage: $0 [build|sa|deploy|all]"; exit 1 ;;
esac
