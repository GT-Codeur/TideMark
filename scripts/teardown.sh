#!/usr/bin/env bash
# Delete everything the project created, then prove that no stream is left.
set -uo pipefail
cd "$(dirname "$0")/.."
REGION="${AWS_REGION:-us-east-1}"
STACK="${STACK_NAME:-tidemark}"

# 0. Can we still act? (After a lab session ends, its credentials get an explicit deny.)
if ! ACCOUNT=$(aws sts get-caller-identity --query Account --output text 2>&1); then
  echo "STOP: no valid AWS credentials ($ACCOUNT)"; exit 1
fi
STACK_EXISTS=yes
if ! OUT=$(aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" 2>&1); then
  if grep -q "does not exist" <<<"$OUT"; then
    STACK_EXISTS=no
  else
    echo "STOP: cannot reach CloudFormation with these credentials:"
    echo "$OUT"
    echo "If the message mentions voc-cancel-cred, the lab session has ended:"
    echo "start a new session, copy the new credentials, export AWS_PROFILE, run this again."
    exit 1
  fi
fi
DATA_BUCKET="tidemark-data-${ACCOUNT}-${REGION}"
ARTIFACT_BUCKET="tidemark-artifacts-${ACCOUNT}-${REGION}"

echo "1/4 Emptying ${DATA_BUCKET} (CloudFormation cannot delete a bucket that is not empty)"
aws s3 rm "s3://${DATA_BUCKET}" --recursive --region "$REGION" --quiet 2>/dev/null || echo "    (bucket already gone)"

if [ "$STACK_EXISTS" = yes ]; then
  echo "2/4 Deleting stack ${STACK} (stream, Lambda, queue, topic, alarms, Glue database and its tables, workgroup)"
  aws cloudformation delete-stack --region "$REGION" --stack-name "$STACK"
  if aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name "$STACK"; then
    echo "    stack deleted"
  else
    echo "    WARNING: deletion did not complete: open CloudFormation > ${STACK} > Events"; exit 1
  fi
else
  echo "2/4 Stack ${STACK} does not exist: nothing to delete"
fi

echo "3/4 Deleting artifact bucket ${ARTIFACT_BUCKET}"
aws s3 rb "s3://${ARTIFACT_BUCKET}" --force --region "$REGION" >/dev/null 2>&1 || echo "    (bucket already gone)"

echo "4/4 Kinesis streams still in ${REGION} (must be empty):"
aws kinesis list-streams --region "$REGION" --query StreamNames --output text
