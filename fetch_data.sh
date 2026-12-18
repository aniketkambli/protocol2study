#!/usr/bin/env bash
# Download the sample protocols and their registry records from ClinicalTrials.gov.
set -euo pipefail
cd "$(dirname "$0")/data"
mkdir -p protocols registry
while IFS=, read -r nct file; do
  [ -f "protocols/$nct.pdf" ] || curl -sSfL -o "protocols/$nct.pdf" "https://cdn.clinicaltrials.gov/large-docs/${nct: -2}/$nct/$file"
  [ -f "registry/$nct.json" ] || curl -sSfL -o "registry/$nct.json" "https://clinicaltrials.gov/api/v2/studies/$nct?fields=protocolSection"
  sleep 1
done < samples.csv
