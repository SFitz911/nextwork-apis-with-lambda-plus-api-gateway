#!/usr/bin/env bash
# Real-AWS evidence: call the live API Gateway endpoint (public HTTPS URL) like the guide does.
set -u
URL=$(jq -r .invoke_url.value $TF_OUTPUTS)
aws dynamodb put-item --table-name UserData --item '{"userId":{"S":"1"},"name":{"S":"Test User"},"email":{"S":"test@example.com"}}'
sleep 5
for q in "?userId=1" "?userId=999" ""; do
  echo "\$ curl '$URL$q'"
  curl -s -w "  [HTTP %{http_code}]\n" "$URL$q"
done
