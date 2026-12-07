# Observability and incident runbook

Use the Administration > Observability console to confirm the affected dependency,
correlated trace, and first failing operation. Never copy raw prompts, credentials, tool
arguments, or document content into an incident ticket.

## Model provider outage or rate limit

1. Confirm the provider error-rate alert and inspect sanitized model trace status codes.
2. Verify the configured provider and active model configuration.
3. Check provider service health and account rate limits outside EnterpriseMind.
4. Retry only after the provider recovers. Do not silently substitute an unapproved model.

## PostgreSQL outage

1. Treat a failed readiness database check as critical.
2. Stop write traffic and verify network, credentials, storage, and PostgreSQL health.
3. Restore PostgreSQL before resuming workflows; durable execution state depends on it.
4. Run readiness and a bounded database query after recovery.

## Redis outage

1. Confirm the Redis readiness warning.
2. Verify network and Redis health.
3. EnterpriseMind may continue with its durable PostgreSQL memory fallback, but latency can
   increase. Restore Redis and confirm the warning clears.

## Stuck workflow

1. Open the correlated workflow trace and identify the current node and latest checkpoint.
2. Check for pending approval, tool timeout, or model-provider failure.
3. Resume from the durable checkpoint only after the dependency recovers.
4. Cancel the workflow if its business request is no longer valid.

## Failed ingestion

1. Check the document processing state and the related trace.
2. Verify file type, parser limits, embedding provider availability, and database health.
3. Correct the source issue and retry the failed document. Do not bypass validation.

## Embedding or vector mismatch

1. Compare the configured embedding model and dimension with stored collection metadata.
2. Do not query or append vectors with a different dimension.
3. Re-index affected content into a versioned collection using the approved model.
4. Validate retrieval quality before switching active traffic.
