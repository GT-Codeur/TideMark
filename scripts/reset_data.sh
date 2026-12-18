#!/usr/bin/env bash
# Empty raw/, errors/, staging/ and the dead-letter queue between two test runs (stack stays up).
set -euo pipefail
REGION="${AWS_REGION:-us-east-1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
DATA_BUCKET="tidemark-data-${ACCOUNT}-${REGION}"
for p in raw errors staging; do aws s3 rm "s3://${DATA_BUCKET}/${p}/" --recursive --quiet --region "$REGION"; done
QUEUE_URL=$(aws sqs get-queue-url --queue-name tidemark-dlq --region "$REGION" --query QueueUrl --output text)
aws sqs purge-queue --queue-url "$QUEUE_URL" --region "$REGION"
echo "raw/, errors/, staging/ emptied and dead-letter queue purged (a purge can take up to 60 s)"
