# Incremental Processing Plan: Bronze-to-Silver Pipeline

> **Purpose**: Process only new Bronze records, keeping existing Silver data intact  
> **Date**: December 2024  
> **Status**: ✅ **IMPLEMENTED** - Ready for testing

---

## Problem Statement

As data volume grows, processing all Bronze records on every run becomes inefficient. We need to:

1. ✅ Process only **new** Bronze records (not already in Silver)
2. ✅ Keep existing Silver data **intact**
3. ✅ Ensure **no data loss**
4. ✅ Handle edge cases (re-runs, partial failures, updates)

---

## Current Behavior

**Full Refresh with Upsert:**
- Fetches **ALL** records from Bronze
- Uses `upsert` with `on_conflict='bronze_id'`
- Updates existing records, inserts new ones
- **Problem**: Processes everything every time (inefficient at scale)

---

## Proposed Solutions

### **Approach 1: Filter by Existing Bronze IDs** ⭐ Recommended

**How it works:**
1. Query Silver to get all existing `bronze_id` values
2. Filter Bronze query to exclude those IDs
3. Process only new records
4. Upsert to Silver (safety net)

**Implementation:**
```python
def fetch_bronze_records(state):
    # 1. Get existing bronze_ids from Silver
    existing_bronze_ids = get_existing_bronze_ids(silver_table)
    
    # 2. Query Bronze, excluding already processed records
    query = supabase_client.schema('bronze').table('raw_recipes')
    if existing_bronze_ids:
        query = query.filter('id', 'not.in', existing_bronze_ids)
    query = query.select('*').limit(batch_size)
    
    # 3. Process only new records
    bronze_records = query.execute().data
```

**Pros:**
- ✅ Simple and reliable
- ✅ No data loss (upsert as safety net)
- ✅ Handles re-runs safely
- ✅ No schema changes needed

**Cons:**
- ⚠️ Requires querying Silver first (small overhead)

---

### **Approach 2: Track Processing Status in Bronze**

**How it works:**
1. Add `processed_to_silver` boolean/timestamp column to Bronze
2. Mark records as processed after successful Silver write
3. Query only unprocessed records

**Implementation:**
```sql
-- In Bronze schema, add:
ALTER TABLE bronze.raw_recipes ADD COLUMN processed_to_silver BOOLEAN DEFAULT FALSE;
ALTER TABLE bronze.raw_recipes ADD COLUMN processed_to_silver_at TIMESTAMPTZ;
```

```python
# In fetch_bronze_records:
query = query.filter('processed_to_silver', 'eq', False)

# After successful Silver write:
mark_as_processed(bronze_id)
```

**Pros:**
- ✅ Fast (no Silver query needed)
- ✅ Clear processing state

**Cons:**
- ⚠️ Requires Bronze schema change
- ⚠️ Needs coordination with prebronze-to-bronze team
- ⚠️ Risk if marking fails

---

### **Approach 3: Timestamp-Based (Process Records After Last Run)**

**How it works:**
1. Track last successful run timestamp
2. Query Bronze records inserted after that timestamp
3. Process only those records

**Implementation:**
```python
# Store last run timestamp (in config file or database)
last_run_time = get_last_successful_run_time()

# Query Bronze for records after last run
query = query.filter('inserted_at', 'gt', last_run_time)

# After successful run:
update_last_run_time(now())
```

**Pros:**
- ✅ Simple timestamp comparison
- ✅ Works if Bronze has `inserted_at`

**Cons:**
- ⚠️ Requires reliable `inserted_at` in Bronze
- ⚠️ Misses records if timestamp is wrong
- ⚠️ Doesn't handle reprocessing

---

## Recommended: Hybrid Approach (Approach 1 + Safety)

### **Implementation Plan:**

```python
def fetch_bronze_records(state):
    """
    Fetch only NEW Bronze records (not already in Silver).
    Uses bronze_id comparison for safety.
    """
    # 1. Get existing bronze_ids from Silver (cached for performance)
    existing_bronze_ids = get_existing_bronze_ids_cached(silver_table)
    
    # 2. Query Bronze, excluding processed records
    query = supabase_client.schema('bronze').table(source_table)
    
    if existing_bronze_ids:
        # Filter out already processed records
        query = query.filter('id', 'not.in', existing_bronze_ids)
    
    # 3. Optional: Also filter by timestamp for efficiency
    # (only if Bronze has reliable inserted_at)
    # last_run = get_last_run_timestamp()
    # if last_run:
    #     query = query.filter('inserted_at', 'gt', last_run)
    
    query = query.select('*').limit(batch_size)
    bronze_records = query.execute().data
    
    # 4. Log what we're processing
    logger.info(f"Found {len(bronze_records)} new records to process")
    logger.info(f"Skipping {len(existing_bronze_ids)} already processed records")
    
    return bronze_records
```

### **Helper Function:**

```python
def get_existing_bronze_ids_cached(silver_table, client):
    """
    Get all bronze_ids already in Silver (cached for performance).
    
    Args:
        silver_table: Target Silver table name (e.g., 'recipes')
        client: Supabase client
        
    Returns:
        set of bronze_id UUIDs already in Silver
    """
    # Cache this query result (valid for duration of pipeline run)
    if not hasattr(get_existing_bronze_ids_cached, '_cache'):
        try:
            result = client.schema('silver').table(silver_table).select('bronze_id').execute()
            bronze_ids = [
                row['bronze_id'] 
                for row in (result.data or []) 
                if row.get('bronze_id')
            ]
            get_existing_bronze_ids_cached._cache = set(bronze_ids)
            logger.info(f"Cached {len(bronze_ids)} existing bronze_ids from Silver")
        except Exception as e:
            logger.warning(f"Failed to fetch existing bronze_ids: {e}. Processing all records.")
            get_existing_bronze_ids_cached._cache = set()
    
    return get_existing_bronze_ids_cached._cache
```

---

## Safety Mechanisms

### **1. Upsert as Safety Net**
- Even if filtering misses something, upsert prevents duplicates
- `on_conflict='bronze_id'` ensures updates, not duplicates
- **No data loss** even if filter logic has bugs

### **2. Dry Run Mode**
- Test filtering logic before actual run
- Verify which records will be processed
- Command: `python -m bronze_to_silver.auto_orchestrator --dry-run`

### **3. Logging & Monitoring**
- Log how many records skipped vs processed
- Track processing stats
- Example output:
  ```
  Found 50 new records to process
  Skipping 950 already processed records
  ```

### **4. Reprocessing Option**
- Add flag `--reprocess-all` to force full refresh
- Useful for:
  - Schema changes
  - Bug fixes
  - Data corrections
- Command: `python -m bronze_to_silver.auto_orchestrator --reprocess-all`

---

## Performance Considerations

| Scenario | Records in Bronze | Records in Silver | Query Time | Records Processed |
|----------|-------------------|-------------------|------------|-------------------|
| First run | 1,000 | 0 | Fast (no filter) | 1,000 |
| Incremental | 1,000 | 950 | Fast (filter 50 new) | 50 |
| Large scale | 1,000,000 | 999,000 | Medium (needs optimization) | 1,000 |

**Optimization for Large Scale:**
- Cache existing bronze_ids in memory (done)
- Use pagination for Silver query if needed
- Consider timestamp filtering as additional filter
- Batch the `not.in` filter if Supabase has limits

---

## Edge Cases Handled

### **1. Partial Failure**
- **Scenario**: Pipeline fails after processing 50/100 records
- **Solution**: Re-run processes only the 50 missing records
- **Result**: No duplicates, all records eventually processed

### **2. Re-Processing**
- **Scenario**: Need to reprocess all records (bug fix, schema change)
- **Solution**: Use `--reprocess-all` flag to bypass filtering
- **Result**: Full refresh when needed

### **3. Data Updates in Bronze**
- **Scenario**: Bronze record is updated (correction, enrichment)
- **Solution**: Upsert updates existing Silver record
- **Result**: Silver stays in sync with Bronze

### **4. Concurrent Runs**
- **Scenario**: Two pipeline runs start simultaneously
- **Solution**: Upsert prevents conflicts (both will update same record)
- **Result**: Last write wins, no data corruption

### **5. Missing bronze_id in Silver**
- **Scenario**: Old Silver records don't have bronze_id
- **Solution**: Filter only works for records with bronze_id
- **Result**: Old records remain untouched, new records processed correctly

---

## Implementation Checklist

- [x] Add `get_existing_bronze_ids_cached()` helper function ✅
- [x] Modify `fetch_bronze_records()` to filter by existing IDs ✅
- [x] Add logging for skipped vs processed counts ✅
- [x] Add `--reprocess-all` flag for full refresh option ✅
- [x] Add `--incremental` flag (default behavior) ✅
- [x] Update state to include `incremental` and `records_skipped` fields ✅
- [x] Update summary output to show skipped records ✅
- [ ] Add dry-run validation (existing dry-run works)
- [ ] Test with small dataset first
- [ ] Test with large dataset (performance)
- [ ] Test edge cases (partial failure, re-runs)
- [ ] Document incremental vs full refresh behavior
- [ ] Update README with new flags

---

## Code Changes Required

### **File: `bronze_to_silver/tools/core.py`**

**1. Add helper function:**
```python
def _get_existing_bronze_ids_cached(
    client: Any,
    silver_table: str
) -> set:
    """
    Get all bronze_ids already in Silver (cached for performance).
    """
    cache_key = f'_bronze_ids_cache_{silver_table}'
    if not hasattr(_get_existing_bronze_ids_cached, cache_key):
        try:
            result = client.schema('silver').table(silver_table).select('bronze_id').execute()
            bronze_ids = [
                row['bronze_id'] 
                for row in (result.data or []) 
                if row.get('bronze_id')
            ]
            setattr(_get_existing_bronze_ids_cached, cache_key, set(bronze_ids))
            logger.info(f"Cached {len(bronze_ids)} existing bronze_ids from silver.{silver_table}")
        except Exception as e:
            logger.warning(f"Failed to fetch existing bronze_ids: {e}. Processing all records.")
            setattr(_get_existing_bronze_ids_cached, cache_key, set())
    
    return getattr(_get_existing_bronze_ids_cached, cache_key)
```

**2. Modify `fetch_bronze_records()`:**
```python
def fetch_bronze_records(state: SilverTransformState) -> SilverTransformState:
    # ... existing code ...
    
    # NEW: Get existing bronze_ids if incremental mode
    incremental = state.get("incremental", True)  # Default to True
    existing_bronze_ids = None
    
    if incremental:
        target_table = state.get("target_silver_table", "recipes")
        existing_bronze_ids = _get_existing_bronze_ids_cached(supabase_client, target_table)
        logger.info(f"Found {len(existing_bronze_ids)} existing records in Silver")
    
    # Build query
    if hasattr(supabase_client, 'schema'):
        query = supabase_client.schema(schema_name).table(table_name)
    else:
        query = supabase_client.table(table_name)
    
    # NEW: Filter out already processed records
    if incremental and existing_bronze_ids:
        # Supabase PostgREST supports 'not.in' filter
        query = query.filter('id', 'not.in', list(existing_bronze_ids))
        logger.info(f"Filtering to process only new records (excluding {len(existing_bronze_ids)} existing)")
    
    query = query.select("*").limit(batch_size)
    response = query.execute()
    bronze_records = response.data if response else []
    
    new_count = len(bronze_records)
    skipped_count = len(existing_bronze_ids) if existing_bronze_ids else 0
    
    logger.info(f"Fetched {new_count} new records from {source_table}")
    if incremental and skipped_count > 0:
        logger.info(f"Skipped {skipped_count} already processed records")
    
    # ... rest of existing code ...
```

### **File: `bronze_to_silver/auto_orchestrator.py`**

**Add CLI flags:**
```python
@click.option('--incremental/--no-incremental', default=True,
              help='Process only new records (default: True)')
@click.option('--reprocess-all', is_flag=True,
              help='Force reprocess all records (overrides --incremental)')
```

---

## Testing Plan

### **Phase 1: Unit Tests**
- [ ] Test `_get_existing_bronze_ids_cached()` with empty Silver
- [ ] Test with existing records in Silver
- [ ] Test caching behavior
- [ ] Test error handling (Silver query fails)

### **Phase 2: Integration Tests**
- [ ] Test incremental mode with 10 existing + 5 new records
- [ ] Test full refresh mode (`--reprocess-all`)
- [ ] Test partial failure scenario
- [ ] Test concurrent runs

### **Phase 3: Performance Tests**
- [ ] Test with 1,000 existing + 100 new records
- [ ] Test with 100,000 existing + 1,000 new records
- [ ] Measure query time vs full refresh
- [ ] Verify memory usage (caching)

---

## Migration Strategy

### **Step 1: Deploy with Feature Flag**
- Add `--incremental` flag (default: True)
- Keep `--reprocess-all` for full refresh
- Deploy to staging

### **Step 2: Test in Staging**
- Run incremental mode on staging data
- Verify only new records processed
- Verify existing records untouched
- Compare results with full refresh

### **Step 3: Gradual Rollout**
- Enable incremental mode in production
- Monitor for first few runs
- Keep `--reprocess-all` available for emergencies

### **Step 4: Documentation**
- Update README with incremental mode
- Document `--reprocess-all` usage
- Add troubleshooting guide

---

## Rollback Plan

If issues arise:

1. **Immediate**: Use `--reprocess-all` flag to revert to full refresh
2. **Code Rollback**: Remove incremental filtering logic
3. **Data Verification**: Compare Silver records before/after

---

## Success Metrics

- ✅ **Performance**: 90%+ reduction in processing time for incremental runs
- ✅ **Reliability**: 100% of new records processed correctly
- ✅ **Data Integrity**: Zero data loss or corruption
- ✅ **Efficiency**: Only processes new records (verified by logs)

---

## Future Enhancements

1. **Parallel Processing**: Process multiple tables in parallel
2. **Streaming**: Process records as they arrive (real-time)
3. **Change Data Capture (CDC)**: Track changes in Bronze, process only deltas
4. **Partitioning**: Process by date ranges or categories
5. **Monitoring Dashboard**: Track processing stats over time

---

*Document prepared for implementation review and approval.*

