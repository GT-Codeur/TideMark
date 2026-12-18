#!/usr/bin/env bash
# Deploy (create or update) the stack.  Usage: scripts/deploy.sh infra/params-learner-lab.json
set -euo pipefail
cd "$(dirname "$0")/.."
PARAMS_FILE="${1:?usage: scripts/deploy.sh infra/params-learner-lab.json}"
REGION="${AWS_REGION:-us-east-1}"
STACK="${STACK_NAME:-tidemark}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
# shellcheck disable=SC1091
source build/artifact.env        # written by scripts/package.sh
if ! aws s3api head-object --bucket "$ARTIFACT_BUCKET" --key "$CONSUMER_CODE_KEY" --region "$REGION" >/dev/null 2>&1; then
  echo "STOP: s3://${ARTIFACT_BUCKET}/${CONSUMER_CODE_KEY} does not exist."
  echo "Run scripts/package.sh first (teardown.sh deletes the artifact bucket)."
  exit 1
fi

# Convert the parameter file to Key=Value pairs and fill in the account id (never stored in Git).
OVERRIDES=$(python3 -c '
import json, sys
params = json.load(open(sys.argv[1]))
print(" ".join("%s=%s" % (p["ParameterKey"], p["ParameterValue"].replace("${ACCOUNT_ID}", sys.argv[2])) for p in params))
' "$PARAMS_FILE" "$ACCOUNT")

# shellcheck disable=SC2086
aws cloudformation deploy --region "$REGION" --stack-name "$STACK" \
  --template-file infra/template.yaml \
  --capabilities CAPABILITY_NAMED_IAM \
  --no-fail-on-empty-changeset \
  --parameter-overrides $OVERRIDES ArtifactBucket="$ARTIFACT_BUCKET" ConsumerCodeKey="$CONSUMER_CODE_KEY"

aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" \
  --query "Stacks[0].Outputs" --output table
