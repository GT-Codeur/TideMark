#!/usr/bin/env bash
# Build the consumer zip and upload it to the artifact bucket.
set -euo pipefail
cd "$(dirname "$0")/.."
REGION="${AWS_REGION:-us-east-1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ARTIFACT_BUCKET="tidemark-artifacts-${ACCOUNT}-${REGION}"

rm -rf build && mkdir -p build/consumer
cp consumer/handler.py consumer/microbatch.py build/consumer/
cp -r tidemark_core build/consumer/
mkdir -p build/consumer/sql/microbatch
cp sql/microbatch/*.sql build/consumer/sql/microbatch/      # the micro-batch Lambda runs these files
find build/consumer -name "__pycache__" -prune -exec rm -rf {} +
(cd build/consumer && zip -qr ../consumer.zip .)

HASH=$(sha256sum build/consumer.zip | cut -c1-12)
KEY="consumer/consumer-${HASH}.zip"     # a new key forces CloudFormation to update the function
aws s3api head-bucket --bucket "$ARTIFACT_BUCKET" 2>/dev/null \
  || aws s3 mb "s3://${ARTIFACT_BUCKET}" --region "$REGION"
aws s3 cp build/consumer.zip "s3://${ARTIFACT_BUCKET}/${KEY}" --region "$REGION"

printf 'ARTIFACT_BUCKET=%s\nCONSUMER_CODE_KEY=%s\n' "$ARTIFACT_BUCKET" "$KEY" > build/artifact.env
echo "Packaged s3://${ARTIFACT_BUCKET}/${KEY}"
