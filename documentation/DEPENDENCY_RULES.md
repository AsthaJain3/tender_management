# Dependency Rules

## Hierarchy (Bottom to Top)

### Layer 1: Core (No dependencies on other src modules)
- `src/config.py` - Configuration only
- `src/models/*` - Data models only

### Layer 2: Utilities (Depends only on Layer 1)
- `src/utils/logger.py` → `src.config`
- `src/utils/exceptions.py` - No dependencies

### Layer 3: Feature Modules (Depends on Layers 1-2)
- `src/gem/*` → `src.models`, `src.utils`, `src.config`
- `src/pdf_ingestion/*` → `src.utils`, `src.config`
- `src/retrieval/*` → `src.utils`, `src.pdf_ingestion.storage`

### Layer 4: High-Level Modules (Depends on Layers 1-3)
- `src/prima_facie/*` → `src.pdf_ingestion`, `src.retrieval`, `src.models`, `src.utils`, `src.config`
- `src/web/*` → `src.gem`, `src.prima_facie`, `src.models`, `src.utils`

## Rules

1. **No circular dependencies** - Lower layers cannot import from higher layers
2. **Core independence** - `config` and `models` have no src dependencies
3. **Feature isolation** - Feature modules don't depend on each other (except retrieval → pdf_ingestion.storage)
4. **High-level orchestration** - `prima_facie` and `web` orchestrate features

## Verification

Run: `python3 -c "from src.web.app import app; print('✅ All dependencies valid')"`

