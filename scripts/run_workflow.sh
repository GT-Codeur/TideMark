#!/usr/bin/env bash
# Start a Step Functions workflow and wait for it to finish.
#   scripts/run_workflow.sh microbatch     (staging -> Iceberg)
#   scripts/run_workflow.sh maintenance    (OPTIMIZE + VACUUM)
set -euo pipefail
REGION="${AWS_REGION:-us-east-1}"
NAME="${1:?usage: scripts/run_workflow.sh microbatch|maintenance}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:states:${REGION}:${ACCOUNT}:stateMachine:tidemark-${NAME}"
EXEC=$(aws stepfunctions start-execution --state-machine-arn "$ARN" --region "$REGION" --query executionArn --output text)
echo "started $NAME: $EXEC"
while true; do
  STATUS=$(aws stepfunctions describe-execution --execution-arn "$EXEC" --region "$REGION" --query status --output text)
  [ "$STATUS" != "RUNNING" ] && break
  printf "."; sleep 5
done
echo; echo "status: $STATUS   (finished $(date -u +%Y-%m-%dT%H:%M:%SZ))"
aws stepfunctions describe-execution --execution-arn "$EXEC" --region "$REGION" --query output --output text \
  | python3 -c 'import json,sys; o=sys.stdin.read().strip(); d=json.loads(o) if o and o!="None" else {}; d.pop("steps",None) if isinstance(d,dict) else None; print(json.dumps(d, indent=1)[:1500])'
[ "$STATUS" = "SUCCEEDED" ]
